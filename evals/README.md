# Evals

The eval harness measures whether the swarm *catches* what it is designed to
catch. It is a detection benchmark, not a style benchmark. The full set of
v2.0.0 detection guarantees is enumerated in `BENCHMARK.md` → "Detection
guarantees"; this document covers the eval side (fixtures + scoring).

## Layout

```
evals/
├── manifest.json          # ground-truth seeded issues, keyed by language
├── findings.sample.json   # the oracle: a "perfect" swarm run (F1 should be 1.0)
└── fixtures/
    ├── typescript/messy.ts       # messy code with seeded issues
    ├── typescript/clean.ts       # NEGATIVE: clean code, zero expected findings
    ├── typescript/red-herring.ts # NEGATIVE: guards that look removable but aren't
    ├── python/messy.py
    ├── python/clean.py           # NEGATIVE: clean code, zero expected findings
    ├── go/messy.go
    └── rust/messy.rs
```

Each *messy* fixture is a deliberately messy file with seeded issues across all
three agents' concerns. `manifest.json` lists each seeded issue by `category` and
`subcategory` (the same vocabulary the agent JSON schemas use).

The *negative* fixtures (clean code and red-herring guards) are the precision
half of the benchmark: they contain no real issues, so any finding reported on
one is a false positive. They are listed under the `negative` key in
`manifest.json`, and `scripts/score.py` reports them separately.

The fixtures are **not meant to compile or run** — they illustrate detection
signatures (e.g. the Python fixture references undefined `User`/`Post` ORM
models on purpose). They are inputs for analysis, not execution.

## Scoring

Each seeded issue has a file and line range. A finding counts only if the language,
category, subcategory, file and line (within two) match. Before scoring a real swarm
run, copy the fixtures under neutral names: `messy` and `clean` give the answer away.

The script exits 1 when the total F1 is below `--min-f1` (default 1.0), so it can
block a change. Use a lower number to compare real swarm runs.

`scripts/score.py` compares a findings report to the manifest and reports
precision, recall, and F1 per language and overall.

```bash
# sanity-check the harness itself: the oracle must score F1 = 1.0
python3 scripts/score.py evals/findings.sample.json
```

Matching is by unique `(category, subcategory)` pair per language. This measures
**category coverage** (did the swarm surface every class of issue it should?)
rather than instance-level recall. The trade-off is deliberate: instance-level
line matching is brittle, and category coverage is the signal that matters for
"does the skill know this pattern at all."

## Running the swarm on a fixture

To score a real swarm run:

1. Invoke the skill on the fixture directory (e.g. "simplify
   `evals/fixtures/typescript/messy.ts`") — or, for an untracked fixture, use the
   full file contents as the diff scope (see SKILL.md "When to Use").
2. Consolidate the three agents' JSON into one `findings` array, each entry with
   `language`, `category`, `subcategory`.
3. Run `python3 scripts/score.py <your-findings.json>`.

> **Isolate the fixture from the manifest.** `manifest.json` is the ground truth.
> If the agent has filesystem access to this repo, it can read the manifest and
> "peek" at the answers — which contaminates the recall number. For a clean run,
> copy the fixture to a separate directory (or pass the file contents directly,
> as the untracked-file exception allows) so the agent sees only the code, never
> the answer key.

A result is informative, not pass/fail: precision below ~0.7 signals false
positives (see `references/swarm-triage-pitfalls.md`); recall below ~0.7 signals
a missing detection signature (see `CONTRIBUTING.md` → "Adding detection
patterns").

## Why the red-herring guards are load-bearing

The fixtures carry no explanation, so an agent cannot read the answer. In
`red-herring.ts`, `raw` is `unknown` from an untrusted boundary, so the type check is
needed; `user` can be `undefined` when there is no session, so that guard is too.
