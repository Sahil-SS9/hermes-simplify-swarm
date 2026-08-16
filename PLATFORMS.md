# Platforms

Simplify Swarm's swarm pattern — three parallel read-only analysis agents, a
consolidator, and risk-tiered application — is **platform-neutral**. Only the
*dispatch* step is platform-specific. This file documents how to run the swarm
on each supported platform.

The three agent definitions (`references/<x>-agent.md` for Hermes,
`subagents/<x>.md` for Claude Code) are interchangeable: they describe the same
concerns with the same JSON output contract.

---

## Hermes Agent (primary)

The reference implementation. The orchestrator (the main agent running
`SKILL.md`) dispatches the three agents in parallel via `delegate_task`.

**Install:**

```bash
mkdir -p ~/.hermes/skills/software-development
cd ~/.hermes/skills/software-development
git clone https://github.com/Sahil-SS9/hermes-simplify-swarm.git simplify-swarm
```

**Dispatch** (from `SKILL.md` Step 2):

```python
delegate_task(
    tasks=[
        {
            "goal": "Hygiene agent: find dead code, AI slop, redundant abstractions, stale state, utility opportunities.",
            "context": "<file_list>...</file_list>\n<git_diff>...</git_diff>\n<instructions>references/hygiene-agent.md</instructions>",
            "toolsets": ["terminal", "file"],
            "role": "leaf",
        },
        { "goal": "Clarity agent: find duplication, naming, structure, consistency issues.", "...": "references/clarity-agent.md" },
        { "goal": "Correctness agent: find N+1, leaks, concurrency, silent failures.", "...": "references/correctness-agent.md" },
    ]
)
```

The consolidator (the same main agent) merges findings and applies them in
SAFE → CAREFUL → RISKY order after the approval gate.

---

## Claude Code

The skill installs as an Agent Skills pack; the three agents install as native
subagents so Claude Code can delegate to them directly.

**Install:**

```bash
# Skill
mkdir -p .claude/skills/simplify-swarm
cp SKILL.md references -r .claude/skills/simplify-swarm/   # or clone the repo there

# Subagents (read-only: no Write/Edit tools)
mkdir -p .claude/agents
cp subagents/hygiene.md subagents/clarity.md subagents/correctness.md .claude/agents/
```

**Invoke:**

- Natural language: "run simplify-swarm on my changes"
- Or `/simplify-swarm` (skills create a slash command in Claude Code)

**Dispatch:** the main conversation spawns the three subagents in parallel via
the `Task` tool, passing each the file list + diff, then consolidates the three
JSON reports. The subagents are read-only by construction (`tools` omits Write
and Edit), so the analysis phase cannot mutate files.

---

## Other Agent-Skills-compatible platforms (Codex, OpenCode, …)

`SKILL.md` follows the open Agent Skills standard (`name`, `description`,
`license`, body markdown, `references/`). The frontmatter and the three
detection references are portable to any platform that implements the standard.

The multi-agent dispatch is a pattern to adapt, not a drop-in: each platform
has its own sub-agent/task primitive. The `subagents/*.md` files use Claude
Code's frontmatter schema; to target another platform, translate the
`tools`/`model` fields to that platform's equivalent and keep the body and JSON
output contract unchanged.

> **Honesty note:** Hermes and Claude Code dispatch are exercised in this repo's
> test suite. Codex/OpenCode portability is stated as *standard-compatible*, not
> yet end-to-end verified on those CLIs. See `CONTRIBUTING.md` to help close
> that gap.
