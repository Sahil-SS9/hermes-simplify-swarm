# Simplify Swarm — Multi-Agent Code Simplification for Hermes Agent

> *"Three narrow reviewers beat one broad reviewer."*

A community skill that runs **three specialist sub-agents in parallel** over your recent code changes, each hunting a different class of problem. Inspired by Claude Code's `/simplify` and built with the upstream Hermes Agent `simplify-code` skill as foundation.

## What It Does

```
Your recent code diff
         │
    ┌────┴────┬────────────┐
    ▼         ▼            ▼
┌───────┐ ┌───────┐ ┌──────────────┐
│Hygiene│ │Clarity│ │ Correctness  │
│(SAFE) │ │(CAREF)│ │  (RISKY)     │
└───┬───┘ └───┬───┘ └──────┬───────┘
    │         │            │
    └────┬────┴────────────┘
         ▼
   Consolidator
   (merge + dedupe)
         │
         ▼
Apply: SAFE → CAREFUL → RISKY
```

### Three Agents, One Pass

| Agent | What It Finds | Risk Tier | Auto-Apply? |
|-------|--------------|-----------|-------------|
| **Hygiene** | Dead code, unused imports, AI slop, redundant abstractions, stale state, utility discovery | SAFE | ✓ |
| **Clarity** | Duplication, naming issues, nested ternaries, deep nesting, long functions, consistency | CAREFUL | ✓ (with tests) |
| **Correctness** | N+1 queries, memory leaks, concurrency bugs, leaky abstractions, silent failures | RISKY | ✗ (flagged for review) |

### Why Three Agents?

No single agent can reliably spot dead code, naming issues, AND N+1 queries in one pass. Specialization + parallelization catches more with less context-burn per agent. Three agents run concurrently — you pay the latency of one review, not three.

## Installation

```bash
# Clone into your Hermes skills directory
mkdir -p ~/.hermes/skills/software-development
cd ~/.hermes/skills/software-development
git clone https://github.com/Sahil-SS9/hermes-simplify-swarm.git simplify-swarm

# Or use the built-in Hermes skill installer (if available)
hermes skills install Sahil-SS9/hermes-simplify-swarm
```

No dependencies. No config required. Works on any Hermes Agent install.

## Usage

```
"simplify my changes"
"clean up this code"
"/simplify" 
"run a simplify pass on src/auth/"
```

The skill auto-detects scope via `git diff`. Applies SAFE changes automatically, CAREFUL changes with test verification, and flags RISKY findings for your review.

### Optional Config

Add `.kensei/simplify.yaml` to your project root for fine-grained control:

```yaml
simplify:
  auto_apply: true          # Skip approval for SAFE+CAREFUL
  skip_patterns:
    - "*.test.*"
    - "*.generated.*"
  max_file_lines: 800
```

## Language Support

Specialized detectors for:

| Language | N+1 Detection | Memory Leaks | Concurrency |
|----------|--------------|-------------|-------------|
| TypeScript/JS | Prisma, Sequelize, TypeORM, Mongoose patterns | Event listeners, intervals, closures | Promise.all misuse, race conditions |
| Python | Django ORM, SQLAlchemy, Peewee patterns | Unclosed files, circular refs, signal handlers | asyncio.gather, threading.Lock |
| Go | database/sql, GORM, sqlx patterns | Goroutine leaks, unclosed bodies, channel leaks | Mutex, WaitGroup, data races |

## vs. Built-in `simplify-code`

Hermes Agent ships with a built-in `simplify-code` skill (v1.0.0) that runs three lightweight reviewers (Reuse, Quality, Efficiency) in ~175 lines. It's fast and general-purpose.

`simplify-swarm` is the **advanced companion** — add it when you need:
- Risk-tiered application (safe changes auto-applied, risky ones flagged)
- Language-specific N+1, memory leak, and concurrency detection
- AI slop removal (AI-generated code patterns)
- Stale state and utility discovery
- Structured JSON output for CI/automation

The two skills are complementary. Use `simplify-code` for quick passes. Use `simplify-swarm` for deep cleanup before PRs.

## Contributing

This is a community skill. Found a bug? Want better Python detectors? PRs welcome.

```bash
git clone https://github.com/Sahil-SS9/hermes-simplify-swarm.git
cd hermes-simplify-swarm
# Edit SKILL.md or references/*.md
# Submit a PR
```

## Credits

- Built by [Sahil Saghir](https://github.com/Sahil-SS9) (KENSEI)
- Inspired by [Claude Code's `/simplify`](https://github.com/anthropics/claude-plugins-official)
- Agent architecture from [Hermes Agent upstream `simplify-code`](https://github.com/NousResearch/hermes-agent)
- Research across 11 implementations (Addy Osmani, nicknisi, Navigator, OMC, ECC, WalletConnect, Meta OpenEnv, GitHub Copilot)

## License

MIT — use it, fork it, ship it.
