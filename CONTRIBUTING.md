# Contributing

Thanks for helping improve Simplify Swarm. Contributions that add detection
value or platform support are welcome.

## Ways to contribute

1. **Add a language pack** — the highest-value contribution. See below.
2. **Add detection patterns** — new sub-categories or signatures for an existing
   agent or language.
3. **Fix a false positive** — report or patch a pattern that fires when it
   shouldn't (see `references/swarm-triage-pitfalls.md` for the known classes).
4. **Add a platform dispatch adapter** — port the swarm to a new agent harness in
   `PLATFORMS.md`.
5. **Bug reports** — open an issue with the finding ID, file, and what the swarm
   got wrong.

## Adding a language pack

1. Copy `references/language-packs/rust.md` (the reference structure).
2. Fill in the three tables — Hygiene, Clarity, Correctness — with the language's
   concrete detection signatures.
3. Add a `## Detection commands` section with the language's linters/analyzers.
4. Add a `## Gotchas` section for false-positive risks specific to the language.
5. Register the pack in `SKILL.md` under "Supported Languages" (one table row).
6. Add an eval fixture under `evals/fixtures/<lang>/` with seeded issues and a
   manifest entry (see `evals/README.md`).

A good pack tells an agent *what patterns to look for in that language's code* —
not generic advice. Each row's detection pattern should be grep-able.

## Adding detection patterns

The agents' concerns live in `references/hygiene-agent.md`, `clarity-agent.md`,
and `correctness-agent.md`; the per-language signatures live in
`references/language-packs/`. Before adding a pattern, check it isn't already
covered in either place (the agent prompt carries the concern, the language pack
carries the concrete signature).

Follow the output contract: every finding needs `id`, `file`, `line`, `category`,
`subcategory`, `description`, `current_code`, `suggested_change`, `confidence`,
and `override_risk`. Do not add fields without updating the JSON schema in the
agent prompt AND the subagent file (`subagents/*.md`) — the two must stay in sync.

## Testing requirements

Public changes require proof they don't regress the skill:

1. **Structure** — `python3 scripts/validate.py` must pass (frontmatter, links,
   read-only subagents, no machine-local paths, pack registration).
2. **Behaviour** — if you change detection logic, add or update an eval fixture
   and show `scripts/score.py` precision/recall did not regress.
3. **Dispatch** — if you touch `PLATFORMS.md` or `subagents/*.md`, verify the
   subagents still load on Claude Code (`claude` must parse the frontmatter and
   the body) and that `delegate_task` still runs the three agents on Hermes.

## PR checklist

- [ ] `python3 scripts/validate.py` passes
- [ ] New language pack is registered in `SKILL.md`
- [ ] New detection pattern is added to BOTH the agent prompt and the subagent file
- [ ] Eval fixture + manifest updated, `scripts/score.py` does not regress
- [ ] `CHANGELOG.md` entry under `[Unreleased]`
- [ ] No machine-local paths, no secrets, no private-infrastructure references

## License

MIT — see `LICENSE`. By contributing you agree your work is licensed under MIT.
