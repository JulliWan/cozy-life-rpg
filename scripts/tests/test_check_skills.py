#!/usr/bin/env python3
"""Unit tests for scripts/check-skills.py using synthetic fixtures only.

Run: python -m unittest discover -s scripts/tests -v
No network, no installs, nothing outside a temporary directory.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "check-skills.py"


def sha256(path: Path) -> str:
    """Raw working-tree bytes: deliberately different from the canonical policy."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha256(path: Path) -> str:
    """Mirror of the validator's policy: BOM-stripped, CRLF/CR -> LF, for UTF-8 text."""
    raw = path.read_bytes()
    if b"\x00" in raw:
        data = raw
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            data = raw
        else:
            if text.startswith("\ufeff"):
                text = text[1:]
            data = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    return hashlib.sha256(data).hexdigest()


class Fixture:
    """A temporary skills root inside a temporary git repository."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.skills = root / ".agents" / "skills"
        self.skills.mkdir(parents=True, exist_ok=True)

    def skill(self, name: str, frontmatter: str, body: str = "Body.\n", extra: dict | None = None) -> Path:
        d = self.skills / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(f"---\n{frontmatter}\n---\n\n{body}", encoding="utf-8")
        for rel, text in (extra or {}).items():
            f = d / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        return d

    def write_bytes(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def provenance_text(self, hashes: list, cross_refs: list | None = None,
                        meta: dict | None = None, include_block: bool = True) -> str:
        values = {"Source": "synthetic fixture", "License": "MIT", "Source-SHA": "original"}
        values.update(meta or {})
        lines = ["# PROVENANCE", ""]
        for key in ("Source", "License", "Source-SHA"):
            if values.get(key):
                lines.append(f"{key}: {values[key]}")
        lines += ["", "Hashes are integrity only.", ""]
        if include_block:
            lines += ["```sha256", *(hashes or []), "```", ""]
        if cross_refs:
            lines += ["```cross-refs", *cross_refs, "```", ""]
        return "\n".join(lines)

    def provenance(self, d: Path, paths: list, cross_refs: list | None = None,
                   self_hash: bool = False, fake: list | None = None,
                   meta: dict | None = None, hashes: list | None = None) -> None:
        lines = []
        for rel in paths:
            f = d / rel
            digest = "0" * 64 if (fake and rel in fake) else canonical_sha256(f)
            lines.append(f"{digest}  {rel}")
        if self_hash:
            lines.append(f"{'0' * 64}  PROVENANCE.md")
        if hashes is not None:
            lines = hashes
        (d / "PROVENANCE.md").write_text(self.provenance_text(lines, cross_refs, meta), encoding="utf-8")

    def git_init(self) -> None:
        subprocess.run(["git", "init", "-q", str(self.root)], check=False)
        subprocess.run(["git", "-C", str(self.root), "add", "-A"], check=False)

    def git_add_all(self) -> None:
        subprocess.run(["git", "-C", str(self.root), "add", "-A"], check=False)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.fx = Fixture(self.tmp)
        self.last = None

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_proc(self, *extra: str, root: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
        self.last = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(root or self.fx.skills), "--json", *extra],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=120,
        )
        return self.last

    def run_check(self, *extra: str, root: Path | None = None, env: dict | None = None) -> tuple[int, dict]:
        proc = self.run_proc(*extra, root=root, env=env)
        try:
            data = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {}
        except json.JSONDecodeError:
            data = {}
        return proc.returncode, data

    def codes(self, data: dict, severity: str | None = None) -> list:
        return [i["code"] for i in data.get("issues", []) if severity is None or i["severity"] == severity]

    def opt_in(self, d: Path, *paths: str) -> None:
        self.fx.provenance(d, list(paths) or ["SKILL.md"])


class TestFormat(Base):
    def test_valid_skill_passes(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: Fine skill.")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))
        self.assertEqual(self.codes(data), [])

    def test_no_skill_md(self) -> None:
        (self.fx.skills / "empty").mkdir()
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("no-skill-md", self.codes(data))

    def test_frontmatter_missing(self) -> None:
        d = self.fx.skills / "alpha"
        d.mkdir()
        (d / "SKILL.md").write_text("no frontmatter here\n", encoding="utf-8")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("frontmatter-missing", self.codes(data))

    def test_frontmatter_unterminated(self) -> None:
        d = self.fx.skills / "alpha"
        d.mkdir()
        (d / "SKILL.md").write_text("---\nname: alpha\n", encoding="utf-8")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("frontmatter-unterminated", self.codes(data))

    def test_nested_map_fails_closed(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\n  nested: value\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("unsupported-frontmatter", self.codes(data))

    def test_list_value_fails_closed(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x\nallowed-tools:\n- read")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("unsupported-frontmatter", self.codes(data))

    def test_block_scalar_fails_closed(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: |\n  multi")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("unsupported-frontmatter", self.codes(data))

    def test_duplicate_key(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\nname: beta\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("duplicate-key", self.codes(data))

    def test_unknown_key(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x\nweird-key: value")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("unsupported-key", self.codes(data))

    def test_quoted_scalars_accepted(self) -> None:
        d = self.fx.skill("alpha", 'name: "alpha"\ndescription: \'Quoted, with: colon\'')
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_escaped_quote_in_double_quoted_scalar(self) -> None:
        d = self.fx.skill("alpha", r'name: alpha' + "\n" + r'description: "say \"hi\""')
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_unterminated_double_quote_fails_closed(self) -> None:
        d = self.fx.skill("alpha", 'name: alpha\ndescription: "unterminated')
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("unterminated-quote", self.codes(data))

    def test_unterminated_single_quote_fails_closed(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: 'unterminated")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("unterminated-quote", self.codes(data))

    def test_null_description_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: null")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("non-string-scalar", self.codes(data))

    def test_boolean_and_number_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x\ndisable-model-invocation: true")
        self.opt_in(d)
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("non-string-scalar", self.codes(data))

        d2 = self.fx.skill("beta", "name: beta\ndescription: x\nversion: 1.0")
        self.opt_in(d2)
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("non-string-scalar", self.codes(data))

    def test_plain_mapping_value_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: a: b")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("unsupported-scalar", self.codes(data))

    def test_plain_comment_marker_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: text # not a comment we support")
        self.opt_in(d)
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("unsupported-scalar", self.codes(data))

    def test_invalid_utf8_rejected_without_traceback(self) -> None:
        d = self.fx.skills / "alpha"
        d.mkdir()
        (d / "SKILL.md").write_bytes(b"---\nname: alpha\ndescription: \xff\xfe bad\n---\n")
        self.opt_in(d, "SKILL.md")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("invalid-encoding", self.codes(data))
        self.assertNotIn("Traceback", self.last.stderr)


class TestOptIn(Base):
    def test_skill_without_provenance_is_not_gated(self) -> None:
        # Mirrors an upstream vendored skill (e.g. Game Designer in PR #2): map
        # frontmatter, no PROVENANCE.md. Phase 1 must not force edits there.
        self.fx.skill("alpha", "name: alpha\ndescription: x\nmetadata:\n  author: upstream")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))
        self.assertIn("not-opted-in", self.codes(data, "warning"))
        self.assertNotIn("unsupported-frontmatter", self.codes(data))

    def test_missing_provenance_is_not_an_error(self) -> None:
        self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))
        self.assertNotIn("provenance-missing", self.codes(data))

    def test_opted_in_skill_still_gated(self) -> None:
        d = self.fx.skill("alpha", "name: Alpha Skill\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("invalid-name", self.codes(data))


class TestNaming(Base):
    def test_invalid_name(self) -> None:
        d = self.fx.skill("alpha", "name: Alpha Skill\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("invalid-name", self.codes(data))

    def test_name_dir_mismatch(self) -> None:
        d = self.fx.skill("alpha", "name: beta\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("name-dir-mismatch", self.codes(data))

    def test_missing_name(self) -> None:
        d = self.fx.skill("alpha", "description: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("missing-name", self.codes(data))

    def test_missing_description(self) -> None:
        d = self.fx.skill("alpha", "name: alpha")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("missing-description", self.codes(data))

    def test_description_too_long(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: " + "x" * 40)
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check("--max-description", "10")
        self.assertIn("description-too-long", self.codes(data))

    def test_name_of_one_character_allowed(self) -> None:
        d = self.fx.skill("a", "name: a\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))
        self.assertNotIn("invalid-name", self.codes(data))

    def test_name_of_64_characters_allowed(self) -> None:
        name = ("a" * 6 + "-") * 8 + "a" * 8
        self.assertEqual(len(name), 64)
        d = self.fx.skill(name, f"name: {name}\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_name_of_65_characters_rejected(self) -> None:
        name = "a" * 65
        d = self.fx.skill(name, f"name: {name}\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("invalid-name", self.codes(data))

    def test_trailing_hyphen_rejected(self) -> None:
        d = self.fx.skill("alpha-", "name: alpha-\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("invalid-name", self.codes(data))

    def test_consecutive_hyphens_rejected(self) -> None:
        d = self.fx.skill("al--pha", "name: al--pha\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("invalid-name", self.codes(data))

    def test_leading_hyphen_rejected(self) -> None:
        d = self.fx.skill("-alpha", 'name: "-alpha"\ndescription: x')
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("invalid-name", self.codes(data))


class TestLinks(Base):
    def test_broken_link(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body="See [ref](references/missing.md).\n")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("link-missing", self.codes(data))

    def test_link_inside_skill_ok(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          body="See [ref](references/inner.md).\n",
                          extra={"references/inner.md": "inner\n"})
        self.opt_in(d, "SKILL.md", "references/inner.md")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_links_in_fenced_code_ignored(self) -> None:
        body = "Example:\n\n```markdown\nSee [form](FORMS.md) and [x](reference/finance.md).\n```\n"
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body=body)
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_links_in_inline_code_ignored(self) -> None:
        body = "Write `[label](missing.md)` in your docs.\n"
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body=body)
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_real_link_next_to_code_block_still_checked(self) -> None:
        body = "```\n[example](nowhere.md)\n```\n\nSee [ref](missing.md).\n"
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body=body)
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("link-missing", self.codes(data))

    def test_path_escape_rejected(self) -> None:
        beta = self.fx.skill("beta", "name: beta\ndescription: x")
        self.opt_in(beta)
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body="See [other](../beta/SKILL.md).\n")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("path-escape", self.codes(data))

    def test_declared_cross_ref_allowed(self) -> None:
        beta = self.fx.skill("beta", "name: beta\ndescription: x")
        self.opt_in(beta)
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body="See [other](../beta/SKILL.md).\n")
        self.fx.provenance(d, ["SKILL.md"], cross_refs=["beta/SKILL.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_link_with_spaces_in_angle_brackets(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          body="See [ref](<references/inner file.md>).\n",
                          extra={"references/inner file.md": "inner\n"})
        self.opt_in(d, "SKILL.md", "references/inner file.md")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_link_with_spaces_missing_is_reported(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          body="See [ref](<references/missing file.md>).\n")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("link-missing", self.codes(data))

    def test_link_title_ignored(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          body='See [ref](references/inner.md "A title").\n',
                          extra={"references/inner.md": "inner\n"})
        self.opt_in(d, "SKILL.md", "references/inner.md")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_reference_definition_ok(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          body="Start at [the guide][guide].\n\n[guide]: references/guide.md\n",
                          extra={"references/guide.md": "guide\n"})
        self.opt_in(d, "SKILL.md", "references/guide.md")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_reference_definition_missing_is_reported(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          body="Start at [the guide][guide].\n\n[guide]: references/missing.md\n")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("link-missing", self.codes(data))


class TestProvenance(Base):
    def test_manifest_missing_entry(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          extra={"references/extra.md": "extra\n"})
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("manifest-missing", self.codes(data))

    def test_manifest_extra_entry(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.provenance(d, ["SKILL.md", "ghost.md"], fake=["ghost.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("manifest-extra", self.codes(data))

    def test_hash_mismatch(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.opt_in(d)
        (d / "SKILL.md").write_text("---\nname: alpha\ndescription: changed\n---\n", encoding="utf-8")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("hash-mismatch", self.codes(data))

    def test_self_hash_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.provenance(d, ["SKILL.md"], self_hash=True)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("provenance-self-hash", self.codes(data))

    def test_duplicate_manifest_path_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        digest = canonical_sha256(d / "SKILL.md")
        self.fx.provenance(d, [], hashes=[f"{digest}  SKILL.md", f"{digest}  SKILL.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("provenance-malformed", self.codes(data))
        self.assertTrue(any("duplicate" in i["message"] for i in data["issues"]))

    def test_unsafe_manifest_path_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.provenance(d, [], hashes=[f"{'0' * 64}  ../outside.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("provenance-malformed", self.codes(data))
        self.assertTrue(any("unsafe" in i["message"] for i in data["issues"]))

    def test_absolute_manifest_path_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.provenance(d, [], hashes=[f"{'0' * 64}  C:/Windows/system.ini"])
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("provenance-malformed", self.codes(data))

    def test_missing_hash_block_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        (d / "PROVENANCE.md").write_text(self.fx.provenance_text([], include_block=False), encoding="utf-8")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("provenance-malformed", self.codes(data))
        self.assertTrue(any("sha256" in i["message"] for i in data["issues"]))

    def test_empty_hash_block_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        (d / "PROVENANCE.md").write_text(self.fx.provenance_text([]), encoding="utf-8")
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("provenance-malformed", self.codes(data))

    def test_malformed_hash_line_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.provenance(d, [], hashes=["not-a-sha  SKILL.md"])
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("provenance-malformed", self.codes(data))

    def test_missing_license_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.provenance(d, ["SKILL.md"], meta={"License": None})
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("provenance-malformed", self.codes(data))
        self.assertTrue(any("License" in i["message"] for i in data["issues"]))

    def test_placeholder_license_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.provenance(d, ["SKILL.md"], meta={"License": "TBD"})
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("provenance-malformed", self.codes(data))

    def test_missing_source_sha_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.provenance(d, ["SKILL.md"], meta={"Source-SHA": None})
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("provenance-malformed", self.codes(data))

    def test_bad_source_sha_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.provenance(d, ["SKILL.md"], meta={"Source-SHA": "main"})
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("provenance-malformed", self.codes(data))

    def test_unsafe_cross_ref_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          body="See [beta](../beta/SKILL.md).\n")
        self.fx.provenance(d, ["SKILL.md"], cross_refs=["../beta/SKILL.md"])
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("provenance-malformed", self.codes(data))

    def test_not_a_git_repo_is_error(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.opt_in(d)
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("tracking-unavailable", self.codes(data))

    def test_untracked_file_detected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        (d / "notes.md").write_text("created after the manifest\n", encoding="utf-8")
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("untracked-file", self.codes(data))

    def test_gitignored_runtime_file_is_still_reported(self) -> None:
        # Runtime files hidden by .gitignore must not silently drop out of the
        # manifest comparison: git ls-files --others runs without --exclude-standard.
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.opt_in(d)
        (self.fx.root / ".gitignore").write_text("*.log\n", encoding="utf-8")
        self.fx.git_init()
        (d / "runtime.log").write_text("ignored runtime state\n", encoding="utf-8")
        code, data = self.run_check()
        self.assertEqual(code, 1)
        untracked = [i for i in data["issues"] if i["code"] == "untracked-file"]
        self.assertTrue(any("runtime.log" in i["path"] for i in untracked), untracked)

    def test_git_binary_missing_is_diagnostic(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        empty = self.tmp / "empty-bin"
        empty.mkdir()
        env = dict(os.environ)
        env["PATH"] = str(empty)
        code, data = self.run_check(env=env)
        self.assertEqual(code, 1)
        self.assertIn("git-unavailable", self.codes(data))
        self.assertIn("tracking-unavailable", self.codes(data))
        self.assertNotIn("Traceback", self.last.stderr)

    def test_git_failure_is_fail_closed(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        bad_index = self.tmp / "bad-index"
        bad_index.write_bytes(b"garbage")
        env = dict(os.environ)
        env["GIT_INDEX_FILE"] = str(bad_index)
        code, data = self.run_check(env=env)
        self.assertEqual(code, 1)
        self.assertIn("tracking-unavailable", self.codes(data))
        self.assertNotIn("Traceback", self.last.stderr)


class TestSymlinks(Base):
    def _link(self, target: Path, link: Path) -> None:
        try:
            os.symlink(target, link, target_is_directory=target.is_dir())
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("symlinks not supported in this environment")

    def test_root_symlink_rejected(self) -> None:
        self.fx.skill("alpha", "name: alpha\ndescription: x")
        link = self.tmp / "skills-link"
        self._link(self.fx.skills, link)
        proc = self.run_proc(root=link)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("symlink", proc.stderr.lower())

    def test_symlink_escape(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.opt_in(d)
        outside = self.tmp / "outside.md"
        outside.write_text("secret\n", encoding="utf-8")
        self._link(outside, d / "link.md")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("symlink-forbidden", self.codes(data))

    def test_nested_symlink_to_inside_rejected(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.opt_in(d)
        self._link(d / "SKILL.md", d / "SKILL-copy.md")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("symlink-forbidden", self.codes(data))

    def test_skill_directory_symlink_rejected(self) -> None:
        outside = self.tmp / "outside-skill"
        outside.mkdir()
        (outside / "SKILL.md").write_text("---\nname: alpha\ndescription: x\n---\n", encoding="utf-8")
        self._link(outside, self.fx.skills / "alpha")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("symlink-skill", self.codes(data))

    def test_symlink_loop_does_not_hang(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.opt_in(d)
        self._link(d, d / "loop")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("symlink-forbidden", self.codes(data))


class TestSymlinkContainmentUnit(Base):
    """In-process regression: a forbidden link must never reach reading/hashing.

    Hosts without symlink privileges skip the filesystem tests above, so this
    one fakes the link and the tree walk instead of creating a real symlink.
    """

    def _load_module(self):
        spec = spec_from_file_location("check_skills_under_test", SCRIPT)
        module = module_from_spec(spec)
        sys.modules[spec.name] = module  # dataclasses resolve cls.__module__
        spec.loader.exec_module(module)
        return module

    def test_digest_never_receives_a_symlink(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          extra={"references/link.md": "real file behind a fake link\n"})
        # The manifest and git both list the path, so only the containment stop
        # keeps the fake link away from hashing.
        self.opt_in(d, "SKILL.md", "references/link.md")
        self.fx.git_init()

        module = self._load_module()
        fake_link = d / "references" / "link.md"
        real_is_symlink = Path.is_symlink

        def is_symlink(path: Path) -> bool:
            return path == fake_link or real_is_symlink(path)

        hashed: list = []
        real_digest = module.canonical_digest

        def digest(path: Path) -> str:
            hashed.append(path)
            return real_digest(path)

        report = module.Report()
        args = SimpleNamespace(size_warn_bytes=8192, size_warn_chars=8192, max_description=1024)
        repo_root = module.repo_root_of(self.fx.skills)
        with mock.patch.object(Path, "is_symlink", is_symlink), \
                mock.patch.object(module, "iter_tree",
                                  lambda _d: iter([d / "SKILL.md", d / "PROVENANCE.md", fake_link])), \
                mock.patch.object(module, "canonical_digest", digest):
            module.check_skill(d, self.fx.skills, repo_root, "", args, report)

        self.assertEqual([i.code for i in report.issues], ["symlink-forbidden"])
        self.assertIn("link.md", report.issues[0].path)
        self.assertEqual(hashed, [], "a forbidden symlink must never reach hashing")


class TestHashing(Base):
    def test_crlf_does_not_look_like_tampering(self) -> None:
        d = self.fx.skills / "alpha"
        d.mkdir()
        body = "---\nname: alpha\ndescription: line endings\n---\n\nBody.\n"
        (d / "SKILL.md").write_bytes(body.replace("\n", "\r\n").encode("utf-8"))
        self.fx.provenance(d, ["SKILL.md"])
        # the canonical digest intentionally differs from the raw-bytes digest
        self.assertNotEqual(sha256(d / "SKILL.md"), canonical_sha256(d / "SKILL.md"))
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_non_ascii_utf8_hash_is_stable(self) -> None:
        d = self.fx.skills / "alpha"
        d.mkdir()
        body = "---\nname: alpha\ndescription: Кириллица и ünïcode\n---\n\nТело навыка.\n"
        (d / "SKILL.md").write_bytes(body.encode("utf-8"))
        self.fx.provenance(d, ["SKILL.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_bom_and_crlf_are_canonical(self) -> None:
        d = self.fx.skills / "alpha"
        d.mkdir()
        body = "---\nname: alpha\ndescription: bom\r\n---\r\n\r\nBody.\r\n"
        (d / "SKILL.md").write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))
        self.fx.provenance(d, ["SKILL.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))


class TestSizeAndCli(Base):
    def test_size_warning_is_not_an_error(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body="x" * 300 + "\n")
        self.opt_in(d)
        self.fx.git_init()
        code, data = self.run_check("--size-warn-chars", "100")
        self.assertEqual(code, 0, self.codes(data))
        self.assertIn("size-warning", self.codes(data, "warning"))

    def test_size_warning_reports_both_units(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body="я" * 300 + "\n")
        self.opt_in(d)
        self.fx.git_init()
        _, data = self.run_check("--size-warn-bytes", "100")
        msgs = [i["message"] for i in data["issues"] if i["code"] == "size-warning"]
        self.assertTrue(msgs and "bytes" in msgs[0] and "chars" in msgs[0])

    def test_bad_root_exits_2(self) -> None:
        proc = subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.tmp / "nope")],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)

    def test_json_shape(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.opt_in(d)
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("skills", data)
        self.assertIn("issues", data)
        self.assertIsInstance(data["issues"], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
