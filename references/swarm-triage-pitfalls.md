# Swarm Output Triage — User-Correction Patterns

Parallel agent reviews (simplify-swarm, or any other multi-agent review tool)
share a failure mode: they pattern-match narrow error-handling clauses, miss
guards inside callees, and inflate severity as a result.

## Severity Inflation from Pattern Matching

**Example:** two independent review swarms both flagged a narrow
`except ImportError` at a call site as CRITICAL. The callee had its own broad
`try/except` that returned the original value intact, so the realistic crash
surface was near-nil. A maintainer downgraded it to LOW: "Both swarms flagging
it independently just means both pattern-matched the same narrow except clause
without reading the callee."

**Rule:** before accepting any high-confidence / RISKY finding from a swarm,
read both sides of the call chain yourself. A swarm sees the throw site; it does
NOT see the catch site inside the callee. This is the single most common
false-positive pattern in adversarial reviews.

## Recommendations Without Domain Context

Swarms optimise for local code quality. They cannot weigh:

- Documented incident history (e.g. "this service has two regex-freeze incidents")
- Release plans (e.g. "these plugins are heading for standalone public repos")
- Measurement windows (e.g. "don't refactor while collecting comparison data")
- Operational threat models (e.g. "this pattern is user-supplied input, not bounded tool output")

When a swarm recommends removing a guard, extracting a shared utility, or
refactoring a large function, verify the recommendation against your operational
context. Reject any recommendation whose rationale is "code is cleaner" but whose
consequence is "removes a guard we need" or "couples artefacts that must ship
independently."

## Three Rejection Classes

### 1. Threat-model inversion

Finding: "remove this input-validation guard as over-engineered for bounded tool
output." Verdict: **Hard reject.** The input is user-supplied, not bounded tool
output, and the service has documented incidents where that input froze it. The
guard stays.

Before accepting a "remove this guard" recommendation, verify the threat model
the swarm assumed against your actual operational context.

### 2. Release-artefact coupling

Finding: "extract a shared utility from duplicated config-loading across
plugins." Verdict: **Reject for now.** The plugins are headed for standalone
public repos; a shared utility couples their release artefacts. ~80 duplicated
lines is the price of standalone plugins. Revisit only if they ship as a bundle.

When a swarm recommends extracting shared code, check whether the artefacts have
independent release trajectories.

### 3. Measurement-window interference

Finding: "decompose this large function." Verdict: **Deferred.** "Refactoring
mid-measurement invalidates the data you're collecting." Real improvements,
wrong time. Valid for after the window.

When a swarm runs during an active measurement window, defer any refactoring that
would change the behaviour being measured. Even correct improvements applied at
the wrong time produce garbage data.

## User Triage Workflow

The canonical triage pass after a swarm runs:

1. **Verify every high-confidence / RISKY claim against the tree.** The swarm
   cites file:line; grep it yourself. ~30% of severity calls shift on second
   reading.
2. **Correct severity.** Pattern-matched except clauses, regexes, and race
   conditions are the most common over-inflations. Read the callee, not just the
   throw site.
3. **Reject recommendations that are correct in principle but wrong in context.**
   Classify the rejection: threat-model inversion, release-artefact coupling, or
   measurement-window interference. State the reason explicitly so the swarm
   doesn't re-suggest it next time.
4. **Defer valid-but-wrong-time items.** "Real, but refactoring mid-measurement
   invalidates the data" is a legitimate deferral. Queue for after the window.
5. **Batch fixes in priority order.** Real bugs first, then root-cause
   architectural fixes, then logging/hardening/hygiene one-liners.

## Agreement between agents is not proof

The agents read the same code with similar habits, so they can be wrong together. Use
agreement to decide what to check first, then check it. Never move a finding to a safer
tier because more than one agent raised it.

## Check the suggested fix, not only the finding

A finding can be right and its fix wrong. A `with sqlite3.connect()` block, for one,
commits but never closes. An agent that rated its own fix SAFE has not tested it.

## Consolidate from final answers only

Some harnesses run workers in the background and show a live transcript that cuts long
answers short. Merge only each worker's delivered final answer, and never report "no
findings" from a transcript.

## Name the paths

When reviewing several folders or worktrees in one pass, write every path into each
worker's instructions, along with what it must not do: edit files, change git state or
run long jobs.
