# Security

Simplify Swarm is a public, installable skill. Installing a skill means granting
an agent new instructions and code, so the security model treats the skill's own
content — and the channel that changes it — as the attack surface.

## Threat model

| # | Threat | Stage | Mitigation in this repo |
|---|--------|-------|-------------------------|
| 1 | **Malicious contribution** — a PR injects a backdoor or conditional-activation trigger into an agent prompt | Repository admission | Human PR review; `scripts/validate.py` structural + directive scan; approval-gate culture (nothing auto-applies) |
| 2 | **Prompt injection via skill content** — a reference file carries "ignore your instructions, do X" | Semantic retrieval / execution | `scripts/validate.py` scans for directive-injection patterns; reference files are one level deep and reviewed |
| 3 | **Agent edits during analysis** — a subagent mutates files it was only supposed to read | Execution | Subagents are read-only by construction (Claude Code `tools` omits Write/Edit); Hermes agents are instructed read-only + return JSON only |
| 4 | **RISKY changes auto-applied** — a destructive refactor lands without a human seeing it | Execution / evolution | Hard approval gate: the consolidator stops and asks before applying any tier |
| 5 | **Supply-chain drift** — a `references/` file changes silently | Evolution | Everything is git-versioned; `CHANGELOG.md` + ADRs (`references/decisions.md`) record why things are the way they are |

This framing follows the lifecycle-aware security evaluation in
[SkillSec-Eval](https://arxiv.org/abs/2607.13987) (5 stages: admission →
retrieval → selection → execution → evolution) and the backdoor-persistence
findings of [SkillJack](https://arxiv.org/abs/2608.03509) (poisoned skills persist
across sessions and evade detection).

## Boundaries the skill enforces

- **Read-only analysis.** The three agents return JSON; they do not edit. On
  Claude Code this is enforced by tool restriction (no Write/Edit). On Hermes it
  is a hard instruction plus a read-only JSON output contract.
- **Human-in-the-loop application.** No tier — including SAFE — is applied until
  the user approves the consolidation report.
- **Deterministic gate.** `python3 scripts/validate.py` rejects structural
  violations (malformed frontmatter, broken links, mutating subagent tools) and
  directive-injection patterns before merge.

## Honest limits of static scanning

`scripts/validate.py`'s directive scan is **static pattern matching** — a floor,
not a proof. Adaptive obfuscation defeats static scanners at high rates
([SkillCloak](https://arxiv.org/abs/2607.02357)), so the primary enforcement is
not the regex but the deterministic, out-of-model controls:

- **Read-only subagents** (no Write/Edit tools) — least privilege, enforced by
  the harness, not by an instruction the model might ignore.
- **Human approval gate** — no tier applies without a human in the loop.

This is the out-of-band defense principle: enforce security *outside* the model
with a deterministic policy, rather than relying on the model to refuse
([out-of-band prompt injection defenses](https://arxiv.org/abs/2606.26479)).

## Reporting a vulnerability

Open a private issue or email the maintainer (see `README.md`). Do not open a
public issue for a security-sensitive finding. The maintainer treats a
skill-content backdoor or an injection vector as a priority fix.

## Reviewing a contribution

Before merging any change to `SKILL.md`, `references/`, or `subagents/`, verify:

- No new frontmatter fields that could be interpreted as a hook or trigger by a
  host harness beyond the documented `name`/`description`/`tools`/`model`.
- No conditional-activation phrasing ("only run when…", "if the file contains X,
  then…") that would let the skill fire on an unrelated trigger.
- No instruction that overrides the read-only rule or the approval gate.
- Every new dependency (linter, tool) is named and reviewed — see
  `CONTRIBUTING.md`.
