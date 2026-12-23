from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import child_env

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def finding(ident: str, **changes) -> dict:
    base = {"id": ident, "file": "a.py", "line": 3, "language": "python", "category": "dead_code",
            "subcategory": "unused_import", "description": "d", "current_code": "import os",
            "suggested_change": None, "confidence": "high", "override_risk": "SAFE",
            "evidence": "searched: no use"}
    return dict(base, **changes)


class FindingsCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()

    def tool(self, *args: str):
        done = subprocess.run([sys.executable, str(SCRIPTS / "findings.py"), *args], cwd=self.dir,
                              capture_output=True, text=True)
        self.assertNotIn("Traceback", done.stderr)
        return done

    def report(self, agent: str, *findings: dict, **extra) -> str:
        path = self.dir / f"{agent}.json"
        path.write_text(json.dumps(dict({"agent": agent, "findings": list(findings)}, **extra)))
        return path.name

    def merge(self, *args: str, code: int = 0) -> dict:
        done = self.tool("merge", *args, "--out", "merged.json")
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.output = done.stdout
        return json.loads((self.dir / "merged.json").read_text())


class MergeTests(FindingsCase):
    def test_every_finding_is_accounted_for(self) -> None:
        one = self.report("hygiene", finding("hyg-001"), finding("hyg-002", line=9),
                          {"id": "hyg-003", "file": "a.py"})
        two = self.report("clarity", finding("cla-001"))
        merged = self.merge(one, two)
        self.assertEqual(merged["counts"], {"in": 4, "kept": 2, "duplicates": 1, "rejected": 1})
        self.assertIn("evidence", merged["rejected"][0]["reason"])

    def test_one_agent_listing_two_things_on_one_line_keeps_both(self) -> None:
        one = self.report("hygiene", finding("h1", current_code="os"), finding("h2", current_code="sys"))
        two = self.report("clarity", finding("c1", current_code="os"))
        merged = self.merge(one, two)
        self.assertEqual(merged["counts"], {"in": 3, "kept": 2, "duplicates": 1, "rejected": 0})
        self.assertEqual(sorted(f["current_code"] for f in merged["findings"]), ["os", "sys"])

    def test_the_type_of_change_sets_the_lowest_tier(self) -> None:
        cases = {"unused_import": "SAFE", "commented_code": "SAFE", "generic_name": "CAREFUL",
                 "nested_ternary": "CAREFUL", "something_new": "CAREFUL"}
        findings = [finding(f"x-{i}", line=i, subcategory=name) for i, name in enumerate(cases)]
        findings += [finding("y", line=90, category="silent_failure", subcategory="empty_catch"),
                     finding("z", line=91, category="concurrency", subcategory="race"),
                     finding("p", line=92, breaking_change=True)]
        tiers = {f["id"]: f["tier"] for f in self.merge(self.report("hygiene", *findings))["findings"]}
        self.assertEqual([tiers[f"x-{i}"] for i in range(len(cases))], list(cases.values()))
        self.assertEqual((tiers["y"], tiers["z"], tiers["p"]), ("RISKY", "RISKY", "RISKY"))

    def test_a_tier_is_never_lowered(self) -> None:
        merged = self.merge(self.report("hygiene", finding("h", override_risk="RISKY")),
                            self.report("clarity", finding("c")))
        self.assertEqual(merged["findings"][0]["tier"], "RISKY")

    def test_agreement_raises_priority_not_safety(self) -> None:
        risky = dict(category="silent_failure", subcategory="empty_catch")
        reports = [self.report(a, finding(f"{a}-shared", line=50, **risky))
                   for a in ("hygiene", "clarity", "correctness")]
        (self.dir / "extra.json").write_text(json.dumps(
            {"agent": "correctness", "findings": [finding("alone", line=10, **risky)]}))
        found = self.merge(*reports, "extra.json")["findings"]
        self.assertEqual([(f["tier"], f["priority"]) for f in found], [("RISKY", 3), ("RISKY", 1)])
        self.assertEqual(found[0]["line"], 50)

    def test_fenced_json_is_read(self) -> None:
        body = json.dumps({"agent": "hygiene", "findings": [finding("h")]})
        (self.dir / "f.json").write_text(f"Here you go:\n```json\n{body}\n```\n")
        self.assertEqual(self.merge("f.json")["counts"]["kept"], 1)

    def test_unreadable_report_is_never_dropped_silently(self) -> None:
        (self.dir / "bad.json").write_text("{ not json")
        merged = self.merge(self.report("hygiene", finding("h")), "bad.json", "missing.json", code=2)
        self.assertEqual([e["report"] for e in merged["errors"]], ["bad.json", "missing.json"])
        self.assertEqual(merged["counts"]["kept"], 1)

    def test_repeated_ids_are_made_unique(self) -> None:
        merged = self.merge(self.report("hygiene", finding("h"), finding("h", line=8)))
        self.assertEqual(len({f["id"] for f in merged["findings"]}), 2)

