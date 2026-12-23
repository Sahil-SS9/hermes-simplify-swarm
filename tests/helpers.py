"""Shared helpers: run the repo's scripts against a disposable copy."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IGNORED = shutil.ignore_patterns(".git", "__pycache__", ".venv")
# All a child process needs. The rest of the environment, keys included, stays here.
KEEP = ("PATH", "PATHEXT", "COMSPEC", "SYSTEMROOT", "HOME", "USERPROFILE", "TMPDIR", "TEMP", "TMP")


def child_env(**extra: str) -> dict[str, str]:
    kept = {name: value for name in KEEP if (value := os.environ.get(name)) is not None}
    return {**kept, **extra}


def run_script(root: Path, name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(root / "scripts" / name), *args],
        capture_output=True, text=True, cwd=root,
    )


class RepoCopyTestCase(unittest.TestCase):
    """Gives each test its own copy of the repo, so it can break things."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        shutil.copytree(ROOT, self.repo, ignore=IGNORED)

    def edit(self, rel: str, old: str, new: str) -> None:
        path = self.repo / rel
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, f"{rel} no longer contains the text under test")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def append(self, rel: str, text: str) -> None:
        with (self.repo / rel).open("a", encoding="utf-8") as fh:
            fh.write(text)
