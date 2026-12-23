---
name: simplify-swarm
description: Use after writing or modifying code to simplify it with three parallel read-only agents (Hygiene, Clarity, Correctness) applied in SAFE→CAREFUL→RISKY order.
version: 2.1.0
author: Sahil Saghir (Sahil-SS9)
license: MIT
---

# Simplify Swarm

## Overview

Multi-agent code simplification. Three specialist agents run in parallel over
the same diff, each focused on a distinct concern. A consolidator merges their
findings, de-duplicates, and applies changes in risk-tier order: SAFE → CAREFUL
→ RISKY.

**Why three agents:** each has one responsibility and a fresh context, so it is not
anchored on the code's author or on the other concerns. We have not measured that three
find more than one strong agent would.

**Core principle:** fresh eyes per concern. Analyze first (read-only), consolidate,
then apply. Never edit during the analysis phase.

**Harness-agnostic.** The swarm pattern, the three agent definitions, and the
language packs are independent of any specific agent harness or model. They run
anywhere that can spawn parallel read-only workers and collect structured JSON;
the dispatch step simply maps to your harness's own parallel-worker mechanism.
Design rationale is recorded in [`references/decisions.md`](references/decisions.md).

## When to Use

- After implementing a feature or bug fix ("simplify this", "clean up this code")
- Pre-commit hygiene pass before `git commit`
- When code works but feels heavy, repetitive, or fragile
- Post-AI-generation cleanup (removes slop patterns)
- User says "simplify", "clean up", "deslop", "tighten up", or "/simplify"
- **After an automated fix pass** — run simplify on the combined diff (original +
  the tool's fixes) to clean up slop the fixer introduced (e.g. a security
  scanner's autofix, an AI pair-programmer's edits)

**Focus modifiers** — narrow the swarm to one or two agents:
- "simplify focus on safety" → Hygiene only
- "simplify focus on readability" → Clarity only
- "simplify focus on performance" → Correctness only
- "simplify focus on hygiene,clarity" → Hygiene + Clarity (skip Correctness)

**Test bloat** is a separate, opt-in report: [`references/test-bloat.md`](references/test-bloat.md).

**Modes.** Standard mode is the default: the three agents. Deep mode ("simplify deep", or
`mode: deep` in the config) uses the six narrower finders in
[`references/deep-mode.md`](references/deep-mode.md): more model calls; it found more in one
small test (see BENCHMARK.md). With a focus or in deep mode, pass `--expect` the names you dispatched to the
merge step.

**Dry run:** "simplify but don't change anything" / "just report" → run all three,
present findings, apply nothing.

**Skip for:** config-only changes, docs-only changes, code already processed by the
swarm in the current session, code with no git history (can't verify what's
modified). **Exception:** when the user explicitly invokes simplify-swarm on
untracked new files, use the full file contents as the diff scope instead of
skipping. Adapt the agent prompts to state "these are new files — analyze the full
content."

## How It Works

```
┌──────────────────────────────────────────┐
│         Simplify Swarm Orchestrator       │
│         (the agent running this skill)    │
│                                            │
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
         │            │              │
         └────────────┴──────────────┘
                      │
                      ▼
              ┌─────────────┐
              │ Consolidator│
              │ (merge +    │
              │  apply in   │
              │  tier order)│
              └─────────────┘
```

## The Three Agents

| Agent | Concern | Risk tier | Definition |
|-------|---------|-----------|------------|
| **Hygiene** | Dead code, AI slop, redundant abstractions, stale state, utility discovery | SAFE | [`references/hygiene-agent.md`](references/hygiene-agent.md) |
| **Clarity** | Duplication, naming, structure, consistency, comments | CAREFUL | [`references/clarity-agent.md`](references/clarity-agent.md) |
| **Correctness** | N+1, memory leaks, concurrency, leaky abstractions, silent failures, performance | RISKY | [`references/correctness-agent.md`](references/correctness-agent.md) |

Each agent is read-only and returns JSON in the [shared format](references/finding-format.md).

## Supported Languages

Per-language detector catalogues live in `references/language-packs/`. Load the
pack for the language(s) in the diff alongside the agent prompts at dispatch time.

