# Simplify Swarm — Multi-Agent Code Simplification

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-2.1.1-blue.svg)](CHANGELOG.md)
[![CI](https://github.com/Sahil-SS9/hermes-simplify-swarm/actions/workflows/validate.yml/badge.svg)](https://github.com/Sahil-SS9/hermes-simplify-swarm/actions/workflows/validate.yml)

Most code simplification tools check for style and lint violations. Simplify
Swarm breaks your diff into **risk tiers** and cleans with surgical precision.

Three parallel, read-only agents attack the same diff from different angles, then
a consolidator merges their findings and applies them in SAFE → CAREFUL → RISKY
order — with a hard approval gate so nothing changes until you've seen the report.

- **Hygiene** hunts dead code, AI slop, pass-through wrappers, and stale state — the stuff that rots silently.
- **Clarity** goes after duplication, naming rot, nested ternaries, and structural bloat — the stuff that makes your teammates sigh.
- **Correctness** traces N+1 queries, memory leaks, concurrency races, leaky abstractions, and silent failures — the stuff that breaks at 3am.

Simplify Swarm is **harness-agnostic**: it follows the open Agent Skills standard
and runs on any agent harness or model that can spawn parallel read-only workers
and collect structured JSON. The swarm pattern, agent definitions, and language
packs are independent of any specific harness.

## Contents

- [How it works](#how-it-works)
- [The three agents](#the-three-agents)
- [Risk tiers & the approval gate](#risk-tiers--the-approval-gate)
- [Supported languages](#supported-languages)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Benchmark & testing](#benchmark--testing)
- [Security](#security)
- [Contributing](#contributing)
- [License](#license)

## How it works

```
┌──────────────────────────────────────────┐
│         Simplify Swarm Orchestrator       │
│  1. Scope detection (git diff)            │
│  2. Parallel dispatch (3 agents)          │
│  3. Consolidation (merge + dedupe)        │
│  4. Approval gate (HARD STOP)             │
│  5. Tiered application (SAFE→CAREFUL→RISKY)│
└──────────┬───────────┬───────────┬───────┘
           ▼           ▼           ▼
    ┌──────────┐ ┌──────────┐ ┌──────────────┐
    │ Hygiene  │ │ Clarity  │ │ Correctness  │
    │ (SAFE)   │ │(CAREFUL) │ │ (RISKY)      │
    └────┬─────┘ └────┬─────┘ └──────┬───────┘
         └────────────┴──────────────┘
                      ▼
              ┌─────────────┐
              │ Consolidator│
              └─────────────┘
```

The swarm is **read-only during analysis** — it finds problems, it doesn't touch
your code until you've seen the consolidated report. Opt-in only, no auto-trigger.
Run `/simplify` (or just say "simplify my changes") when you want to know what you
actually shipped.

## The three agents

| Agent | What it hunts | Examples |
|-------|--------------|---------|
| **Hygiene** (SAFE) | Dead code, AI slop, redundant abstractions, stale state, utility discovery | Unused imports, `as any` casts, pass-through wrappers, duplicate state stores |
| **Clarity** (CAREFUL) | Duplication, naming, structure, consistency, comments | Nested ternaries, `data`/`temp` variables, 80-line functions, mixed arrow/function styles |
| **Correctness** (RISKY) | N+1 queries, memory leaks, concurrency, leaky abstractions, silent failures | ORM queries in loops, unclosed resources, race conditions, empty catch blocks |

Each agent returns structured JSON with a confidence and a risk override, so the
consolidator can triage findings — not just merge prose.

## Risk tiers & the approval gate

| Tier | What happens | Examples |
|------|-------------|---------|
| **SAFE** | Applied first, once approved | Unused imports, dead branches, commented-out code, pass-through wrappers |
| **CAREFUL** | Applied one file at a time with test verification | Renames, nested-ternary flattening, extracted helpers, magic-number constants |
| **RISKY** | Flagged for you to decide — never auto-applied | N+1 restructures, public API changes, concurrency fixes, error-handling changes |

Before the report is shown, the consolidator verifies each high-confidence /
RISKY finding against the code itself (re-reading the cited line and both sides
of the call chain) and reports a correction rate — how many agent findings
survived verification.

**The approval gate is hard.** After the consolidation report, the swarm stops
and asks:

```
Apply which tiers? [SAFE / SAFE+CAREFUL / all / none / pick items]
```

Nothing is applied — including SAFE — until you answer. The only exceptions are
explicit pre-authorisation ("simplify and apply everything safe") or
`auto_apply: true` in the project config (see [Configuration](#configuration)).

**Your unfinished work stays yours.** The swarm saves each file before editing it. If
a test fails, it undoes its own edits and leaves your uncommitted changes in place. It
does not commit unless you ask and your tree was clean when it started.

**Do not save files while the swarm is editing or undoing.** An edit you save while it
is still editing is undone along with its own if a check then fails. A copy is kept, but
you have to fetch it from the snapshot folder. During an undo, a save that lands between
the last check of a file and its replacement is lost, with no copy kept. With the undo
tool that gap is usually under a millisecond, longer on a busy machine. Without Python the
agent undoes by hand over several seconds: a save made then is normally kept in a side
folder, but you have to fetch it from there.

## What the scripts do

The judgement calls stay with the agents. These steps are scripts, so they are the same
every time (Python 3.10 or newer, no packages):

| Script | Job |
|---|---|
| `snapshot.py` | Undo only the swarm's own edits |
| `testgate.py` | Tests passed before, and no fewer ran after |
| `findings.py` | Merge findings, set risk floors, track each to closure, list what was not checked |
| `measure.py` | Lines and Python complexity before and after |

## Supported languages

| Language | Coverage |
|----------|----------|
| TypeScript / JavaScript | N+1, leaks, concurrency, silent failures, slop, naming |
| Python | N+1, leaks, concurrency, silent failures, slop, naming |
| Go | N+1, leaks, concurrency, silent failures, slop, naming |
| Rust | Ownership-aware: `unsafe`, ignored `Result`, needless clones, lock-across-await |

Per-language detector catalogues live in
[`references/language-packs/`](references/language-packs/). To add a language
(Zig, Kotlin, Java, C#), see [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Installation

Simplify Swarm follows the open Agent Skills standard: a `SKILL.md` plus
`references/` and `scripts/` folders. Install it wherever your harness loads skills:

```bash
git clone https://github.com/Sahil-SS9/hermes-simplify-swarm.git && \
mkdir -p <your-harness-skill-dir>/simplify-swarm && \
cp -r hermes-simplify-swarm/SKILL.md hermes-simplify-swarm/references \
  hermes-simplify-swarm/scripts <your-harness-skill-dir>/simplify-swarm/
```

To update an existing copy, run these from the folder that holds your clone:

```bash
git -C hermes-simplify-swarm pull && \
cp -r hermes-simplify-swarm/SKILL.md hermes-simplify-swarm/references \
  hermes-simplify-swarm/scripts <your-harness-skill-dir>/simplify-swarm/
```

Check your harness's documentation for where it loads skills from. No
config or packages to install. The undo tool uses Python 3.10 or newer; without it,
the skill saves copies by hand instead.

## Quick start

```
"simplify my changes"
/cleanup
"deslop this module"
"/simplify focus on correctness"
"simplify deep"
```

**Checking** (`simplify and check`, or `check: true`) is off by default. A second agent tries
to disprove each finding. It costs more model calls and has not been shown to improve
accuracy.

**Deep mode** (`simplify deep`, or `mode: deep` in the config) splits the same categories
across six narrower finders. It makes more model calls. In one small test it found 20% more
real issues (see [BENCHMARK.md](BENCHMARK.md#standard-against-deep-mode)). Standard mode is the default.

The skill auto-detects scope via `git diff`. Focus modifiers narrow the swarm to
one or two agents (`focus on safety`, `focus on readability`, `focus on
performance`). Dry run: "simplify but don't change anything".

## Configuration

Optional `.simplify-swarm.yaml` in your project root:

```yaml
simplify:
  auto_apply: true          # skip approval for SAFE+CAREFUL tiers
  skip_patterns:
    - "*.test.*"
    - "*.generated.*"
  max_file_lines: 800
```

## Benchmark & testing

The repo ships a deterministic validator and a detection benchmark:

```bash
python3 scripts/validate.py                          # structure, links and unsafe instructions
python3 scripts/score.py evals/findings.sample.json  # scorer self-check, not a swarm result
```

`evals/` contains messy-code fixtures with seeded issues across all four
languages, plus negative fixtures (clean code and red-herring guards that must
produce zero findings) so `scripts/score.py` measures precision as well as
recall. See [`BENCHMARK.md`](BENCHMARK.md) for the methodology and honest
limitations.

## Detection guarantees

- **Performance findings need a measurable basis** — no raw "this is slow" claims.
- **Uncovered swallowed errors are RISKY** — an empty catch with no test coverage
  is flagged RISKY, not auto-applied.
- **Negative fixtures guard precision** — clean / red-herring code must produce
  zero findings.
- **Tests must have passed before**, and at least as many must run afterwards.
- **Fixed means proven** — the code changed and the tests passed since.
- **Silence is not a clean result** — unchecked files are listed.
- **Verify-before-apply** — the consolidator re-reads high-confidence / RISKY
  findings against the code and reports a correction rate.
- **Correction feedback loop** — real-world false positives and negatives feed
  back into better detection, gated on the eval score.

Full scope and owners in [`BENCHMARK.md`](BENCHMARK.md) → "Detection guarantees".

## Security

This is an installable skill, so its own content and the channel that changes it
are the attack surface. The threat model, enforced boundaries (read-only
analysis, human-in-the-loop application), and contribution-review rules are in
[`SECURITY.md`](SECURITY.md). Report vulnerabilities privately, not in a public
issue.

## Contributing

Language packs, detection patterns, and bug reports are welcome — see
[`CONTRIBUTING.md`](CONTRIBUTING.md). The highest-value contribution is a
*correction* (a real false positive or false negative); the feedback loop that
turns corrections into better detection is in
[`references/corrections.md`](references/corrections.md). MIT-licensed; see
[`LICENSE`](LICENSE).

## Credits

Built by [Sahil Saghir](https://github.com/Sahil-SS9) (KENSEI). Inspired by prior
code-simplification research and the Agent Skills open standard. Design rationale
is documented in [`references/decisions.md`](references/decisions.md).

## License

MIT — use it, fork it, ship it.
