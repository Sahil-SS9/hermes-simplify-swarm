"""Deep mode splits the same categories: none lost, none twice."""

from __future__ import annotations

import re
import unittest

from helpers import ROOT, RepoCopyTestCase, run_script


class DeepModeTests(RepoCopyTestCase):
    def assert_rejected(self, message: str) -> None:
        result = run_script(self.repo, "validate.py")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(message, result.stdout)

    def test_a_category_with_no_finder(self) -> None:
        self.edit("references/deep-mode.md", "`dead_code`, `stale_state`", "`dead_code`")
        self.assert_rejected("stale_state belongs to 0 deep-mode finders")

    def test_a_category_with_two_finders(self) -> None:
        self.edit("references/deep-mode.md", "`dead_code`, `stale_state`", "`dead_code`, `stale_state`, `naming`")
        self.assert_rejected("naming belongs to 2 deep-mode finders")

    def test_a_category_no_agent_has(self) -> None:
        self.edit("references/deep-mode.md", "`ai_slop`,", "`ai_slop`, `made_up`,")
        self.assert_rejected("deep mode lists unknown category made_up")


if __name__ == "__main__":
    unittest.main()