| Language | Pack | Coverage |
|----------|------|----------|
| TypeScript / JavaScript | [`references/language-packs/typescript.md`](references/language-packs/typescript.md) | N+1, leaks, concurrency, silent failures, slop, naming |
| Python | [`references/language-packs/python.md`](references/language-packs/python.md) | N+1, leaks, concurrency, silent failures, slop, naming |
| Go | [`references/language-packs/go.md`](references/language-packs/go.md) | N+1, leaks, concurrency, silent failures, slop, naming |
| Rust | [`references/language-packs/rust.md`](references/language-packs/rust.md) | Ownership-aware: `unsafe`, ignored `Result`, needless clones, lock-across-await |

To add a language (Zig, Kotlin, Java, C#): copy the Rust pack's structure, fill in
the three tables, and register it above. See [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Procedure

### Step 1 — Scope Detection

Identify what code to analyze. Default: recently modified code in the current session.

```bash
# Paths below start at the top of the repository
cd "$(git rev-parse --show-toplevel)"

# Primary: staged changes
git diff --cached --name-only 2>/dev/null

# Fallback: unstaged changes
git diff --name-only 2>/dev/null

# Fallback: recently committed (last 3 commits)
git diff --name-only HEAD~3 HEAD 2>/dev/null
```

Filter to source files only. Exclude:
- `*.json`, `*.yaml`, `*.yml`, `*.toml` (config)
- `*.md`, `*.txt` (docs)
- `*.lock`, `package-lock.json` (lockfiles)
- `*.test.*`, `*.spec.*` (tests — simplify separately if requested)
- `*.min.*`, `*.generated.*` (generated)

If the filtered list is empty: report "No source files to simplify" and exit.

If the user specified explicit files or directories, use those instead.

### Step 2 — Parallel Dispatch

Dispatch all three agents **simultaneously** — one worker per agent definition.
Each worker receives the file list, the git diff, and its prompt. Agents are
READ-ONLY — they analyze and report, they do NOT edit.

Use whatever parallel-worker mechanism your harness provides. For each of the
three agents:

1. Inject `references/<x>-agent.md` (the prompt) plus the relevant
   `references/language-packs/<lang>.md` into that worker's context.
2. Restrict the worker to read-only tools where your harness allows tool
   restriction.
3. Collect the worker's structured JSON report.

The three workers run in parallel over the same diff and do not communicate with
each other.

**Check that the workers wrote nothing:** before and after dispatch, compare `git status
--porcelain --untracked-files=all` and `git diff HEAD | git hash-object --stdin` (which
catches edits to files already changed). Report any difference; do not delete it.

**Before dispatching:** read the three agent definitions (and the relevant
language packs) so their content can be injected into each worker's context.

**Progress visibility (required):** the dispatch blocks until all agents return —
typically 2–5 minutes with no intermediate output. Never leave the user staring
at silence. Immediately before dispatch, print a status block:

```
Dispatching 3 agents in parallel over {N} files ({diff size} diff):
  1. Hygiene     — dead code, slop, redundant abstractions
  2. Clarity     — duplication, naming, structure
  3. Correctness — N+1, leaks, concurrency, silent failures

Analysis-only phase: nothing is modified. Expect ~2–5 min of background work;
a completion tick appears as each agent returns.
```

**Large diffs:** if the git diff exceeds 12,000 characters, split by file and
dispatch per-file agent batches. Each agent still analyzes all files, but the diff
in context is scoped to one file at a time to avoid context overflow.

### Step 3 — Consolidation

When all three agents return, merge their findings into a single change plan. Each
agent returns structured JSON (see the agent definitions for the output schema).

Save each agent's JSON to a file outside the project, then merge them:
`python3 <skill-dir>/scripts/findings.py merge hygiene.json clarity.json correctness.json --out merged.json --scope FILES`
It lists what was not checked, de-duplicates, rejects findings without evidence and sets the lowest tier each type of
change allows. Without Python, apply the same rules by hand.

**Merge rules** (the script does the first three):

1. **De-duplicate** the same problem at the same place.
2. **Set the tier** to at least what the type of change needs; never lower an agent's.
3. **Agreement raises priority, never safety.** Agents can share the same wrong reading.
4. **Resolve conflicts** by taking the more careful view. Public contracts are never renamed.
5. **Drop no-ops:** a change that improves nothing concrete.

### Verification Pass (verify-before-apply)

Before presenting, re-read every finding with `confidence: "high"` or `override_risk:
"RISKY"` against the tree (grep the cited `file:line`, read both the throw site and the
catch site). Drop or downgrade what does not survive, and report the correction rate
(corrected plus dropped, over all findings).

### Step 3b — Check Every Finding (optional)

Checking is off by default. Do it when the user asks ("simplify and check") or the config
has `check: true`; it then replaces the verification pass. It costs more model calls and
has not been shown to improve accuracy.

A second set of agents tries to disprove the findings. Write the claims, without the
finders' confidence, reasoning or agreement:
`python3 <skill-dir>/scripts/findings.py claims merged.json --out <outside>/claims`
Give each batch to one fresh worker per batch, with [`references/checker.md`](references/checker.md)
as its prompt, all in parallel. Save each answer, then record them:
`python3 <skill-dir>/scripts/findings.py verdicts merged.json verdict-*.json`
Refuted findings are listed separately, not applied and not hidden. A missing or unclear
answer is `not_checked`, never confirmed. If your harness cannot run more workers,
re-read every finding yourself and record your verdicts the same way.

Present the result in the layout in [`references/report.md`](references/report.md).

### Approval Gate — HARD STOP

Present the consolidation report, then **STOP and wait for the user's reply**. Do
not apply ANY change — including SAFE tier — until the user explicitly approves.
End the turn with:

```
Please don't save these files while I edit or undo: an edit saved then can be lost.
Apply which tiers? [SAFE / SAFE+CAREFUL / all / none / pick items]
```

The ONLY exception is autonomous mode (`auto_apply: true` in `.simplify-swarm.yaml`) or
pre-authorisation in the request (e.g. "simplify and apply everything safe"); then still
print the "don't save" line first. Otherwise, editing in the same turn as the report is a
skill violation: the report exists so the user can veto before files change.

### Step 4 — Tiered Application

Runs only after the approval gate clears. Apply changes in risk-tier order,
narrating per tier. After each tier: run tests. If tests fail, undo that tier's
changes and escalate.

**With checking on, apply confirmed findings.** A `not_checked` finding is applied only if the user picks
it by name. Refuted findings are never applied.

**Keep it small.** Make the smallest change that fixes each finding. Do not rewrite or
reformat the code around it.

**Save before you edit.** The files usually hold the user's uncommitted work.
Before each batch of edits, snapshot every file it will touch, and undo only from
that snapshot. Never reset files with git. Use `scripts/snapshot.py`; the steps, and a
way without Python, are in [`references/undo.md`](references/undo.md).

The tiers track reversibility: SAFE changes are trivially reversible (pure
deletions), CAREFUL changes are reversible with test coverage (renames,
extractions), RISKY changes are behaviour-changing or hard to reverse
(concurrency, API changes).

**Tier 1 — SAFE (apply first once approved):**
- Remove unused imports, variables, exports (verified by grep)
- Delete unreachable branches (verified by control-flow analysis)
- Remove commented-out code blocks
- Inline pass-through wrappers
- Remove redundant type assertions
- Delete stale feature flags (if always false, flag the UNREACHABLE BRANCHES, not
  the import itself — the import IS used in the dead branches)
- Remove AI slop comments (remove comments that restate WHAT the code does; KEEP
  comments that explain WHY — intent, workaround rationale, domain context)

```bash
# {project_test_folder} is where the tests are normally run from (repository root or
# package), not where the test files are. Run every later check the same way.
# Before any edit, then again after all SAFE changes:
(cd {project_test_folder} && python3 <skill-dir>/scripts/testgate.py before --state <outside>/tests.json -- "{project_test_command}")
(cd {project_test_folder} && python3 <skill-dir>/scripts/testgate.py after --state <outside>/tests.json -- "{project_test_command}")
```

Never pipe or chain the test command (`| tail`, `; echo`): the result you get is the
last command's, so a failing suite looks green.

If `before` fails, apply nothing and say the tests already fail. If `after` fails:
restore the SAFE snapshot, report which change caused it, and ask the user before going
on to CAREFUL. With no tests, or exit 3, apply only edits the user picks by name and
label them unproven. Details: [`references/verification.md`](references/verification.md).

**Tier 2 — CAREFUL (apply with verification), one file at a time:**
- Rename variables (confirm not an exported/public symbol first)
- Flatten nested ternaries to if/else
- Extract repeated logic to a helper
- Improve function decomposition
- Consolidate duplicate blocks
- Replace magic numbers with named constants

```
for each file with CAREFUL findings:
    1. Snapshot the file, plus every other file the changes touch (e.g. call sites)
    2. Apply all CAREFUL changes for that file, then seal the snapshot
    3. Run the test check with `after`, as above
    4. If pass → keep the change (commit it only under the rule below)
    5. If fail → restore the snapshot, skip, continue
```

**Commits:** leave the edits uncommitted by default. Commit only if the user asked for
commits AND `git status --porcelain --untracked-files=all` was empty before the first
edit. Just before each commit, check that the changed files and the index hold only
your edits; the user may have kept working. If either check fails, leave everything
uncommitted and say so. Stage by file name; use "simplify(clarity): {description}".

**Critical:** before renaming anything, grep the full codebase to confirm it's not
an export or public API. If it is, escalate to RISKY tier.

**Concurrency fixes** (RISKY; a race on shared state, lock scope): use
[`references/concurrency-fix-patterns.md`](references/concurrency-fix-patterns.md).
Do not hold a lock during CPU-bound or I/O-bound work.

**Tier 3 — RISKY (flag for review, do NOT auto-apply):**
- N+1 query restructuring
- Memory leak fixes (changing resource lifecycle)
- Concurrency fixes (changing execution order)
- Public API renames
- Error handling changes (adding/removing try-catch)
- Leaky abstraction repairs

Present each RISKY finding with: the finding + file location, the risk (what could
break), a recommended fix, and whether tests cover the code path. The user decides:
apply, modify, or ignore.

### Step 5 — Final Verification (verification ladder)

Climb the verification ladder in [`references/verification.md`](references/verification.md):
syntax, smoke, unit, integration, then build. All that apply must pass. If any fails,
restore the last tier's snapshots, newest first, and report.

Then measure: `python3 <skill-dir>/scripts/measure.py ID...` (every snapshot ID, oldest
first) and put its lines in the final report. If it says GREW, give the reason or undo.

Close each finding: `python3 <skill-dir>/scripts/findings.py set merged.json ID STATUS`.
`fixed` needs `--snapshot ID --tests <outside>/tests.json`; `rejected` and `deferred` need
`--reason`. Report what is still open.

### Terminal states

The swarm ends in exactly one of three named states — report which:

- **done** — all approved tiers applied and verified.
- **escalated** — RISKY findings remain for the user to decide (a normal exit;
  the user's decision determines whether the work is done).
- **blocked** — a tier's tests failed and were reverted. Surface the failing
  change and the test output; do not retry blindly.

The consolidation report is the durable memory of the run: keep it as the record
of what was found, applied, and left for the user.

When a finding is corrected by the user, or a fix is applied and then reverted,
log it as a correction rather than discarding it — the correction loop in
[`references/corrections.md`](references/corrections.md) turns each correction
into a better detection pattern next run.

## Configuration

Optional `.simplify-swarm.yaml` in project root:

```yaml
simplify:
  enabled: true
  mode: standard             # standard | deep
  check: false               # true: a second agent tries to disprove each finding
  auto_apply: false          # Skip approval for SAFE+CAREFUL tiers
  scope: modified            # modified | staged | all | <glob>
  skip_patterns:
    - "*.test.*"
    - "*.spec.*"
    - "*.generated.*"
  max_file_lines: 800        # Skip files larger than this
  languages:                 # Language-specific tooling
    typescript:
      dead_code_tools: [knip, depcheck, ts-prune]
      lint: "npx eslint"
      typecheck: "npx tsc --noEmit"
    python:
      dead_code_tools: [vulture, autoflake]
      lint: "ruff check"
      typecheck: "mypy"
  correctness:               # Correctness agent sensitivity
    n_plus_one: true
    memory_leaks: true
    concurrency: true
    leaky_abstractions: true
    silent_failures: true
```

## Integration with Other Workflows

- **Before a code review** — run simplify-swarm first. Simplification reduces the
  diff surface the reviewer must analyze, so the reviewer sees cleaner code.
- **As a post-task step** in a multi-step workflow — add simplify-swarm before
  marking work complete (implement → review → simplify → done).
- **After a plan challenge** — when a coding plan is challenged before
  implementation, run simplify-swarm on the resulting code to validate the plan
  didn't produce unnecessarily complex output.
- **Before an architecture review** — Correctness's leaky-abstraction findings
  feed into it. If Correctness flags 3+ leaky-abstraction issues, trigger one.

## Common Pitfalls

1. **Editing during analysis phase.** Agents must be read-only: they return JSON and
   the orchestrator applies changes. An agent that edits files can conflict with others.

2. **Over-trusting dead code tools.** `knip` and `ts-prune` flag exports that ARE
   used dynamically (string-based imports, reflection). Always grep for the symbol
   name before removing.

3. **Renaming without checking public contracts.** Export names, API route paths,
   DB column names, and config keys are contracts. Even if the name is bad, renaming
   breaks consumers. Flag as RISKY, don't auto-rename.

4. **Simplifying code you don't understand.** Chesterton's Fence: if you don't know
   why code exists, don't touch it. Run `git blame` on suspicious patterns before
   flagging them for removal.

5. **Batching too many changes.** Apply one file's worth of changes, then test. If
   you batch 10 files and something breaks, you don't know which change caused it.

6. **Removing "unnecessary" error handling.** That empty catch block might be
   intentional — the error is expected and benign. Flag it, don't remove it. Let the
   user decide.

7. **Context overflow on large diffs.** If the git diff is >12k chars, don't stuff
   it all into agent context. Split by file.

8. **Skipping the consolidation step.** Applying Hygiene, Clarity, and Correctness
   findings directly risks contradictory changes. Always consolidate first.

9. **Removing the wrong copy of a duplicate.** When multiple agents flag a duplicate
   method/function/block, always verify WHICH copy to keep before cutting. The first
   definition may be correctly placed (in the right section, near related code) while
   the second is a stray copy-paste. Before applying the patch: read both copies, note
   their positions in the file, confirm which one belongs, then explicitly target the
   stray. Cutting the well-placed copy and leaving the stray creates a worse outcome
   than the original duplication.

10. **Replacing `find -path` with `Path.glob` — depth mismatch.** When modernising a
    shell `find -path "*/name/SKILL.md"` to Python `Path.glob("*/name/SKILL.md")`:
    `find -path` uses fnmatch where `*` matches across slashes (any directory depth).
    `Path.glob`'s `*` matches exactly ONE directory component. They are NOT
    equivalent. The correct Python equivalent is `glob("**/name/SKILL.md")` — `**`
    matches any number of directory components including zero.

11. **Approval gate violation — RISKY tier applied without explicit go-ahead.** The
    approval gate says: present the consolidation report, then STOP. Apply nothing
    until the user replies. When findings from different review tools overlap (e.g.
    a security scanner's CRITICAL is the same code change as a simplify-swarm RISKY
    item), surface the overlap explicitly: "The scanner's CRITICALs are the same
    code changes as simplify-swarm RISKY R1/R2/R5. Apply these together?" Don't
    assume the user sees the connection.

12. **Severity inflation from pattern matching.** Swarms inflate severity on narrow
    `except` clauses, missing guards in callee internals. Before accepting any
    high-confidence / RISKY finding, read both sides of the call chain — the swarm
    saw the throw site, not the catch site. Full pattern catalogue and user triage
    workflow in
    [`references/swarm-triage-pitfalls.md`](references/swarm-triage-pitfalls.md).

## Verification Checklist

- [ ] Scope correctly identified (git diff, not full repo)
- [ ] Status block printed, then all three agents dispatched in parallel
- [ ] Relevant language packs loaded alongside the agent prompts
- [ ] Approval gate honoured — no edits before the user replied (unless auto_apply/pre-authorised)
- [ ] Each agent returned structured JSON (not free text)
- [ ] Consolidation merged + de-duplicated correctly
- [ ] Findings several agents raised listed first in their tier, never moved to a safer one
- [ ] Changes applied in SAFE → CAREFUL → RISKY order
- [ ] Tests pass after each tier
- [ ] No public API contracts broken
- [ ] RISKY findings presented to user, not auto-applied
- [ ] Final lint, typecheck and build pass; the diff is reviewable
