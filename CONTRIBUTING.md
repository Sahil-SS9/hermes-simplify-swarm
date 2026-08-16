# Contributing

Thanks for helping improve Simplify Swarm. Contributions that add detection
value or improve portable dispatch are welcome. Harness-specific adapters or
harness names in loadable content are not accepted (see ADR-005 in
`references/decisions.md`).

## Ways to contribute

1. **Add a language pack** — the highest-value contribution. See below.
2. **Add detection patterns** — new sub-categories or signatures for an existing
   agent or language.
3. **Fix a false positive** — report or patch a pattern that fires when it
   shouldn't (see `references/swarm-triage-pitfalls.md` for the known classes).
4. **Bug reports** — open an issue with the finding ID, file, and what the swarm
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
agent definition (`references/<x>-agent.md`).

## Learning from corrections

The highest-value contribution is a correction: a real false positive, false
negative, wrong-tier call, or failed fix. The full loop (classify → generalise →
reproduce → gate on the score) is in `references/corrections.md`. In short:

1. Open an issue/PR with the finding ID, file:line, what the swarm said, what was
   actually correct, and why it was wrong.
2. Turn it into a detection rule, not a one-off ("don't flag `typeof x` as slop
   when `x` is `unknown`", not "don't flag line 42").
3. Reproduce it as an eval fixture (a red-herring fixture for a false positive; a
   seeded issue for a false negative).
4. The patch merges only if `scripts/score.py` preserves or improves F1 and adds
   no false positives on the negative fixtures.

## Testing requirements

Public changes require proof they don't regress the skill. The five v2.0.0
detection guarantees and their exact scope are enumerated in `BENCHMARK.md` →
"Detection guarantees".

1. **Structure** — `python3 scripts/validate.py` must pass (frontmatter, links,
   one-level-deep references, no machine-local paths, pack registration).
2. **Behaviour** — if you change detection logic, add or update an eval fixture
   and show `scripts/score.py` precision/recall did not regress.
3. **Harness behaviour** — the agent definitions are harness-agnostic. If you
   change a dispatch-related instruction, confirm the three agents still run
   read-only and return valid JSON on the harness you test with.

## PR checklist

- [ ] `python3 scripts/validate.py` passes
- [ ] New language pack is registered in `SKILL.md`
- [ ] New detection pattern is added to the agent definition (`references/<x>-agent.md`)
- [ ] Eval fixture + manifest updated, `scripts/score.py` does not regress
- [ ] `CHANGELOG.md` entry under `[Unreleased]`
- [ ] No machine-local paths, no secrets, no private-infrastructure references

## License

MIT — see `LICENSE`. By contributing you agree your work is licensed under MIT.
