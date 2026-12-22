"""The README's own install steps must give a working skill."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, RepoCopyTestCase


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


class ReleaseTests(RepoCopyTestCase):
    def test_versions_agree(self) -> None:
        version = re.search(r"^version: (\S+)$", read("SKILL.md"), re.M).group(1)
        self.assertIn(f"badge/version-{version}-blue", read("README.md"))
        self.assertIn(f"\n## [{version}] - ", read("CHANGELOG.md"))

    @unittest.skipIf(sys.platform == "win32", "POSIX shell commands")
    def test_readme_install_steps(self) -> None:
        section = read("README.md").split("## Installation", 1)[1]
        block = re.search(r"```bash\n(.*?)```", section, re.S).group(1)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            self.repo.rename(work / "hermes-simplify-swarm")
            steps = "".join(l for l in block.splitlines(True) if not l.startswith("git clone"))
            steps = steps.replace("<your-harness-skill-dir>", str(work / "skills"))
            subprocess.run(["sh", "-ec", steps], cwd=work, check=True, capture_output=True)
            skill = work / "skills/simplify-swarm"
            text = (skill / "SKILL.md").read_text(encoding="utf-8")
            for ref in set(re.findall(r"(?:references|scripts)/[\w\-/]+\.(?:md|py)", text)):
                self.assertTrue((skill / ref).is_file(), f"not installed: {ref}")
            project = work / "project"
            project.mkdir()
            (project / "a.py").write_text("mine\n")
            saved = subprocess.run([sys.executable, str(skill / "scripts/snapshot.py"), "save", "a.py"],
                                   cwd=project, capture_output=True, text=True,
                                   # The temp folder may sit inside someone's repository.
                                   env=dict(os.environ, GIT_CEILING_DIRECTORIES=tmp))
            self.assertEqual(saved.returncode, 0, saved.stderr)

    @unittest.skipIf(sys.platform == "win32", "POSIX shell commands")
    def test_install_stops_when_the_clone_fails(self) -> None:
        # An old clone in the way must not be copied over the skill as if it were new.
        section = read("README.md").split("## Installation", 1)[1]
        block = re.search(r"```bash\n(.*?)```", section, re.S).group(1)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            self.repo.rename(work / "hermes-simplify-swarm")
            steps = block.replace("git clone https://github.com/Sahil-SS9/hermes-simplify-swarm.git", "false")
            self.assertNotEqual(steps, block)
            steps = steps.replace("<your-harness-skill-dir>", str(work / "skills"))
            result = subprocess.run(["sh", "-c", steps], cwd=work, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((work / "skills").exists())

    @unittest.skipIf(sys.platform == "win32", "POSIX shell commands")
    def test_readme_update_steps(self) -> None:
        section = read("README.md").split("## Installation", 1)[1].split("\n## ", 1)[0]
        blocks = re.findall(r"```bash\n(.*?)```", section, re.S)
        self.assertEqual(len(blocks), 2, "expected an install block and an update block")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            self.repo.rename(work / "hermes-simplify-swarm")
            skill = work / "skills/simplify-swarm"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("old\n")
            pull, copy = blocks[1].split("\n", 1)
            # "&&" matters: without it a failed pull would reinstall the old version.
            self.assertEqual(pull, "git -C hermes-simplify-swarm pull && \\")
            subprocess.run(["sh", "-ec", copy.replace("<your-harness-skill-dir>", str(work / "skills"))],
                           cwd=work, check=True, capture_output=True)
            self.assertEqual((skill / "SKILL.md").read_text(encoding="utf-8"), read("SKILL.md"))
            self.assertTrue((skill / "scripts/snapshot.py").is_file())


if __name__ == "__main__":
    unittest.main()
