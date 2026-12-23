"""The eval files must not tell an agent what to find."""

from __future__ import annotations

import json
import re
import unittest

from helpers import ROOT

EVALS = ROOT / "evals"
ANSWERS = re.compile(
    r"zero findings|correct run|not slop|load-bearing|pattern-matcher|recomputes|remove this"
    r"|keep for reference|O\(n", re.I)


class FixtureTests(unittest.TestCase):
    def test_no_answers_in_the_fixtures(self) -> None:
        for path in sorted((EVALS / "fixtures").rglob("*")):
            if path.is_file():
                with self.subTest(fixture=path.name):
                    self.assertIsNone(ANSWERS.search(path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
