from __future__ import annotations

import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "testgate.py"


class GateTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.state = self.dir / "state.json"

    def gate(self, step: str, output: str, exit_code: int = 0):
        """Run the gate around a fake test command that prints `output`."""
        fake = self.dir / "fake.py"
        fake.write_text(f"import sys\nprint({output!r})\nsys.exit({exit_code})\n")
        return subprocess.run(
            [sys.executable, str(SCRIPT), step, "--state", str(self.state), "--",
             sys.executable, str(fake)], capture_output=True, text=True, cwd=self.dir)

    def assert_code(self, result, code: int, text: str = "") -> None:
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertIn(text, result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_same_tests_passing(self) -> None:
        self.assert_code(self.gate("before", "Ran 4 tests in 0.1s\n\nOK"), 0, "4 tests ran")
        self.assert_code(self.gate("after", "Ran 4 tests in 0.1s\n\nOK"), 0, "PASS")

    def test_already_failing_tests_block_the_apply(self) -> None:
        self.assert_code(self.gate("before", "Ran 4 tests", 1), 1, "already fail")
        self.assertFalse(self.state.exists())

    def test_failing_after(self) -> None:
        self.gate("before", "Ran 4 tests")
        self.assert_code(self.gate("after", "Ran 4 tests", 1), 1, "FAIL")

    def test_a_test_that_disappeared(self) -> None:
        self.gate("before", "Ran 4 tests")
        self.assert_code(self.gate("after", "Ran 3 tests"), 1, "4 before, 3 after")

    def test_a_test_that_became_skipped(self) -> None:
        self.gate("before", "Ran 4 tests\nOK")
        self.assert_code(self.gate("after", "Ran 4 tests\nOK (skipped=1)"), 1, "4 before, 3 after")

    def test_unreadable_count_is_not_a_pass(self) -> None:
        self.assert_code(self.gate("before", "all good"), 0, "count unknown")
        self.assert_code(self.gate("after", "all good"), 3, "UNPROVEN")

    def test_count_lost_afterwards_is_not_a_pass(self) -> None:
        self.gate("before", "Ran 4 tests")
        self.assert_code(self.gate("after", "all good"), 3, "UNPROVEN")

    def test_no_tests_at_all_is_not_a_pass(self) -> None:
        self.gate("before", "Ran 0 tests")
        self.assert_code(self.gate("after", "Ran 0 tests"), 3, "UNPROVEN")

    def test_failed_before_drops_an_older_record(self) -> None:
        self.gate("before", "Ran 4 tests")
        self.gate("before", "Ran 4 tests", 1)
        self.assert_code(self.gate("after", "Ran 4 tests"), 1, "no record")

    def test_after_without_before(self) -> None:
        self.assert_code(self.gate("after", "Ran 4 tests"), 1, "no record")

    def test_command_given_as_one_shell_line(self) -> None:
        line = f"cd . && {shlex.quote(sys.executable)} -c \"print('Ran 2 tests')\""
        result = subprocess.run([sys.executable, str(SCRIPT), "before", "--state", str(self.state),
                                 "--", line], capture_output=True, text=True, cwd=self.dir)
        self.assert_code(result, 0, "2 tests ran")

    def shell(self, line: str):
        return subprocess.run([sys.executable, str(SCRIPT), "before", "--state", str(self.state),
                               "--", line], capture_output=True, text=True, cwd=self.dir)

    def test_command_that_hides_its_exit_code_is_refused(self) -> None:
        run = f"{shlex.quote(sys.executable)} -c \"print('Ran 2 tests in 0.1s')\""
        for line in (f"{run} | tail -5", f"{run} 2>&1 | tail -5", f"{run} || true",
                     f"{run}; echo done", f"{run} |& cat", f"{run} &"):
            with self.subTest(line=line):
                result = self.shell(line)
                self.assert_code(result, 1, "hides the exit code")
                self.assertFalse(self.state.exists())

    def test_quoted_and_redirected_characters_are_not_operators(self) -> None:
        run = f"{shlex.quote(sys.executable)} -c \"print('Ran 2 tests in 0.1s')\""
        for line in (f"cd . && {run} 2>&1", f"{run} 'a|b;c' > out.txt 2>&1 && cat out.txt"):
            with self.subTest(line=line):
                self.assert_code(self.shell(line), 0, "2 tests ran")

    def test_output_that_reports_failures_fails_whatever_the_exit_code(self) -> None:
        outputs = {
            "unittest": "Ran 3 tests in 0.1s\n\nFAILED (failures=1)",
            "pytest": "===== 1 failed, 2 passed in 0.10s =====",
            "pytest error": "===== 3 passed, 1 error in 0.10s =====",
            "jest": "Tests:       1 failed, 2 passed, 3 total",
            "vitest": "      Tests  1 failed | 2 passed (3)",
            "node": "\u2139 pass 2\n\u2139 fail 1",
            "go": "--- FAIL: TestA (0.00s)\nFAIL\nFAIL\tx\t0.002s",
            "cargo": "test result: FAILED. 2 passed; 1 failed; 0 ignored;",
            "bun": " 2 pass\n 1 fail\nRan 3 tests across 1 file.",
        }
        for name, output in outputs.items():
            with self.subTest(runner=name):
                self.assert_code(self.gate("before", output), 1, "already fail")
                self.gate("before", "Ran 3 tests in 0.1s")
                self.assert_code(self.gate("after", output), 1, "FAIL")

    def test_passing_output_that_mentions_failure_words(self) -> None:
        ok = "test_login_failed_twice ... ok\n2 failed logins recorded\nRan 3 tests in 0.1s\n\nOK"
        self.assert_code(self.gate("before", ok), 0, "3 tests ran")

    def test_bun_skips_are_not_counted(self) -> None:
        skipped = "bun test v1.4\n 0 pass\n 3 skip\n 0 fail\nRan 3 tests across 1 file. [8ms]"
        self.assert_code(self.gate("before", " 3 pass\n 0 fail\nRan 3 tests across 1 file."), 0, "3 tests ran")
        self.assert_code(self.gate("after", skipped), 3, "UNPROVEN")

    def test_two_runners_are_added_up(self) -> None:
        both = "      Tests  2 passed (2)\n2 passed in 0.01s"
        self.assert_code(self.gate("before", both), 0, "4 tests ran")
        self.assert_code(self.gate("after", "      Tests  2 passed (2)\n1 passed in 0.01s"), 1, "4 before, 3 after")

    def test_passing_go_suite_that_prints_fail_lines(self) -> None:
        output = "=== RUN   TestOuter\n--- FAIL: TestInner (0.00s)\n--- PASS: TestOuter (0.00s)\nok  \tx\t0.002s"
        self.assert_code(self.gate("before", output), 0, "2 tests ran")

    def test_reads_each_runner(self) -> None:
        outputs = {
            "pytest": ("===== 3 passed, 2 skipped in 0.10s =====", 3),
            "pytest quiet": ("3 passed in 0.01s", 3),
            "jest": ("Tests:       1 skipped, 3 passed, 4 total", 3),
            "vitest": (" Test Files  1 passed (1)\n      Tests  3 passed (3)", 3),
            "node": ("\u2139 tests 3\n\u2139 pass 3\n\u2139 fail 0", 3),
            "go verbose": ("=== RUN   TestA\n--- PASS: TestA (0.00s)\n    --- PASS: TestA/x (0.00s)\nok  x", 2),
            "cargo": ("test result: ok. 2 passed; 0 failed; 1 ignored;\ntest result: ok. 1 passed; 0 failed;", 3),
        }
        for name, (output, count) in outputs.items():
            with self.subTest(runner=name):
                self.assert_code(self.gate("before", output), 0, f"{count} tests ran")


if __name__ == "__main__":
    unittest.main()
