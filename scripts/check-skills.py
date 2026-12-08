#!/usr/bin/env python3
"""Validate an agent-skills directory: format, closure, provenance, size.

Phase 1 scope (Issue #9): stdlib only, no network, no installs, no CI wiring.

Trusted local checkout only
----------------------------
This is a **limited integrity checker** for skills inside an already-trusted
repository: it detects accidental drift from a manifest, not a security
sandbox and not a full YAML/Markdown parser. Git, the filesystem and the
frontmatter grammar are all trusted inputs; a hostile checkout or a crafted
skill can still influence the result. Run it on a trusted working tree only.

Opt-in scope
------------
Only **opted-in** skills are gated: a skill directory is opted in when it
contains a real (non-symlink) ``PROVENANCE.md``. Directories without it are
reported once as a ``not-opted-in`` warning and are otherwise left alone,
because phase 1 must not force edits into upstream skill content (for example
the Game Designer skill from PR #2, whose frontmatter uses a metadata map and
which ships no provenance file). Adding a provenance file is the explicit opt-in.

Restricted frontmatter grammar (fails closed)
---------------------------------------------
Supported: line 1 ``---``, then one ``key: scalar`` per line for the keys in
``ALLOWED_KEYS``, then a closing ``---``. A scalar is either

  * a plain scalar: no leading indicator (``- { [ | > & * ! % @ ` ? #``), no
    ``": "``/trailing ``":"`` (mapping separator), no ``" #"`` (comment), and
    not a YAML non-string tag (``null``/``~``/``true``/``false``/``yes``/``no``/
    ``on``/``off``) or a bare number;
  * a single-quoted scalar without embedded ``'`` (YAML ``''`` escapes are not
    supported);
  * a double-quoted scalar whose only escapes are ``\\"`` and ``\\\\``.

Anything else — nested structures, lists, block scalars, duplicate keys,
unterminated quotes, invalid UTF-8 — is an error. A real YAML parser is
deliberately not used, and the accepted grammar is deliberately smaller than
YAML so that invalid or ambiguous input never silently becomes a string.

Markdown closure is **not** claimed to be complete
--------------------------------------------------
Link detection covers inline links/images ``[label](dest "title")`` with either
a plain destination or a ``<dest with spaces>`` destination, plus reference
definitions ``[label]: dest``. It does **not** resolve shortcut/collapsed
references (``[label]`` / ``[label][]``), autolinks, inline HTML ``<a href>``,
HTML blocks, multi-line link markup wired across line breaks, escaped
brackets, or percent-encoded paths; such targets are outside the closure gate.
Fenced blocks and inline code spans are excluded, so examples do not count.

Containment
-----------
A symlinked root is a usage error (exit 2). A symlinked skill directory and any
symlink anywhere inside a skill are rejected **before** any file content is
read or hashed: skill trees are scanned with ``os.walk(followlinks=False)``, so
nested links, escaped links and link loops are reported as ``symlink-forbidden``
(loop-safe) instead of being followed, and the skill is then skipped entirely —
no later read, link check or hash runs on that tree. A missing ``SKILL.md`` is
reported even for non-opted-in directories.

Git gate is fail-closed
-----------------------
Tracking data comes from git. If the ``git`` executable is missing, ``git
rev-parse``/``git ls-files`` fail, or the skill is outside the repository, the
result is an error (``git-unavailable``/``tracking-unavailable``), never a
warning with exit 0. Files present on disk but untracked — including files
ignored by ``.gitignore`` — are reported as ``untracked-file``: they affect
runtime/link closure but would otherwise be invisible to the manifest
comparison. Acceptance for a managed skill requires a PROVENANCE.md entry
(``not-opted-in`` is intentionally a warning, not an error).

Hashing policy (line endings and encoding)
------------------------------------------
Manifest hashes are computed over *canonical text*, not raw working-tree bytes:
a file that decodes as UTF-8 and contains no NUL byte is hashed after dropping a
UTF-8 BOM and normalising CRLF/CR to LF; anything else is hashed byte-for-byte.
So switching line endings does not look like tampering, and non-ASCII UTF-8 is
stable. PROVENANCE.md must carry ``Source:``, ``License:`` and ``Source-SHA:``
(a 40/64-hex commit SHA, or ``original`` for in-repo skills), except that the
manifest may not list its own hash.

Exit codes: 0 = no errors, 1 = violations, 2 = usage error / bad root.

Usage:
  python scripts/check-skills.py --root .agents/skills
  python scripts/check-skills.py --root .agents/skills --json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_MAX_LENGTH = 64
KEY_RE = re.compile(r"^[a-z][a-z0-9-]*$")
LINK_RE = re.compile(
    r"!?\[[^\]\n]*\]\(\s*(<[^>\n]*>|[^()\n]*?)(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'))?\s*\)"
)
REF_DEF_RE = re.compile(r"^ {0,3}\[[^\]\n]+\]:\s*(<[^>\n]*>|\S+)", re.M)
FENCED_RE = re.compile(r"```.*?```|~~~.*?~~~", re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
SHA256_LINE_RE = re.compile(r"^([0-9a-f]{64})\s+\*?(.+)$")
NUMBER_RE = re.compile(r"^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?$")
SOURCE_SHA_RE = re.compile(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64}|original)$")
MANIFEST_META_RE = re.compile(r"^(source|license|source-sha)\s*:\s*(.*)$", re.I)
ALLOWED_KEYS = {"name", "description", "version", "license", "disable-model-invocation"}
UNSUPPORTED_PREFIXES = ("-", "{", "[", "|", ">", "&", "*", "!", "%", "@", "`", "?", "#")
NON_STRING_VALUES = {"null", "~", "true", "false", "yes", "no", "on", "off"}
PLACEHOLDER_META = {"", "todo", "tbd", "unknown", "n/a", "none", "unspecified"}
STRUCTURAL_CODES = {
    "frontmatter-missing",
    "frontmatter-unterminated",
    "unsupported-frontmatter",
    "unsupported-scalar",
    "non-string-scalar",
    "unterminated-quote",
}


class EncodingError(ValueError):
    """File is not valid UTF-8 text."""


class GitError(RuntimeError):
    """Git cannot provide a trustworthy answer."""


@dataclass
class Issue:
    code: str
    path: str
    message: str
    severity: str = "error"

    def as_dict(self) -> dict:
        return {"code": self.code, "path": self.path, "message": self.message, "severity": self.severity}


@dataclass
class Report:
    root: str = ""
    skills: list = field(default_factory=list)
    issues: list = field(default_factory=list)

    def add(self, code: str, path, message: str, severity: str = "error") -> None:
        self.issues.append(Issue(code, str(path), message, severity))

    @property
    def errors(self) -> list:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list:
        return [i for i in self.issues if i.severity == "warning"]


def canonical_bytes(raw: bytes) -> bytes:
    """Hash policy: UTF-8 text without NUL is BOM-stripped and CRLF/CR -> LF."""
    if b"\x00" in raw:
        return raw
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")


def canonical_digest(path: Path) -> str:
    return hashlib.sha256(canonical_bytes(path.read_bytes())).hexdigest()


def read_text(path: Path) -> str:
    """Read UTF-8 text, fail closed on invalid encoding."""
    raw = path.read_bytes()
    if b"\x00" in raw:
        raise EncodingError("file contains a NUL byte; not a text file")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise EncodingError(f"invalid UTF-8 at byte {exc.start}") from exc
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def parse_scalar(key: str, value: str, lineno: int) -> tuple[str | None, str | None]:
    """Restricted scalar grammar. Returns (scalar, error message)."""
    if value == "":
        return None, f"unsupported-frontmatter:{key!r} has no value (line {lineno})"
    if value[0] in "'\"":
        quote = value[0]
        if len(value) < 2 or value[-1] != quote:
            return None, f"unterminated-quote:{key!r} quoted scalar is not closed (line {lineno})"
        inner = value[1:-1]
        if quote == '"':
            out: list[str] = []
            i = 0
            while i < len(inner):
                ch = inner[i]
                if ch == "\\":
                    nxt = inner[i + 1] if i + 1 < len(inner) else ""
                    if nxt not in {'"', "\\"}:
                        return None, (
                            f"unsupported-scalar:{key!r} only \\\" and \\\\ escapes are supported "
                            f"(line {lineno})"
                        )
                    out.append(nxt)
                    i += 2
                    continue
                if ch == '"':
                    return None, (
                        f"unsupported-scalar:{key!r} has an unescaped quote inside a double-quoted "
                        f"scalar (line {lineno})"
                    )
                out.append(ch)
                i += 1
            inner = "".join(out)
        elif "'" in inner:
            return None, f"unsupported-scalar:{key!r} YAML '' escapes are unsupported (line {lineno})"
        if not inner:
            return None, f"unsupported-scalar:{key!r} is an empty quoted scalar (line {lineno})"
        return inner, None
    if value[0] in UNSUPPORTED_PREFIXES:
        return None, f"unsupported-frontmatter:{key!r} must be a plain or quoted scalar (line {lineno})"
    if ": " in value or value.endswith(":"):
        return None, (
            f"unsupported-scalar:{key!r} contains a mapping separator ': ' (line {lineno}); "
            "quote it or use a plain word"
        )
    if " #" in value:
        return None, (
            f"unsupported-scalar:{key!r} contains an inline comment marker ' #' (line {lineno}); "
            "quote the value"
        )
    if value.lower() in NON_STRING_VALUES:
        return None, f"non-string-scalar:{key!r} value {value!r} is not a string (line {lineno})"
    if NUMBER_RE.match(value):
        return None, f"non-string-scalar:{key!r} value {value!r} is numeric, not a string (line {lineno})"
    return value, None


def parse_frontmatter(text: str) -> tuple[dict, list[str]]:
    """Restricted YAML subset: `key: scalar` only. Returns (fields, error strings)."""
    lines = text.split("\n")
    errors: list[str] = []
    if not lines or lines[0].strip() != "---":
        return {}, ["frontmatter-missing:file must start with '---' on line 1"]
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return {}, ["frontmatter-unterminated:closing '---' not found"]

    fields: dict[str, str] = {}
    for lineno in range(1, end):
        raw = lines[lineno]
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        if raw[0] in " \t":
            errors.append(f"unsupported-frontmatter:line {lineno + 1} is indented (nested structures unsupported)")
            continue
        if ":" not in raw:
            errors.append(f"unsupported-frontmatter:line {lineno + 1} has no 'key: value'")
            continue
        key, _, value = raw.partition(":")
        key, value = key.strip(), value.strip()
        if not KEY_RE.match(key):
            errors.append(f"unsupported-frontmatter:line {lineno + 1} key {key!r} is not a plain lower-case key")
            continue
        if key in fields:
            errors.append(f"duplicate-key:{key!r} defined twice (line {lineno + 1})")
            continue
        if key not in ALLOWED_KEYS:
            errors.append(f"unsupported-key:{key!r} not in allowed set {sorted(ALLOWED_KEYS)}")
            continue
        scalar, err = parse_scalar(key, value, lineno + 1)
        if err is not None:
            errors.append(err)
            continue
        fields[key] = scalar or ""
    return fields, errors


def fenced_block(text: str, info: str):
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line.strip() == "```" + info:
            body = []
            for j in range(i + 1, len(lines)):
                if lines[j].strip() == "```":
                    return body
                body.append(lines[j])
            return None
    return None


def normalize_manifest_path(raw: str, kind: str) -> str:
    path = raw.strip().replace("\\", "/")
    if path.startswith("./"):
        path = path[2:]
    if not path:
        raise ValueError(f"empty {kind} path")
    if path.startswith("/") or re.match(r"^[A-Za-z]:", path) or ".." in path.split("/"):
        raise ValueError(f"unsafe {kind} path {raw!r}: must be relative and stay inside the skill")
    if "\x00" in path:
        raise ValueError(f"unsafe {kind} path {raw!r}: NUL byte")
    return path


def parse_manifest(text: str) -> tuple[dict, set]:
    """PROVENANCE.md -> ({relpath: hex}, declared cross-refs). Fails closed on ambiguity."""
    body = fenced_block(text, "sha256")
    if body is None:
        raise ValueError("missing fenced 'sha256' block (provenance must list every tracked file)")
    hashes: dict[str, str] = {}
    for line in body:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = SHA256_LINE_RE.match(line)
        if not m:
            raise ValueError(f"malformed sha256 line: {line!r}")
        path = normalize_manifest_path(m.group(2), "sha256")
        if path in hashes:
            raise ValueError(f"duplicate manifest path {path!r}")
        hashes[path] = m.group(1)
    if not hashes:
        raise ValueError("fenced 'sha256' block is empty")

    refs: set[str] = set()
    for line in fenced_block(text, "cross-refs") or []:
        line = line.strip()
        if line and not line.startswith("#"):
            refs.add(normalize_manifest_path(line, "cross-ref"))

    metadata: dict[str, str] = {}
    in_fence = False
    for line in text.split("\n"):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = MANIFEST_META_RE.match(line.strip())
        if m:
            metadata[m.group(1).lower()] = m.group(2).strip()
    for key, label in (("source", "Source"), ("license", "License"), ("source-sha", "Source-SHA")):
        val = metadata.get(key, "")
        if val.lower() in PLACEHOLDER_META:
            raise ValueError(
                f"missing or placeholder {label}: required metadata (source, license, source commit SHA)"
            )
    if not SOURCE_SHA_RE.match(metadata["source-sha"]):
        raise ValueError("Source-SHA must be a 40/64-hex commit SHA or 'original' for in-repo skills")
    return hashes, refs


def run_git(args: list, cwd: Path, env=None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, env=env)
    except (OSError, ValueError) as exc:
        raise GitError(f"git executable unavailable: {exc}") from exc


def repo_root_of(path: Path):
    proc = run_git(["rev-parse", "--show-toplevel"], path)
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip() or f"git exit {proc.returncode}"
        raise GitError(f"git rev-parse failed: {detail}")
    root = proc.stdout.decode("utf-8", "replace").strip()
    if not root:
        raise GitError("git rev-parse returned no repository root")
    return Path(root)


def git_skill_files(repo_root: Path, skill_dir: Path) -> tuple[set, set]:
    """(tracked, untracked) paths inside skill_dir, relative to it."""
    try:
        rel = skill_dir.resolve().relative_to(repo_root.resolve()).as_posix()
    except (OSError, RuntimeError, ValueError) as exc:
        raise GitError(f"skill {skill_dir} is outside repository {repo_root}") from exc
    if rel in ("", "."):
        raise GitError(f"refusing to treat repository root {repo_root} as a skill directory")
    prefix = rel.rstrip("/") + "/"

    def listing(extra: list) -> set:
        proc = run_git(["ls-files", "-z", *extra, "--", rel], repo_root)
        if proc.returncode != 0:
            detail = proc.stderr.decode("utf-8", "replace").strip() or f"git exit {proc.returncode}"
            raise GitError(f"git ls-files failed: {detail}")
        files = [p for p in proc.stdout.decode("utf-8", "replace").split("\0") if p]
        return {p[len(prefix):] for p in files if p.startswith(prefix)}

    return listing([]), listing(["--others"])


def strip_code(text: str) -> str:
    """Remove fenced blocks and inline code spans: links there are examples, not references.

    Without this, documentation that quotes a sample `[label](example.md)` produces a
    false 'link-missing'. Reported by a dry run over a real public skill set.
    """
    return INLINE_CODE_RE.sub("", FENCED_RE.sub("", text))


def iter_link_targets(text: str):
    """Inline links/images and reference definitions. See module docstring for the gaps."""
    seen: set[str] = set()
    for regex in (LINK_RE, REF_DEF_RE):
        for m in regex.finditer(text):
            target = m.group(1).strip()
            if target.startswith("<") and target.endswith(">"):
                target = target[1:-1].strip()
            if target and target not in seen:
                seen.add(target)
                yield target


def safe_resolve(path: Path):
    try:
        return path.resolve()
    except (OSError, RuntimeError):
        return None


def is_within(path: Path, parent: Path) -> bool:
    try:
        return path.resolve().is_relative_to(parent.resolve())
    except (OSError, RuntimeError, ValueError):
        return False


def iter_tree(skill_dir: Path):
    """Every entry under skill_dir; symlinks are listed but never followed."""
    for dirpath, dirnames, filenames in os.walk(skill_dir, followlinks=False, onerror=lambda _e: None):
        for name in sorted(dirnames + filenames):
            yield Path(dirpath) / name


def check_skill(skill_dir: Path, root: Path, repo_root, git_error: str, args, report: Report) -> None:
    marker = skill_dir.relative_to(root).as_posix()
    report.skills.append(marker)

    # Containment comes first: reject links before any content is read or hashed.
    if skill_dir.is_symlink():
        report.add("symlink-skill", marker,
                   f"skill directory is a symlink to {safe_resolve(skill_dir)}; refused before reading")
        return
    links = [p for p in iter_tree(skill_dir) if p.is_symlink()]
    if links:
        for link in sorted(links):
            rel = link.relative_to(skill_dir).as_posix()
            report.add("symlink-forbidden", f"{marker}/{rel}",
                       f"symlink is not allowed inside a skill (target: {safe_resolve(link)}); skipped before reading")
        # Stop here: with a link in the tree no file below is read or hashed.
        return

    skill_md = skill_dir / "SKILL.md"
    if skill_md.is_symlink():
        report.add("symlink-forbidden", f"{marker}/SKILL.md", "SKILL.md is a symlink; refused before reading")
        return
    if not skill_md.is_file():
        report.add("no-skill-md", marker, "SKILL.md not found in skill directory")
        return

    provenance = skill_dir / "PROVENANCE.md"
    if provenance.is_symlink():
        report.add("not-opted-in", marker,
                   "PROVENANCE.md is a symlink; skill is not opted into phase 1 gating", severity="warning")
        return
    if not provenance.is_file():
        report.add("not-opted-in", marker,
                   "no PROVENANCE.md: skill is not opted into phase 1 gating; content left untouched",
                   severity="warning")
        return

    try:
        text = read_text(skill_md)
    except EncodingError as exc:
        report.add("invalid-encoding", f"{marker}/SKILL.md", str(exc))
        return

    fields, fm_errors = parse_frontmatter(text)
    for msg in fm_errors:
        code, _, detail = msg.partition(":")
        report.add(code, f"{marker}/SKILL.md", detail)

    structural = any(e.split(":", 1)[0] in STRUCTURAL_CODES for e in fm_errors)
    name = fields.get("name", "")
    description = fields.get("description", "")
    if not name and not structural:
        report.add("missing-name", f"{marker}/SKILL.md", "frontmatter has no 'name'")
    elif name and (len(name) > NAME_MAX_LENGTH or not NAME_RE.match(name)):
        report.add("invalid-name", f"{marker}/SKILL.md",
                   f"name {name!r} must be 1-{NAME_MAX_LENGTH} characters, lower-case alphanumerics "
                   "separated by single hyphens (no leading, trailing or doubled hyphen)")
    elif name and name != skill_dir.name:
        report.add("name-dir-mismatch", f"{marker}/SKILL.md", f"name {name!r} != directory {skill_dir.name!r}")
    if "name" in fields and not description:
        report.add("missing-description", f"{marker}/SKILL.md", "frontmatter has no 'description'")
    elif description and len(description) > args.max_description:
        report.add("description-too-long", f"{marker}/SKILL.md",
                   f"description is {len(description)} chars, limit {args.max_description}")

    size_bytes, size_chars = skill_md.stat().st_size, len(text)
    if size_bytes > args.size_warn_bytes or size_chars > args.size_warn_chars:
        report.add("size-warning", f"{marker}/SKILL.md",
                   f"{size_bytes} bytes / {size_chars} chars above advisory thresholds "
                   f"({args.size_warn_bytes} / {args.size_warn_chars}); not a spec limit — confirm with a marker test",
                   severity="warning")

    hashes: dict = {}
    cross_refs: set = set()
    manifest_ok = True
    try:
        hashes, cross_refs = parse_manifest(read_text(provenance))
    except EncodingError as exc:
        manifest_ok = False
        report.add("invalid-encoding", f"{marker}/PROVENANCE.md", str(exc))
    except ValueError as exc:
        manifest_ok = False
        report.add("provenance-malformed", f"{marker}/PROVENANCE.md", str(exc))

    for md in sorted(p for p in iter_tree(skill_dir) if p.suffix == ".md" and p.is_file() and not p.is_symlink()):
        try:
            body = read_text(md)
        except EncodingError as exc:
            report.add("invalid-encoding", f"{marker}/{md.relative_to(skill_dir).as_posix()}", str(exc))
            continue
        for target in iter_link_targets(strip_code(body)):
            if target.startswith(("http://", "https://", "mailto:", "data:", "//", "#")):
                continue
            clean = target.split("#", 1)[0]
            if not clean:
                continue
            resolved = safe_resolve(md.parent / clean)
            rel_md = md.relative_to(skill_dir).as_posix()
            if resolved is None:
                report.add("link-missing", f"{marker}/{rel_md}",
                           f"link {target!r} cannot be resolved (broken link or symlink loop)")
                continue
            if not resolved.exists():
                report.add("link-missing", f"{marker}/{rel_md}", f"link {target!r} does not resolve")
            elif is_within(resolved, skill_dir):
                continue
            else:
                declared = None
                if is_within(resolved, root):
                    declared = resolved.relative_to(root.resolve()).as_posix()
                if declared in cross_refs:
                    continue
                report.add("path-escape", f"{marker}/{rel_md}",
                           f"link {target!r} resolves outside the skill and is not a declared cross-ref")

    if repo_root is None:
        report.add("tracking-unavailable", marker,
                   f"git tracking unavailable: {git_error or 'not a git checkout'}; provenance gate cannot pass")
        return
    try:
        tracked, untracked = git_skill_files(repo_root, skill_dir)
    except GitError as exc:
        report.add("tracking-unavailable", marker, str(exc))
        return

    for p in sorted(untracked):
        report.add("untracked-file", f"{marker}/{p}",
                   "file exists on disk but is untracked (including .gitignore'd runtime files); it participates "
                   "in runtime/link closure but not in the manifest comparison — 'git add -f' it or remove it")
    tracked.discard("PROVENANCE.md")

    if not manifest_ok:
        return
    if "PROVENANCE.md" in hashes:
        report.add("provenance-self-hash", f"{marker}/PROVENANCE.md", "manifest must not list its own hash")
        hashes.pop("PROVENANCE.md")
    for p in sorted(set(hashes) - tracked):
        report.add("manifest-extra", f"{marker}/PROVENANCE.md", f"{p} is listed but not tracked")
    for p in sorted(tracked - set(hashes)):
        report.add("manifest-missing", f"{marker}/PROVENANCE.md", f"{p} is tracked but not listed")
    for p in sorted(set(hashes) & tracked):
        f = skill_dir / p
        if f.is_symlink() or not f.is_file():
            report.add("manifest-path-missing", f"{marker}/PROVENANCE.md", f"{p} listed but absent from disk")
            continue
        try:
            digest = canonical_digest(f)
        except OSError as exc:
            report.add("manifest-path-missing", f"{marker}/PROVENANCE.md", f"{p} cannot be read: {exc}")
            continue
        if digest != hashes[p]:
            report.add("hash-mismatch", f"{marker}/{p}", f"sha256 {digest} != manifest {hashes[p]}")


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description="Validate agent skills (stdlib only, fail closed).")
    ap.add_argument("--root", default=".agents/skills")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--size-warn-bytes", type=int, default=8192)
    ap.add_argument("--size-warn-chars", type=int, default=8192)
    ap.add_argument("--max-description", type=int, default=1024)
    args = ap.parse_args(argv)

    root = Path(args.root)
    if root.is_symlink():
        print(f"error: root {root} is a symlink; pass the real directory", file=sys.stderr)
        return 2
    if not root.is_dir():
        print(f"error: root {root} is not a directory", file=sys.stderr)
        return 2
    if safe_resolve(root) is None:
        print(f"error: root {root} cannot be resolved", file=sys.stderr)
        return 2

    report = Report(root=str(root))
    repo_root, git_error = None, ""
    try:
        repo_root = repo_root_of(root)
    except GitError as exc:
        git_error = str(exc)
        report.add("git-unavailable", str(root), git_error)

    for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        check_skill(d, root, repo_root, git_error, args, report)

    if args.json:
        print(json.dumps({"root": str(root), "skills": report.skills,
                          "issues": [i.as_dict() for i in report.issues]}, ensure_ascii=False, indent=2))
    else:
        for i in report.issues:
            print(f"{i.severity:7} {i.code:22} {i.path}: {i.message}")
        print(f"\nskills: {len(report.skills)} | errors: {len(report.errors)} | warnings: {len(report.warnings)}")
    return 0 if not report.errors else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
