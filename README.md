# Simplify Swarm — Multi-Agent Code Simplification

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-2.0.0-blue.svg)](CHANGELOG.md)
[![CI](https://github.com/Sahil-SS9/hermes-simplify-swarm/actions/workflows/validate.yml/badge.svg)](https://github.com/Sahil-SS9/hermes-simplify-swarm/actions/workflows/validate.yml)

Most code simplification tools check for style and lint violations. Simplify
Swarm breaks your diff into **risk tiers** and cleans with surgical precision.

Three parallel, read-only subagents attack the same diff from different angles,
then a consolidator merges their findings and applies them in SAFE → CAREFUL →
RISKY order — with a hard approval gate so nothing changes until you've seen the
report.

- **Hygiene** hunts dead code, AI slop, pass-through wrappers, and stale state — the stuff that rots silently.
- **Clarity** goes after duplication, naming rot, nested ternaries, and structural bloat — the stuff that makes your teammates sigh.
- **Correctness** traces N+1 queries, memory leaks, concurrency races, leaky abstractions, and silent failures — the stuff that breaks at 3am.

Built by synthesising 11 implementations (Anthropic's code-simplifier, Addy
Osmani's language guidance and Chesterton's Fence, Meta OpenEnv's TDD
integration, GitHub Copilot's structured output, and more — see
[`references/upstream-comparison.md`](references/upstream-comparison.md)).

## Contents

- [How it works](#how-it-works)
- [The three agents](#the-three-agents)
- [Risk tiers & the approval gate](#risk-tiers--the-approval-gate)
- [Supported languages](#supported-languages)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Platforms](#platforms)
- [Benchmark & testing](#benchmark--testing)
- [Compared to simplify-code](#compared-to-simplify-code)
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

**The approval gate is hard.** After the consolidation report, the swarm stops
and asks:

```
Apply which tiers? [SAFE / SAFE+CAREFUL / all / none / pick items]
```

Nothing is applied — including SAFE — until you answer. The only exceptions are
explicit pre-authorisation ("simplify and apply everything safe") or
`auto_apply: true` in the project config (see [Configuration](#configuration)).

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

**Hermes Agent:**

```bash
mkdir -p ~/.hermes/skills/software-development
cd ~/.hermes/skills/software-development
git clone https://github.com/Sahil-SS9/hermes-simplify-swarm.git simplify-swarm
```

**Claude Code:**

```bash
# skill
mkdir -p .claude/skills/simplify-swarm
cp SKILL.md references -r .claude/skills/simplify-swarm/

# subagents (read-only by construction — no Write/Edit tools)
mkdir -p .claude/agents
cp subagents/hygiene.md subagents/clarity.md subagents/correctness.md .claude/agents/
```

No dependencies. No config required. See [`PLATFORMS.md`](PLATFORMS.md) for
dispatch details per platform.

## Quick start

```
"simplify my changes"
/cleanup
"deslop this module"
"/simplify focus on correctness"
```

The skill auto-detects scope via `git diff`. Focus modifiers narrow the swarm to
one or two agents (`focus on safety`, `focus on readability`, `focus on
performance`). Dry run: "simplify but don't change anything".

## Configuration

Optional `.kensei/simplify.yaml` in your project root:

```yaml
simplify:
  auto_apply: true          # skip approval for SAFE+CAREFUL tiers
  skip_patterns:
    - "*.test.*"
    - "*.generated.*"
  max_file_lines: 800
```

## Platforms

The swarm pattern is platform-neutral; only the dispatch step differs. The
reference implementation runs on Hermes Agent via `delegate_task`. On Claude Code
the three agents install as native subagents and run via the `Task` tool. See
[`PLATFORMS.md`](PLATFORMS.md).

## Benchmark & testing

The repo ships a deterministic validator and a detection benchmark:

```bash
python3 scripts/validate.py                          # structure: frontmatter, links, read-only subagents
python3 scripts/score.py evals/findings.sample.json  # oracle sanity check (F1 = 1.0)
```

`evals/` contains messy-code fixtures with seeded issues across all four
languages, and `scripts/score.py` reports precision/recall/F1. See
[`BENCHMARK.md`](BENCHMARK.md) for the methodology and honest limitations.

## Compared to simplify-code

Hermes Agent ships a built-in `simplify-code` skill. Both simplify code; they
occupy different jobs:

| | simplify-code (built-in) | Simplify Swarm |
|---|---|---|
| Size | ~175 lines, general-purpose, fast | ~21k chars + references, deep clean |
| Agents | Single-pass reviewer | Three parallel specialist agents |
| Risk model | Flag findings | SAFE / CAREFUL / RISKY tiers + approval gate |
| Detection depth | General | Language-specific signatures (TS/JS, Python, Go, Rust) |
| Structured output | Freeform | Typed JSON per agent, confidence + risk override |
| Best for | Quick passes | Pre-PR, pre-deploy, inherited code |

Use `simplify-code` for a quick once-over; use Simplify Swarm before PRs, before
deploys, and when you inherit code you don't trust.

## Security

This is an installable skill, so its own content and the channel that changes it
are the attack surface. The threat model, enforced boundaries (read-only
analysis, human-in-the-loop application), and contribution-review rules are in
[`SECURITY.md`](SECURITY.md). Report vulnerabilities privately, not in a public
issue.

## Contributing

Language packs, detection patterns, platform adapters, and bug reports are
welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md). MIT-licensed; see
[`LICENSE`](LICENSE).

## Credits

Built by [Sahil Saghir](https://github.com/Sahil-SS9) (KENSEI). Inspired by Claude
Code's `/simplify`, the Agent Skills standard, and the upstream Hermes Agent
`simplify-code` skill. Research basis documented in
[`references/upstream-comparison.md`](references/upstream-comparison.md).

## License

MIT — use it, fork it, ship it.