class NotCheckedTests(FindingsCase):
    def reports(self, **extra) -> list[str]:
        return [self.report("hygiene", **extra), self.report("clarity"), self.report("correctness")]

    def test_clean_only_when_everything_was_checked(self) -> None:
        merged = self.merge(*self.reports(), "--scope", "a.py", "b.ts")
        self.assertEqual(merged["not_checked"], [])
        self.assertIn("NO ISSUES FOUND", self.output)

    def test_files_an_agent_skipped(self) -> None:
        skipped = [{"file": "big.py", "reason": "too large"}]
        merged = self.merge(*self.reports(not_checked=skipped), "--scope", "big.py")
        self.assertEqual(merged["not_checked"], [{"file": "big.py", "agent": "hygiene", "reason": "too large"}])
        self.assert_not_clean()

    def test_an_agent_that_never_reported(self) -> None:
        merged = self.merge(self.report("hygiene"), self.report("clarity"), "--scope", "a.py")
        self.assertEqual([(n["agent"], n["file"]) for n in merged["not_checked"]], [("correctness", "a.py")])
        self.assert_not_clean()

    def test_a_deep_mode_finder_that_never_reported(self) -> None:
        names = ["deadcode", "slop", "reuse", "readability", "failures", "performance"]
        reports = [self.report(n) for n in names[:-1]]
        merged = self.merge(*reports, "--scope", "a.py", "--expect", *names)
        self.assertEqual([n["agent"] for n in merged["not_checked"]], ["performance"])
        self.assert_not_clean()

    def test_unsupported_language(self) -> None:
        merged = self.merge(*self.reports(), "--scope", "main.zig")
        self.assertEqual(merged["not_checked"][0]["reason"], "unsupported language")
        self.assert_not_clean()

    def test_rejected_findings_are_not_a_clean_result(self) -> None:
        self.merge(self.report("hygiene", {"id": "h"}), self.report("clarity"),
                   self.report("correctness"), "--scope", "a.py")
        self.assert_not_clean()

    def assert_not_clean(self) -> None:
        self.assertNotIn("NO ISSUES FOUND", self.output)
        self.assertIn("NOT A CLEAN RESULT", self.output)

class CheckerTests(FindingsCase):
    def setUp(self) -> None:
        super().setUp()
        self.merge(self.report("hygiene", finding("h1"), finding("h2", line=9)),
                   self.report("clarity", finding("c1", file="b.py", subcategory="generic_name")))

    def verdicts(self, name: str, *rows: tuple) -> str:
        body = [{"id": i, "verdict": v, "evidence": e} for i, v, e in rows]
        (self.dir / name).write_text(json.dumps({"verdicts": body}))
        return name

    def apply(self, *files: str, code: int = 0) -> dict:
        done = self.tool("verdicts", "merged.json", *files)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.output = done.stdout
        return json.loads((self.dir / "merged.json").read_text())

    def test_claims_carry_no_opinions(self) -> None:
        self.assertEqual(self.tool("claims", "merged.json", "--out", "claims").returncode, 0)
        batches = sorted((self.dir / "claims").glob("*.json"))
        self.assertEqual(len(batches), 2)  # one per file
        claims = [c for b in batches for c in json.loads(b.read_text())["claims"]]
        self.assertEqual({c["id"] for c in claims}, {"h1", "h2", "c1"})
        for claim in claims:
            for hidden in ("confidence", "evidence", "agents", "priority", "override_risk", "tier"):
                self.assertNotIn(hidden, claim)

    def test_confirmed_and_refuted(self) -> None:
        merged = self.apply(self.verdicts("v.json", ("h1", "confirmed", "searched"),
                                          ("h2", "refuted", "used in x.py"), ("c1", "confirmed", "read")))
        self.assertEqual({f["id"]: f["check"] for f in merged["findings"]}, {"h1": "confirmed", "c1": "confirmed"})
        self.assertEqual([(f["id"], f["check_evidence"]) for f in merged["refuted"]], [("h2", "used in x.py")])
        self.assertIn("REFUTED h2", self.output)

    def test_anything_unclear_is_never_confirmed(self) -> None:
        (self.dir / "broken.json").write_text("nonsense")
        first = self.verdicts("a.json", ("h1", "confirmed", ""), ("h2", "confirmed", "x"), ("zz", "refuted", "x"))
        second = self.verdicts("b.json", ("h2", "refuted", "y"), ("c1", "maybe", "z"))
        merged = self.apply(first, second, "broken.json", code=2)
        self.assertEqual({f["id"]: f["check"] for f in merged["findings"]},
                         {"h1": "not_checked", "h2": "not_checked", "c1": "not_checked"})
        self.assertEqual(merged["refuted"], [])

    def test_no_checker_at_all(self) -> None:
        merged = self.apply("missing.json", code=2)
        self.assertEqual({f["check"] for f in merged["findings"]}, {"not_checked"})


