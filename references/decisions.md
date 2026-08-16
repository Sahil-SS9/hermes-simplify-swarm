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
- *One multi-concern agent* — no single pass reliably spots dead code, naming
  issues, AND N+1 queries; a broad prompt burns context and misses depth.
- *Five-plus agents* — diminishing returns; consolidation cost grows and
  conflict resolution gets harder.

**Basis:** specialization + parallelization catches more with less context-burn
per agent (the "delegation intelligence" decompose→dispatch→integrate pattern,
see [SearchSwarm](https://arxiv.org/abs/2606.09730)).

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
behaviour). The 2026-05-28 incident where work landed without a tracked task
proved the bypass risk: a report presented and immediately acted on in the same
turn gives the user no real veto window.

**Basis:** the report exists so the user can veto before files change. Explicit
pre-authorisation ("apply everything safe") and `auto_apply: true` remain the
escape hatches.

## ADR-004 — Read-only analysis phase

**Decision:** agents analyze and return JSON; the orchestrator is the only writer.

**Rejected:** agents that edit directly — they conflict with each other and with
the consolidation step.

**Basis:** fresh eyes per concern; apply-once after merge. On Claude Code this is
enforced by tool restriction (no Write/Edit).

## ADR-005 — Platform-neutral core, platform-specific dispatch

**Decision:** the swarm pattern and agent definitions are portable; only dispatch
is platform-specific (`PLATFORMS.md`).

**Rejected:**
- *Hermes-only* — limits the skill's reach and the pool of contributors.
- *Fully generic* — would lose the precision of `delegate_task` on Hermes and
  `Task`-with-subagents on Claude Code.

**Basis:** the Agent Skills standard makes `SKILL.md` portable; the dispatch
adapter keeps each platform's native primitive sharp.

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
