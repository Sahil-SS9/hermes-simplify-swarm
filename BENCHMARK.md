# Benchmark

How we measure whether Simplify Swarm actually catches problems — and what it
catches today.

## Methodology

The skill is a *detector*, not a formatter, so it is evaluated on **detection
recall and precision** against a labelled corpus, not on code aesthetics.

Two complementary signals:

1. **Deterministic scoring** — `scripts/score.py` compares a consolidated findings
   report against a manifest of seeded issues and reports precision, recall, and
   F1 per agent. This is the repeatable, CI-enforced number.
2. **Trajectory review** — because the swarm is a multi-agent process, the *way*
   it runs matters as much as the final list: did it dispatch all three agents in
   parallel, did it consolidate rather than double-apply, did it honour the
   approval gate? This is reviewed against the `SKILL.md` Verification Checklist.

This follows the paired-trajectory and formal-verification-plus-trajectory-review
patterns (SkillAudit, AgentLens): a patch to the skill is accepted only if it
improves or preserves the deterministic score.

## Running the eval

```bash
# Structural validation (frontmatter, links, one-level-deep references, pack registration)
python3 scripts/validate.py

# Score a findings report against the seeded-issue manifest
python3 scripts/score.py evals/findings.sample.json   # or your own consolidated report
```

`evals/fixtures/<lang>/manifest.json` lists the seeded issues per fixture;
`evals/README.md` documents the fixture format and the expected swarm flow.

## Known-detection coverage

Coverage is the set of seeded issue categories the swarm is designed to flag.
An "×" means the category has a detection signature AND a seeded fixture.

| Category | TS/JS | Python | Go | Rust |
|----------|:-----:|:------:|:--:|:----:|
| Unused imports / dead code | × | × | × | × |
| AI slop (casts, redundant guards, restating comments) | × | × | × | × |
| Pass-through / redundant abstraction | × | × | × | × |
| N+1 queries | × | × | × | × |
| Memory / resource leaks | × | × | × | × |
| Concurrency issues | × | × | × | × |
| Silent failures (swallowed errors) | × | × | × | × |
| Naming / structure / consistency | × | × | × | × |
| Performance (non-N+1) — redundant computation, measurable-basis rule | × | — | — | — |
| `unsafe` / needless clone / ignored `Result` (Rust-specific) | — | — | — | × |

## Current limitations (honest)

- **No live-API detectors.** The Correctness agent flags patterns it can see in
  the diff. It does not execute queries or measure memory.
- **Concurrency is the weakest signal.** Static analysis of race conditions is
  unreliable; Correctness sets `confidence: low` unless the pattern is
  unambiguous. Expected recall on concurrency findings is lower than on dead
  code.
- **False positives happen** on guards that look redundant but protect against a
  real threat. See `references/swarm-triage-pitfalls.md` — always verify HIGH+
  findings against the call chain before applying.
- **Precision beats recall by design.** The agents prefer 3 high-confidence
  findings over 12 speculative ones. Recall numbers understate what a careful
  human review would find, but precision protects against bad edits. Precision is
  now measured directly: `scripts/score.py` flags any finding on a negative
  fixture (clean code / red-herring guards) as a false positive.

## Baseline

The current committed fixtures and manifest define the v2.0.0 baseline. A change
that reduces F1 below the baseline without a documented reason should not merge.

## Skill-Use facets (trigger / compliance / boundary)

Beyond detection precision/recall, the skill is evaluated on whether an agent,
seeing only the name + description under progressive disclosure, uses it
correctly — the three facets of
[Skill-Use](https://arxiv.org/abs/2608.04828):

- **Trigger** — does the agent invoke the skill for "simplify / clean up /
  deslop" prompts, and *not* for config-only or docs-only changes?
- **Compliance** — does it dispatch all three agents in parallel, consolidate,
  and honour the approval gate (the `SKILL.md` Verification Checklist)?
- **Boundary** — does it stay read-only during analysis and never auto-apply
  RISKY findings?

These are assessed by review against the Verification Checklist, not scored
deterministically — the deterministic score covers detection quality only.

## Failure modes we guard against

[ContinualSkillBench](https://arxiv.org/abs/2608.03874) identifies three ways
skill evolution fails; this repo is structured against each:

1. **Overfitting to task instances** — the eval fixtures are a fixed corpus, so a
   pattern tuned to them can regress on real code. The score is a floor, not a
   proof; keep the fixtures small and diverse.
2. **Unbounded library growth** — detection patterns and language packs are
   additive. A pack must earn its place (see `CONTRIBUTING.md`), and
   `scripts/validate.py` enforces that every pack is registered and every
   reference is one level deep.
3. **Trigger blindness** — an agent not recognizing when the skill applies. The
   description carries the trigger in its first line, and the `When to Use`
   section lists concrete trigger phrases and skip conditions.
