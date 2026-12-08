#!/usr/bin/env python3
"""Validate an agent-skills directory: format, closure, provenance, size.

Phase 1 scope (Issue #9): stdlib only, no network, no installs, no CI wiring.

What this tool is NOT:
  * not a full Agent Skills spec validator — the frontmatter parser supports a
    deliberately restricted subset and **fails closed** on anything else
    (the reference validator uses a real YAML parser, so it accepts more);
  * no proof that a harness loads the skill, and no runtime truncation test —
    those are separate empirical checks;
  * sha256 in PROVENANCE.md is an **integrity** check (file did not change),
    not **authenticity** (who produced it).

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

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
KEY_RE = re.compile(r"^[a-z][a-z0-9-]*$")
LINK_RE = re.compile(r"\]\(\s*<?([^)>\s]+)>?(?:\s+\"[^\"]*\")?\s*\)")
FENCED_RE = re.compile(r"```.*?```|~~~.*?~~~", re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
SHA256_LINE_RE = re.compile(r"^([0-9a-f]{64})\s+\*?(.+)$")
ALLOWED_KEYS = {"name", "description", "version", "license", "disable-model-invocation"}
UNSUPPORTED_PREFIXES = ("-", "{", "[", "|", ">", "&", "*", "!", "%", "@", "`", "?")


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


def read_text(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    return raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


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
        if value == "" or value.startswith(UNSUPPORTED_PREFIXES):
            errors.append(f"unsupported-frontmatter:{key!r} must be a plain or quoted scalar (line {lineno + 1})")
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            inner = value[1:-1]
            if value[0] == '"':
                inner = inner.replace('\\"', '"').replace("\\\\", "\\")
            value = inner
        fields[key] = value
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


def parse_manifest(text: str) -> tuple[dict, set]:
    """PROVENANCE.md: fenced 'sha256' block -> {relpath: hex}; fenced 'cross-refs' -> declared paths."""
    hashes: dict[str, str] = {}
    body = fenced_block(text, "sha256")
    for line in body or []:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = SHA256_LINE_RE.match(line)
        if not m:
            raise ValueError(f"malformed sha256 line: {line!r}")
        path = m.group(2).strip().replace("\\", "/")
        hashes[path[2:] if path.startswith("./") else path] = m.group(1)
    refs: set[str] = set()
    for line in fenced_block(text, "cross-refs") or []:
        line = line.strip()
        if line and not line.startswith("#"):
            refs.add(line.replace("\\", "/"))
    return hashes, refs


def repo_root_of(path: Path):
    proc = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"], capture_output=True)
    if proc.returncode != 0:
        return None
    return Path(proc.stdout.decode("utf-8", "replace").strip())


def tracked_files(repo_root, skill_dir: Path):
    """Paths tracked by git inside skill_dir, relative to it; None when not a git checkout."""
    if repo_root is None:
        return None
    try:
        rel = skill_dir.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return None
    proc = subprocess.run(["git", "-C", str(repo_root), "ls-files", "-z", "--", rel], capture_output=True)
    if proc.returncode != 0:
        return None
    prefix = rel.rstrip("/") + "/"
    files = [p for p in proc.stdout.decode("utf-8", "replace").split("\0") if p]
    return {p[len(prefix):] for p in files if p.startswith(prefix)}


def strip_code(text: str) -> str:
    """Remove fenced blocks and inline code spans: links there are examples, not references.

    Without this, documentation that quotes a sample `[label](example.md)` produces a
    false 'link-missing'. Reported by a dry run over a real public skill set.
    """
    return INLINE_CODE_RE.sub("", FENCED_RE.sub("", text))


def inside(path: Path, parent: Path) -> bool:
    try:
        return path.resolve().is_relative_to(parent.resolve())
    except (OSError, ValueError):
        return False


def check_skill(skill_dir: Path, root: Path, repo_root, args, report: Report) -> None:
    marker = skill_dir.relative_to(root).as_posix()
    report.skills.append(marker)
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        report.add("no-skill-md", marker, "SKILL.md not found in skill directory")
        return

    text = read_text(skill_md)
    fields, fm_errors = parse_frontmatter(text)
    for msg in fm_errors:
        code, _, detail = msg.partition(":")
        report.add(code, f"{marker}/SKILL.md", detail)

    structural = any(e.split(":", 1)[0] in {"frontmatter-missing", "frontmatter-unterminated", "unsupported-frontmatter"} for e in fm_errors)
    name = fields.get("name", "")
    description = fields.get("description", "")
    if not name and not structural:
        report.add("missing-name", f"{marker}/SKILL.md", "frontmatter has no 'name'")
    elif name and not NAME_RE.match(name):
        report.add("invalid-name", f"{marker}/SKILL.md", f"name {name!r} must match {NAME_RE.pattern}")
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
    provenance = skill_dir / "PROVENANCE.md"
    if provenance.is_file():
        try:
            hashes, cross_refs = parse_manifest(read_text(provenance))
        except ValueError as exc:
            report.add("provenance-malformed", f"{marker}/PROVENANCE.md", str(exc))

    for md in sorted(p for p in skill_dir.rglob("*.md") if p.is_file()):
        for m in LINK_RE.finditer(strip_code(read_text(md))):
            target = m.group(1)
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean = target.split("#", 1)[0]
            if not clean:
                continue
            resolved = (md.parent / clean).resolve()
            rel_md = md.relative_to(skill_dir).as_posix()
            if not resolved.exists():
                report.add("link-missing", f"{marker}/{rel_md}", f"link {target!r} does not resolve")
            elif inside(resolved, skill_dir):
                continue
            else:
                declared = None
                if inside(resolved, root):
                    declared = resolved.relative_to(root.resolve()).as_posix()
                if declared in cross_refs:
                    continue
                report.add("path-escape", f"{marker}/{rel_md}",
                           f"link {target!r} resolves outside the skill and is not a declared cross-ref")

    for p in skill_dir.rglob("*"):
        try:
            if p.is_symlink() and not inside(p, skill_dir):
                report.add("symlink-escape", f"{marker}/{p.relative_to(skill_dir).as_posix()}",
                           f"symlink resolves to {p.resolve()}")
        except OSError:
            continue

    tracked = tracked_files(repo_root, skill_dir)
    if tracked is None:
        report.add("tracking-unavailable", marker, "not a git checkout; provenance comparison skipped", severity="warning")
        return
    if not provenance.is_file():
        report.add("provenance-missing", marker, "PROVENANCE.md not found; tracked files are not verified")
        return
    if "PROVENANCE.md" in hashes:
        report.add("provenance-self-hash", f"{marker}/PROVENANCE.md", "manifest must not list its own hash")
        hashes.pop("PROVENANCE.md")
    tracked.discard("PROVENANCE.md")  # the manifest is its own exclusion; only its content is hashed-impossible
    for p in sorted(set(hashes) - tracked):
        report.add("manifest-extra", f"{marker}/PROVENANCE.md", f"{p} is listed but not tracked")
    for p in sorted(tracked - set(hashes)):
        report.add("manifest-missing", f"{marker}/PROVENANCE.md", f"{p} is tracked but not listed")
    for p in sorted(set(hashes) & tracked):
        f = skill_dir / p
        if not f.is_file():
            report.add("manifest-path-missing", f"{marker}/PROVENANCE.md", f"{p} listed but absent from disk")
            continue
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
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
    if not root.is_dir():
        print(f"error: root {root} is not a directory", file=sys.stderr)
        return 2

    report = Report(root=str(root))
    repo_root = repo_root_of(root)
    for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        check_skill(d, root, repo_root, args, report)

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
