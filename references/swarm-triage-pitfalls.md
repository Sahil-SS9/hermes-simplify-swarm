# Swarm Output Triage — User-Correction Patterns

## Severity Inflation from Pattern Matching

Swarms (simplify-swarm, hermaguard, and any parallel agent review) share a
failure mode: they pattern-match narrow `except` clauses, missing guards in
callee internals, and inflate severity as a result.

**2026-06-11 example:** Both swarms flagged `except ImportError` at
`conversation_loop.py:754` as CRITICAL. The callee (`headroom_hook.py:157`)
has its own `try/except Exception` returning original messages intact, so
the realistic crash surface was near-nil. Sahil downgraded it to LOW:
"Both swarms flagging it independently just means both pattern-matched the
same narrow except clause without reading the callee."

**Rule:** Before accepting any HIGH+ finding from a swarm, read both sides
of the call chain yourself. A swarm sees the throw site; it does NOT see
the catch site inside the callee. This is the single most common
false-positive pattern in adversarial reviews.

## Recommendations Without Domain Context

Swarms optimise for local code quality. They cannot weigh:
- Documented incident history (e.g. "this VPS has two regex-freeze incidents")
- Release plans (e.g. "both plugins are heading for standalone public repos")
- Bake-off constraints (e.g. "don't refactor while collecting dogfooding data")
- Operational threat models (e.g. grep pattern is model-supplied, not bounded tool output)

When a swarm recommends removing a guard, extracting a shared utility, or
refactoring a god-function, verify the recommendation against your operational
context. Reject any recommendation whose rationale is "code is cleaner" but
whose consequence is "removes a guard we need" or "couples artefacts that
must ship independently."

## Three Rejection Classes (2026-06-11, all user-triaged)

### 1. Threat-model inversion
Finding: HYG-010 — remove blobstore ReDoS guard as "over-engineered for
bounded tool output lines."
Verdict: **Hard reject.** "The swarm got the threat model backwards. The
grep pattern is model-supplied, not bounded tool output, and this VPS has
two documented regex-freeze incidents (mnemosyne beam.py, entities.py
grind). The guard stays."

Before accepting a "remove this guard" recommendation, verify the threat
model the swarm assumed against your actual operational context.

### 2. Release-artefact coupling
Finding: HYG-003/004/005 + CLR-001/002/003 — extract shared
`hermes_plugin_utils.py` from duplicated config-loading across plugins.
Verdict: **Reject for now.** Both plugins (context_guard, truncation_rescuer)
are headed for standalone public repos (hermes-rescuer, Guard P5). A shared
utility module couples their release artefacts; ~80 duplicated lines is the
price of standalone plugins. Revisit only if they ship as a bundle.

When a swarm recommends extracting shared code, check whether the artefacts
have independent release trajectories.

### 3. Bake-off/data-collection window
Finding: CLR-005/006/007 — god-function decomposition of `_on_pre_llm`,
inline verify blocks, inline synthesis blocks.
Verdict: **Deferred.** "Refactoring the rescuer and delegate paths
mid-bake-off invalidates the data you're collecting." Real code improvements,
wrong time. Valid for after the bake-off decision.

When a swarm runs during an active measurement window, defer any refactoring
that would change the system behaviour being measured. Even correct
improvements applied at the wrong time produce garbage data.

## User Triage Workflow

The canonical triage pass after a swarm runs:

1. **Verify every HIGH+ claim against the tree.** The swarm cites file:line;
   grep it yourself. ~30% of severity calls shift on second reading.
2. **Correct severity.** Pattern-matched except clauses, regexes, and race
   conditions are the most common over-inflations. Read the callee, not
   just the throw site.
3. **Reject recommendations that are correct in principle but wrong in context.**
   Classify the rejection: threat-model inversion, release-artefact coupling,
   or measurement-window interference. State the reason explicitly so the
   swarm doesn't re-suggest it next time.
4. **Defer valid-but-wrong-time items.** "Real, but refactoring mid-bake-off
   invalidates the data" is a legitimate deferral. Queue for after the window.
5. **Batch fixes in priority order.** Real bugs first, then root-cause
   architectural fixes, then logging/hardening/hygiene one-liners.
