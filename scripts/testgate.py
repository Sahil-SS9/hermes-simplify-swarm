#!/usr/bin/env python3
"""Check the tests before and after a cleanup.

    python3 scripts/testgate.py before --state FILE -- COMMAND ...
    python3 scripts/testgate.py after  --state FILE -- COMMAND ...

`before` refuses to continue if the tests already fail, and records how many ran.
`after` needs a pass with at least as many tests run, so a cleanup cannot go
green by deleting or skipping one. Put FILE outside the project.

A single quoted COMMAND is run by the shell, and may not pipe or chain the tests in
a way that loses their exit code (`|`, `||`, `;`, `&`). Counts are read from unittest,
pytest, Jest, Vitest, node:test, `go test -v` and Cargo output.

Stdlib-only. Exit 0 passed, 1 failed or refused, 3 passed but unproven because
the number of tests could not be read or was zero.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path


def count_tests(output: str) -> int | None:
    """How many tests actually ran, or None if the output does not say.

    One command can run several runners, so every summary found is added up.
    """
    output = re.sub(r"\x1b\[[0-9;]*m", "", output)
    found: list[int] = []
    ran = re.findall(r"^Ran (\d+) tests?(?: in [\d.]+s)?\s*$", output, re.M)
    if ran:  # unittest. Bun's "Ran N tests across" includes skips and is not matched.
        skipped = sum(map(int, re.findall(r"^(?:OK|FAILED) \(.*?skipped=(\d+)", output, re.M)))
        found.append(sum(map(int, ran)) - skipped)
    for p, f in re.findall(r"^test result: \w+\. (\d+) passed; (\d+) failed", output, re.M):
        found.append(int(p) + int(f))  # cargo
    found += map(int, re.findall(r"^(?:\u2139|#) (?:pass|fail) (\d+)$", output, re.M))  # node
    found += map(int, re.findall(r"^\s*(\d+) (?:pass|fail)$", output, re.M))  # bun
    go = re.findall(r"^\s*--- (?:PASS|FAIL):", output, re.M)
    if go:
        found.append(len(go))
    # Jest ("Tests: 3 passed"), Vitest ("Tests  3 passed (3)") and pytest's summary.
    for line in re.findall(r"^\s*Tests:?\s+(.*(?:passed|failed).*)$", output, re.M) + re.findall(
            r"^(?:=+ )?(\d+ (?:passed|failed)\b.*\bin [\d.]+s.*)$", output, re.M):
        found += map(int, re.findall(r"(\d+) (?:passed|failed)\b", line))
    return sum(found) if found else None


# A runner's own summary saying something failed, whatever the exit code claims.
FAILURE_RE = re.compile(
    r"^FAILED \(|^FAIL(?:\t| |$)|^\s*--- FAIL:|^test result: FAILED"
    r"|^(?:\u2139|#) fail [1-9]|^\s*[1-9]\d* fail$"
    r"|^\s*Tests:?\s+.*\b[1-9]\d* failed"
    r"|^(?:=+ )?(?:\d+ \w+, )*[1-9]\d* (?:failed|errors?)\b.*\bin [\d.]+s",
    re.M,
)


def hides_exit_code(line: str) -> bool:
    """True if the shell would report something other than the tests' own result."""
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        return any(token in ("|", "||", "|&", ";", "&") for token in lexer)
    except ValueError:  # unbalanced quotes: the shell will report that itself
        return False


def run(command: list[str]) -> tuple[int, int | None]:
    """Run the tests. The exit code is non-zero too if the output reports failures."""
    shell = len(command) == 1
    done = subprocess.run(command[0] if shell else command, shell=shell,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = done.stdout.decode("utf-8", errors="replace")
    sys.stdout.write(output if output.endswith("\n") else output + "\n")
    code = done.returncode
    if code == 0 and FAILURE_RE.search(re.sub(r"\x1b\[[0-9;]*m", "", output)):
        print("the output reports failures although the command exited 0")
        code = 1
    return code, count_tests(output)


def before(state: Path, command: list[str]) -> int:
    state.unlink(missing_ok=True)
    code, count = run(command)
    if code != 0:
        print(f"STOP: the tests already fail (exit {code}). Apply nothing.")
        return 1
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps({"count": count}), encoding="utf-8")
    print(f"recorded: {count} tests ran" if count is not None else "recorded: test count unknown")
    return 0


def after(state: Path, command: list[str]) -> int:
    try:
        expected = json.loads(state.read_text(encoding="utf-8"))["count"]
    except (OSError, ValueError, KeyError):
        print(f"FAIL: no record from `before` in {state}")
        return 1
    code, count = run(command)
    proven = code == 0 and expected is not None and count is not None and count > 0
    # Remembered so that a finding is only marked fixed after a proven pass.
    result = "fail" if code or (proven and count < expected) else "pass" if proven else "unproven"
    state.write_text(json.dumps({"count": expected, "after": result}), encoding="utf-8")
    if code != 0:
        print(f"FAIL: the tests fail (exit {code})")
        return 1
    if expected is None or count is None or count == 0:
        print("UNPROVEN: the tests pass, but the number that ran is unknown or zero")
        return 3
    if count < expected:
        print(f"FAIL: fewer tests ran: {expected} before, {count} after")
        return 1
    print(f"PASS: {count} tests ran ({expected} before)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the tests before and after a cleanup.")
    parser.add_argument("step", choices=("before", "after"))
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("command", nargs="+")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")
    if len(args.command) == 1 and hides_exit_code(args.command[0]):
        print("STOP: that command hides the exit code of the tests. Give it without "
              "pipes, ';', '||' or '&'.")
        return 1
    return (before if args.step == "before" else after)(args.state, args.command)


if __name__ == "__main__":
    sys.exit(main())