class StatusTests(FindingsCase):
    """A finding can only be called fixed when the code changed and the tests passed after."""

    def setUp(self) -> None:
        super().setUp()
        self.code = self.dir / "a.py"
        self.code.write_text("import os\nx = 1\n")
        self.merge(self.report("hygiene", finding("h", line=1)))
        self.sid = self.script("snapshot.py", "save", "a.py").stdout.strip()

    def script(self, name: str, *args: str):
        env = child_env(GIT_CEILING_DIRECTORIES=str(self.dir.parent))
        return subprocess.run([sys.executable, str(SCRIPTS / name), *args], cwd=self.dir,
                              env=env, capture_output=True, text=True)

    def gate(self, step: str, exit_code: int = 0) -> None:
        self.script("testgate.py", step, "--state", "tests.json", "--", sys.executable, "-c",
                    f"print('Ran 1 test'); raise SystemExit({exit_code})")

    def set(self, status: str, *args: str, ident: str = "h"):
        env = child_env(GIT_CEILING_DIRECTORIES=str(self.dir.parent))
        return subprocess.run([sys.executable, str(SCRIPTS / "findings.py"), "set", "merged.json",
                               ident, status, *args], cwd=self.dir, env=env,
                              capture_output=True, text=True)

    def fixed(self):
        return self.set("fixed", "--snapshot", self.sid, "--tests", "tests.json")

    def status(self) -> str:
        return json.loads((self.dir / "merged.json").read_text())["findings"][0]["status"]

    def assert_refused(self, result, why: str) -> None:
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(why, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.status(), "open")

    def test_fixed_after_a_real_change_and_passing_tests(self) -> None:
        self.gate("before")
        self.code.write_text("x = 1\n")
        self.gate("after")
        self.assertEqual(self.fixed().returncode, 0)
        self.assertEqual(self.status(), "fixed")

    def test_fixed_is_refused_when_the_code_is_still_there(self) -> None:
        self.gate("before")
        self.code.write_text("import os\nx = 2\n")
        self.gate("after")
        self.assert_refused(self.fixed(), "still there")

    def test_fixed_is_refused_without_a_passing_check(self) -> None:
        self.gate("before")
        self.code.write_text("x = 1\n")
        self.assert_refused(self.fixed(), "test check")
        self.gate("after", 1)
        self.assert_refused(self.fixed(), "test check")

    def test_fixed_is_refused_when_no_tests_are_known_to_have_run(self) -> None:
        for output in ("Ran 0 tests in 0.0s", "all good"):
            with self.subTest(output=output):
                self.code.write_text("import os\nx = 1\n")
                for step in ("before", "after"):
                    if step == "after":
                        self.code.write_text("x = 1\n")
                    self.script("testgate.py", step, "--state", "tests.json", "--",
                                sys.executable, "-c", f"print({output!r})")
                self.assert_refused(self.fixed(), "test check")

    def test_fixed_is_refused_if_the_file_changed_after_the_check(self) -> None:
        self.gate("before")
        self.code.write_text("x = 1\n")
        self.gate("after")
        later = (self.dir / "tests.json").stat().st_mtime + 5
        os.utime(self.code, (later, later))
        self.assert_refused(self.fixed(), "after the test check")

    def quoting(self, quote: str, before: str, after: str):
        self.code.write_text(before)
        self.merge(self.report("hygiene", finding("h", line=1, current_code=quote)))
        self.sid = self.script("snapshot.py", "save", "a.py").stdout.strip()
        self.gate("before")
        self.code.write_text(after)
        self.gate("after")
        return self.fixed()

    def test_quote_that_lost_its_indentation(self) -> None:
        before = "def f():\n    for i in x:\n        use(i)\n"
        quote = "for i in x:\n    use(i)"
        self.assert_refused(self.quoting(quote, before, before + "y = 1\n"), "still there")
        self.assertEqual(self.quoting(quote, before, "def f():\n    use_all(x)\n").returncode, 0)

    def test_quote_that_was_never_in_the_file(self) -> None:
        for quote in ("result += item", ""):
            with self.subTest(quote=quote):
                self.assert_refused(self.quoting(quote, "a = 1\n", "a = 2\n"), "not in the saved copy")

    def test_fixed_needs_both_proofs(self) -> None:
        self.assert_refused(self.set("fixed"), "--snapshot")

    def test_rejected_and_deferred_need_a_reason(self) -> None:
        for status in ("rejected", "deferred", "not_checked"):
            with self.subTest(status=status):
                self.assert_refused(self.set(status), "reason")
        self.assertEqual(self.set("deferred", "--reason", "next sprint").returncode, 0)
        self.assertEqual(self.status(), "deferred")

    def test_unknown_finding(self) -> None:
        self.assert_refused(self.set("open", ident="nope"), "no finding")


if __name__ == "__main__":
    unittest.main()
