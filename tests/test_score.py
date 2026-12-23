from __future__ import annotations

import json
import unittest

from helpers import RepoCopyTestCase, run_script


class ScoreTests(RepoCopyTestCase):
    def score(self, findings: list[dict], *options: str):
        path = self.repo / "findings.json"
        path.write_text(json.dumps({"findings": findings}), encoding="utf-8")
        return run_script(self.repo, "score.py", str(path), *options)

    def sample(self) -> list[dict]:
        text = (self.repo / "evals/findings.sample.json").read_text(encoding="utf-8")
        return json.loads(text)["findings"]

    def total_row(self, output: str) -> list[str]:
        return next(l for l in output.splitlines() if l.startswith("TOTAL")).split()

    def test_sample_report_scores_full_marks(self) -> None:
        result = self.score(self.sample())
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.total_row(result.stdout)[-1], "1.00")

    def test_missed_issue_lowers_recall(self) -> None:
        result = self.score(self.sample()[1:])
        precision, recall = self.total_row(result.stdout)[-3:-1]
        self.assertEqual(precision, "1.00")
        self.assertLess(float(recall), 1.0)

    def test_unknown_issue_lowers_precision(self) -> None:
        extra = {"language": "python", "category": "naming", "subcategory": "invented"}
        result = self.score(self.sample() + [extra])
        precision, recall = self.total_row(result.stdout)[-3:-1]
        self.assertLess(float(precision), 1.0)
        self.assertEqual(recall, "1.00")

    def test_report_that_finds_nothing_real_fails(self) -> None:
        wrong = {"language": "python", "category": "naming", "subcategory": "invented"}
        self.assertEqual(self.score([wrong]).returncode, 1)

    def test_threshold_can_be_lowered(self) -> None:
        partial = self.sample()[1:]
        self.assertEqual(self.score(partial).returncode, 1)
        self.assertEqual(self.score(partial, "--min-f1", "0.9").returncode, 0)

    def test_finding_on_clean_code_counts_against_the_score(self) -> None:
        # Same category as a seeded issue, so only the file gives it away.
        sample = self.sample()
        seeded = next(f for f in sample if f["language"] == "typescript")
        extra = dict(seeded, file="fixtures/typescript/clean.ts")
        result = self.score(sample + [extra])
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertLess(float(self.total_row(result.stdout)[-3]), 1.0)

    def test_right_category_in_the_wrong_place(self) -> None:
        sample = self.sample()
        moved = dict(sample[0], line=sample[0]["line"] + 30)
        result = self.score([moved] + sample[1:])
        self.assertEqual(result.returncode, 1, result.stdout)
        recall, precision = float(self.total_row(result.stdout)[-2]), float(self.total_row(result.stdout)[-3])
        self.assertLess(recall, 1.0)
        self.assertLess(precision, 1.0)

    def test_right_place_in_the_wrong_file(self) -> None:
        sample = self.sample()
        elsewhere = dict(sample[0], file="other/thing.ts")
        self.assertEqual(self.score([elsewhere] + sample[1:]).returncode, 1)

    def test_issue_in_two_places_does_not_cover_the_gap(self) -> None:
        sample = self.sample()
        names = {"language": "typescript", "category": "naming", "subcategory": "generic_name",
                 "file": "fixtures/typescript/messy.ts"}
        others = [f for f in sample if (f["language"], f["subcategory"]) != ("typescript", "generic_name")]
        self.assertEqual(self.score(others + [dict(names, line=43)]).returncode, 0)
        self.assertEqual(self.score(others + [dict(names, line=25)]).returncode, 1)

    def test_same_issue_reported_twice_is_not_an_error(self) -> None:
        sample = self.sample()
        self.assertEqual(self.score(sample + [sample[0]]).returncode, 0)

    def test_empty_report_fails(self) -> None:
        self.assertEqual(self.score([]).returncode, 1)


if __name__ == "__main__":
    unittest.main()
