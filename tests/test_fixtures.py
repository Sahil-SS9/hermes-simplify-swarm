"""The eval files must not tell an agent what to find."""

from __future__ import annotations

import json
import re
import unittest

from helpers import ROOT

EVALS = ROOT / "evals"
ANSWERS = re.compile(
    r"zero findings|correct run|not slop|load-bearing|pattern-matcher|recomputes|remove this"
    r"|keep for reference|never called|O\(n", re.I)


class FixtureTests(unittest.TestCase):
    def test_no_answers_in_the_fixtures(self) -> None:
        for path in sorted((EVALS / "fixtures").rglob("*")):
            if path.is_file():
                with self.subTest(fixture=path.name):
                    self.assertIsNone(ANSWERS.search(path.read_text(encoding="utf-8")))

    def test_every_language_has_a_clean_file(self) -> None:
        manifest = json.loads((EVALS / "manifest.json").read_text(encoding="utf-8"))
        for language in (name for name in manifest if name != "negative"):
            with self.subTest(language=language):
                paths = manifest["negative"].get(language)
                self.assertTrue(paths)
                for rel in paths:
                    self.assertTrue((EVALS / rel).is_file(), rel)

    def test_clean_go_function_is_exported(self) -> None:
        # An unexported function nobody calls is a real finding, so the file would not be clean.
        self.assertRegex((EVALS / "fixtures/go/clean.go").read_text(encoding="utf-8"), r"\nfunc [A-Z]")

    def test_multi_file_case_uses_its_export_elsewhere(self) -> None:
        folder = EVALS / "fixtures/typescript/multi"
        self.assertIn("export function formatPrice", (folder / "prices.ts").read_text(encoding="utf-8"))
        self.assertIn('import { formatPrice } from "./prices"', (folder / "checkout.ts").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
