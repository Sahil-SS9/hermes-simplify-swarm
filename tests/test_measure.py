from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import child_env

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


class MeasureTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = child_env(GIT_CEILING_DIRECTORIES=str(self.root.parent))

    def tool(self, script: str, *args: str) -> str:
        done = subprocess.run([sys.executable, str(SCRIPTS / script), *args], cwd=self.root,
                              env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout.strip()

    def edit(self, name: str, text: str) -> str:
        """Snapshot, write `text`, seal. Returns the snapshot ID."""
        path = self.root / name
        sid = self.tool("snapshot.py", "save", *([name] if path.exists() else ["--new", name])).splitlines()[-1]
        path.write_text(text, encoding="utf-8")
        self.tool("snapshot.py", "seal", sid)
        return sid

    def measure(self, *ids: str) -> dict:
        return json.loads(self.tool("measure.py", "--json", *ids))

    def test_lines_and_complexity_of_a_python_cleanup(self) -> None:
        (self.root / "a.py").write_text("def f(x):\n    if x:\n        if x > 1:\n            return 2\n    return 0\n")
        report = self.measure(self.edit("a.py", "def f(x):\n    return 2 if x > 1 else 0\n"))
        row = report["files"][0]
        self.assertEqual((row["added"], row["removed"], row["net"]), (1, 4, -3))
        self.assertEqual((row["complexity_before"], row["complexity_after"]), (3, 2))
        self.assertFalse(report["grew"])

    def test_growth_is_flagged(self) -> None:
        (self.root / "a.py").write_text("x = 1\n")
        sid = self.edit("a.py", "def one():\n    return 1\n\n\nx = one()\n")
        self.assertTrue(self.measure(sid)["grew"])
        self.assertIn("GREW", self.tool("measure.py", sid))

    def test_other_languages_are_not_guessed(self) -> None:
        (self.root / "a.ts").write_text("if (a) {}\n")
        row = self.measure(self.edit("a.ts", "\n"))["files"][0]
        self.assertIsNone(row["complexity_before"])
        self.assertIn("not measured", self.tool("measure.py", self.edit("a.ts", "x\n")))

    def test_python_that_does_not_parse_is_not_guessed(self) -> None:
        (self.root / "a.py").write_text("def (:\n")
        self.assertIsNone(self.measure(self.edit("a.py", "x = 1\n"))["files"][0]["complexity_before"])

    def test_two_batches_are_measured_from_the_first(self) -> None:
        (self.root / "a.py").write_text("a = 1\nb = 2\nc = 3\n")
        first = self.edit("a.py", "a = 1\nb = 2\n")
        second = self.edit("a.py", "a = 1\n")
        row = self.measure(first, second)["files"][0]
        self.assertEqual((row["removed"], row["net"]), (2, -2))

    def test_new_and_deleted_files(self) -> None:
        (self.root / "old.py").write_text("x = 1\ny = 2\n")
        sid = self.tool("snapshot.py", "save", "old.py", "--new", "new.py").splitlines()[-1]
        (self.root / "old.py").unlink()
        (self.root / "new.py").write_text("x = 1\n")
        self.tool("snapshot.py", "seal", sid)
        self.assertEqual(self.measure(sid)["total"], {"added": 1, "removed": 2, "net": -1})


if __name__ == "__main__":
    unittest.main()
