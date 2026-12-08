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
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "check-skills.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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

    def provenance(self, d: Path, paths: list, cross_refs: list | None = None,
                   self_hash: bool = False, fake: list | None = None) -> None:
        lines = []
        for rel in paths:
            f = d / rel
            digest = "0" * 64 if (fake and rel in fake) else sha256(f)
            lines.append(f"{digest}  {rel}")
        if self_hash:
            lines.append(f"{'0' * 64}  PROVENANCE.md")
        text = "# PROVENANCE\n\nSource: synthetic fixture.\n\nHashes are integrity only.\n\n```sha256\n" + "\n".join(lines) + "\n```\n"
        if cross_refs:
            text += "\n```cross-refs\n" + "\n".join(cross_refs) + "\n```\n"
        (d / "PROVENANCE.md").write_text(text, encoding="utf-8")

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

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_check(self, *extra: str) -> tuple[int, dict]:
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.fx.skills), "--json", *extra],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            data = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {}
        except json.JSONDecodeError:
            data = {}
        return proc.returncode, data

    def codes(self, data: dict, severity: str | None = None) -> list:
        return [i["code"] for i in data.get("issues", []) if severity is None or i["severity"] == severity]


class TestFormat(Base):
    def test_valid_skill_passes(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: Fine skill.")
        self.fx.provenance(d, ["SKILL.md"])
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
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("frontmatter-missing", self.codes(data))

    def test_frontmatter_unterminated(self) -> None:
        d = self.fx.skills / "alpha"
        d.mkdir()
        (d / "SKILL.md").write_text("---\nname: alpha\n", encoding="utf-8")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("frontmatter-unterminated", self.codes(data))

    def test_nested_map_fails_closed(self) -> None:
        self.fx.skill("alpha", "name: alpha\n  nested: value\ndescription: x")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("unsupported-frontmatter", self.codes(data))

    def test_list_value_fails_closed(self) -> None:
        self.fx.skill("alpha", "name: alpha\ndescription: x\nallowed-tools:\n- read")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("unsupported-frontmatter", self.codes(data))

    def test_block_scalar_fails_closed(self) -> None:
        self.fx.skill("alpha", "name: alpha\ndescription: |\n  multi")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("unsupported-frontmatter", self.codes(data))

    def test_duplicate_key(self) -> None:
        self.fx.skill("alpha", "name: alpha\nname: beta\ndescription: x")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("duplicate-key", self.codes(data))

    def test_unknown_key(self) -> None:
        self.fx.skill("alpha", "name: alpha\ndescription: x\nweird-key: value")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("unsupported-key", self.codes(data))

    def test_quoted_scalars_accepted(self) -> None:
        d = self.fx.skill("alpha", 'name: "alpha"\ndescription: \'Quoted, with: colon\'')
        self.fx.provenance(d, ["SKILL.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))


class TestNaming(Base):
    def test_invalid_name(self) -> None:
        self.fx.skill("alpha", "name: Alpha Skill\ndescription: x")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("invalid-name", self.codes(data))

    def test_name_dir_mismatch(self) -> None:
        self.fx.skill("alpha", "name: beta\ndescription: x")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("name-dir-mismatch", self.codes(data))

    def test_missing_name(self) -> None:
        self.fx.skill("alpha", "description: x")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("missing-name", self.codes(data))

    def test_missing_description(self) -> None:
        self.fx.skill("alpha", "name: alpha")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("missing-description", self.codes(data))

    def test_description_too_long(self) -> None:
        self.fx.skill("alpha", "name: alpha\ndescription: " + "x" * 40)
        self.fx.git_init()
        code, data = self.run_check("--max-description", "10")
        self.assertIn("description-too-long", self.codes(data))


class TestLinks(Base):
    def test_broken_link(self) -> None:
        self.fx.skill("alpha", "name: alpha\ndescription: x", body="See [ref](references/missing.md).\n")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("link-missing", self.codes(data))

    def test_link_inside_skill_ok(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          body="See [ref](references/inner.md).\n",
                          extra={"references/inner.md": "inner\n"})
        self.fx.provenance(d, ["SKILL.md", "references/inner.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_links_in_fenced_code_ignored(self) -> None:
        body = "Example:\n\n```markdown\nSee [form](FORMS.md) and [x](reference/finance.md).\n```\n"
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body=body)
        self.fx.provenance(d, ["SKILL.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_links_in_inline_code_ignored(self) -> None:
        body = "Write `[label](missing.md)` in your docs.\n"
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body=body)
        self.fx.provenance(d, ["SKILL.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_real_link_next_to_code_block_still_checked(self) -> None:
        body = "```\n[example](nowhere.md)\n```\n\nSee [ref](missing.md).\n"
        self.fx.skill("alpha", "name: alpha\ndescription: x", body=body)
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("link-missing", self.codes(data))

    def test_path_escape_rejected(self) -> None:
        self.fx.skill("beta", "name: beta\ndescription: x")
        self.fx.skill("alpha", "name: alpha\ndescription: x", body="See [other](../beta/SKILL.md).\n")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("path-escape", self.codes(data))

    def test_declared_cross_ref_allowed(self) -> None:
        beta = self.fx.skill("beta", "name: beta\ndescription: x")
        self.fx.provenance(beta, ["SKILL.md"])
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body="See [other](../beta/SKILL.md).\n")
        self.fx.provenance(d, ["SKILL.md"], cross_refs=["beta/SKILL.md"])
        self.fx.git_init()
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))

    def test_symlink_escape(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        outside = self.tmp / "outside.md"
        outside.write_text("secret\n", encoding="utf-8")
        try:
            os.symlink(outside, d / "link.md")
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("symlinks not supported in this environment")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("symlink-escape", self.codes(data))


class TestProvenance(Base):
    def test_missing_provenance(self) -> None:
        self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.git_init()
        code, data = self.run_check()
        self.assertIn("provenance-missing", self.codes(data))

    def test_manifest_missing_entry(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x",
                          extra={"references/extra.md": "extra\n"})
        self.fx.provenance(d, ["SKILL.md"])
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
        self.fx.provenance(d, ["SKILL.md"])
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

    def test_not_a_git_repo_is_warning(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x")
        self.fx.provenance(d, ["SKILL.md"])
        code, data = self.run_check()
        self.assertEqual(code, 0, self.codes(data))
        self.assertIn("tracking-unavailable", self.codes(data, "warning"))


class TestSizeAndCli(Base):
    def test_size_warning_is_not_an_error(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body="x" * 300 + "\n")
        self.fx.provenance(d, ["SKILL.md"])
        self.fx.git_init()
        code, data = self.run_check("--size-warn-chars", "100")
        self.assertEqual(code, 0, self.codes(data))
        self.assertIn("size-warning", self.codes(data, "warning"))

    def test_size_warning_reports_both_units(self) -> None:
        d = self.fx.skill("alpha", "name: alpha\ndescription: x", body="я" * 300 + "\n")
        self.fx.provenance(d, ["SKILL.md"])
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
        self.fx.provenance(d, ["SKILL.md"])
        self.fx.git_init()
        _, data = self.run_check()
        self.assertIn("skills", data)
        self.assertIn("issues", data)
        self.assertIsInstance(data["issues"], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
