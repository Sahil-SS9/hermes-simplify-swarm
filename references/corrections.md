# Correction Feedback Loop

How Simplify Swarm gets better from its mistakes. The swarm is a detector, and a
detector that never learns from false positives and false negatives rots. This is
the discipline for turning a real-world correction into an improvement.

## Why corrections matter

A correction is the highest-value signal the skill can receive: a real user
telling us where the detector was wrong.

- [SkillCAT](https://arxiv.org/abs/2606.13317) — skills self-improve training-free
  by replaying success/failure pairs and keeping only the patches that improve or
  preserve outcomes. The improvement comes from the correction, not from
  retraining.
- [FRAMES](https://arxiv.org/abs/2608.01772) — skills evolve safely only under a
  dual objective: fix the reported case AND don't regress unrelated cases or
  inflate cost.

A correction logged with its reasoning is a detection-pattern change waiting to
happen. A correction logged without reasoning is a rumour.

## The four correction classes

Classify every correction before acting on it:

1. **False positive** — the swarm flagged code that was actually fine (e.g. a
   "redundant guard" that protects untrusted input — see the threat-model
   inversion case in `swarm-triage-pitfalls.md`).
2. **False negative** — the swarm missed a real issue (e.g. an N+1 query hidden
   behind a helper that masked the loop).
3. **Wrong tier** — the swarm found a real issue but assigned the wrong risk
   (e.g. an error-handling change on an untested path marked CAREFUL instead of
   RISKY).
4. **Failed fix** — a finding was applied and the fix broke a test or changed
   behaviour and had to be reverted.

## The loop

For every correction:

1. **Capture** — record the finding ID, file:line, what the swarm said, what was
   actually correct, and WHY the swarm was wrong. File it as a GitHub issue or
   PR. Do not accumulate corrections inside this file — unbounded growth is a
   failure mode (see `BENCHMARK.md`).
2. **Locate the detector** — which agent and which language pack carried the
   wrong signature, or which rule in the agent prompt drove the wrong call.
3. **Generalise** — write the correction as a rule, not a one-off. "Don't flag
   `typeof x !== 'string'` as slop when `x` is `unknown`" generalises; "don't
   flag line 42 of `parseUserId`" does not.
4. **Reproduce** — add or update an eval fixture that reproduces the correction:
   a clean/red-herring fixture for a false positive, a seeded issue for a false
   negative.
5. **Gate on the score** — run `scripts/score.py`. The patch merges only if it
   preserves or improves F1 AND adds no new false positives on the negative
   fixtures. This is the FRAMES dual objective: fix the reported error without
   regressing anything else.
6. **Record the rationale** — a one-line changelog note or ADR, so the next
   maintainer doesn't reverse it.

## Non-negotiable

- **No correction without a reproduction.** A fixture must exist before a
  detection-pattern change merges.
- **No pattern change that regresses F1.** The deterministic score is the gate.
- **No unbounded growth.** Corrections are filed as issues/PRs; this file stays a
  process description, not a log.
