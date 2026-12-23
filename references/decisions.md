# Decisions (Architecture Decision Records)

Why Simplify Swarm is shaped the way it is — the alternatives considered and
rejected. This is the persistent decision history behind the skill (the pattern
described in [SkillHone](https://arxiv.org/abs/2606.08671): skills improve faster
when the "why" travels with the "what"). Read this before proposing a change that
reverses a decision below.

## ADR-001 — Three specialist agents, not one

**Decision:** three parallel read-only agents (Hygiene, Clarity, Correctness),
one per concern, consolidated by the orchestrator.

**Rejected:**
- *One multi-concern agent*: one long prompt mixes responsibilities. We have not
  measured whether it finds less (see ADR-010).
- *Five-plus agents* — diminishing returns; consolidation cost grows and
  conflict resolution gets harder.

**Basis:** one responsibility and a fresh context per agent. ADR-010 replaces the
earlier claim that this catches more.

## ADR-002 — Risk-tiered application (SAFE/CAREFUL/RISKY)

**Decision:** classify findings by risk tier and apply in SAFE → CAREFUL → RISKY
order, with RISKY never auto-applied.

**Rejected:**
- *Apply everything automatically* — unsafe; a N+1 restructure or a public-API
  rename applied blind breaks consumers.
- *Report-only* — delivers no value beyond a linter.

**Basis:** speed where it's provably safe (dead code), verification where it's
mildly risky (renames), human judgement where it's genuinely risky (concurrency,
API changes).

## ADR-003 — Hard approval gate

**Decision:** the consolidator presents the report and STOPS; nothing — including
SAFE — is applied until the user answers.

**Rejected:** auto-applying SAFE after showing the report (the pre-v1.3.0
behaviour). A report presented and immediately acted on in the same turn gives
the user no real veto window — work can land without being seen or tracked.

**Basis:** the report exists so the user can veto before files change. Explicit
pre-authorisation ("apply everything safe") and `auto_apply: true` remain the
escape hatches.

## ADR-004 — Read-only analysis phase

**Decision:** agents analyze and return JSON; the orchestrator is the only writer.

**Rejected:** agents that edit directly — they conflict with each other and with
the consolidation step.

**Basis:** fresh eyes per concern; apply-once after merge. Read-only is enforced
by instruction (JSON-only output contract) and, where the harness allows it, tool
restriction.

## ADR-005 — Fully harness-agnostic

**Decision:** the swarm pattern, agent definitions, and language packs are
independent of any specific harness. Dispatch is described generically ("spawn
three parallel read-only workers") and maps to whatever parallel-worker mechanism
the user's harness provides.

**Rejected:**
- *Coupling to one harness's dispatch primitive* — limits reach and bakes
  harness-specific tooling into what should be a portable pattern.
- *Shipping per-harness adaptor files* — adds maintenance surface and ties the
  repo to specific harnesses' schemas.

**Basis:** the Agent Skills standard makes the skill portable; the three agent
definitions are self-contained prompts with a JSON contract, so any harness that
can spawn parallel workers and collect JSON can run the swarm.

## ADR-006 — Language packs, one level deep

**Decision:** per-language detector catalogues in
`references/language-packs/<lang>.md`, referenced directly from `SKILL.md`.

**Rejected:**
- *Inline everything* — bloats SKILL.md past the progressive-disclosure ceiling.
- *Nested references* (pack → pack) — a second routing level does not help and
  can hurt accuracy ([progressive-disclosure study](https://arxiv.org/abs/2607.17598)).

**Basis:** one level of progressive disclosure from SKILL.md to the pack is the
empirically optimal depth; adding a language is a single-file contribution.

## ADR-007 — Deterministic eval harness, not prose-only

**Decision:** `scripts/validate.py` (structural gate) + `evals/` fixtures with a
manifest + `scripts/score.py` (precision/recall/F1).

**Rejected:** measuring the skill by prose quality or LLM-judge opinion alone.

**Basis:** deterministic outcome checks are the trustworthy signal (the
formal-verification-plus-trajectory-review pattern in
[AgentLens](https://arxiv.org/abs/2607.06624); a patch is accepted only if it
preserves or improves the score — [SkillAudit](https://arxiv.org/abs/2606.14239)).

## ADR-008 — Correction feedback loop

**Decision:** corrections (false positives, false negatives, wrong-tier calls,
failed fixes) are the primary signal for improving detection. Each correction is
classified, generalised into a detection rule, reproduced as an eval fixture, and
gated on `scripts/score.py` (must preserve or improve F1 and add no false
positives on the negative fixtures) before it merges. The process is documented
in `corrections.md`.

**Rejected:** applying one-off fixes to agent prompts without a reproduction or a
score check (the "patch and hope" loop).

**Basis:** skills self-improve training-free by replaying and generalising from
mistakes ([SkillCAT](https://arxiv.org/abs/2606.13317)) and evolve safely only
under a dual objective — fix the reported case AND don't regress anything else
([FRAMES](https://arxiv.org/abs/2608.01772)). The deterministic score is the
"don't regress" gate.

## ADR-009 — Verify-before-apply and correction-rate

**Decision:** the consolidator re-reads every finding with `confidence: "high"`
or `override_risk: "RISKY"` against the tree (cited `file:line` plus both sides
of the call chain) before accepting it, and reports a correction rate — how many
agent findings were accepted vs corrected vs dropped. A high correction rate
means the agents over-flagged.

**Rejected:** trusting agent findings verbatim. Agents pattern-match throw sites
and miss catch sites inside callees, so an unverified high-confidence / RISKY
finding is a false positive waiting to be applied (see
`swarm-triage-pitfalls.md`).

**Basis:** the consolidator is the "user" steering the review, so the number of
corrective interventions is a quality signal — the same dual metric as
[SWE-Together](https://arxiv.org/abs/2606.29957) (final correctness + corrective
feedback turns). Failed fixes are reverted and learned from rather than retried
blind ([Pyligent](https://arxiv.org/abs/2607.07492): explicit backtrack
supervision).

## ADR-010: What three agents are for

Three agents stay for separate responsibilities, fresh context and independent reading.
We do not claim they catch more than one agent: a study of role-specialised code judges
(arXiv 2511.16708) saw no measurable gain, and we have not measured it for cleanup.

## ADR-011: Evidence over agreement

Each finding needs evidence, and agreement between agents only changes the order it is
looked at. Agents share habits, so they can be wrong together.

## ADR-012: Scripts for what must not be judgement calls

Undo, the before-and-after test check, merging, risk floors, status changes and the size
report are scripts. A rule a model can talk itself out of is not a safeguard. Every
script has a manual fallback described in the instructions.

## ADR-013: Checking and deep mode are options

Both are off by default. In one run on six samples the judge marked no finding false, so
whether checking removes false findings was not measured; it did throw out some findings
with unsafe fixes. Deep mode found more real issues in the same run, at more model calls.
The numbers are in `BENCHMARK.md`.
