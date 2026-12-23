# Deep Mode: Six Narrower Finders

The same categories as the three agents, split finer. Each finder uses its parent
agent's instructions and output format, restricted to the categories in its row. Every
category belongs to exactly one finder. Checking, merging and approval are unchanged.

| Finder | Parent instructions | Categories |
|---|---|---|
| deadcode | hygiene | `dead_code`, `stale_state` |
| slop | hygiene | `ai_slop`, `redundant_abstraction` |
| reuse | clarity | `duplication`, `utility_discovery`, `leaky_abstraction` |
| readability | clarity | `naming`, `structure`, `consistency`, `comments` |
| failures | correctness | `silent_failure`, `memory_leak` |
| performance | correctness | `concurrency`, `n_plus_one`, `performance` |

`utility_discovery` moves here from Hygiene and `leaky_abstraction` from Correctness.
`leaky_abstraction` keeps its RISKY floor wherever it is found.

Tell each finder its name, and to put that name in `agent`. Then name all six to the
merge step, so a finder that never reported shows up as not checked:

`findings.py merge deadcode.json slop.json reuse.json readability.json failures.json performance.json --out merged.json --scope FILES --expect deadcode slop reuse readability failures performance`
