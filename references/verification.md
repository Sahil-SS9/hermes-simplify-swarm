# Proving a Cleanup Is Safe

A green test run only means something if the tests passed before the edit and at
least as many ran afterwards. A cleanup that deletes or skips a test also goes green.

## The test check

`scripts/testgate.py` ships with this skill. Run it from the folder the tests are
normally run from, with the test command as one quoted argument and a state file
outside the project:

1. **Before any edit:** `python3 <skill-dir>/scripts/testgate.py before --state FILE -- "COMMAND"`
2. **After each batch of edits:** the same with `after`.

| Exit | Meaning | What to do |
|---|---|---|
| 0 | Tests pass, as many ran as before | Keep the edits |
| 1 | Tests fail, fewer ran, or they failed before you started | Before: apply nothing. After: restore the snapshot |
| 3 | Tests pass, but the number that ran is unknown or zero | Treat as unproven (below) |

`go test` reports no count without `-v`, so add `-v`.

Without Python: run the tests before the first edit, stop if they fail, and compare
the number of tests run before and after by reading the output.

## Unproven edits

When there are no tests, or the count cannot be read, do not apply tiers wholesale.
Apply only the edits the user picks by name, run a syntax check and an import smoke
test, and label each one **unproven** in the final report.

## Verification ladder

Make the strongest rung the project supports pass, working up from the cheapest. Run
each from its usual folder, so a test runner cannot find nothing and pass:

1. **Syntax**: `ast.parse` / `tsc --noEmit` / `go build` / `cargo check`
2. **Smoke**: import and instantiate the changed module
3. **Unit**: the test check above
4. **Integration**: tests exercising cross-module paths
5. **Build / deploy**: `{project_build_command}`, lint, typecheck

All must pass. If any fails, restore the last tier's snapshots, newest first, and report.
