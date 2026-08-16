# TypeScript / JavaScript — Detector Catalogue

Consolidated per-language detection signatures for the simplify-swarm agents.
This is the authoritative catalogue for TS/JS; the agent prompts carry illustrative
examples of the same concerns.

## Hygiene (dead code, slop, redundant abstraction, stale state)

| Concern | Detection pattern |
|---------|-------------------|
| Unused imports | Import whose symbol is never referenced; check re-exports, type-only imports (`import type`), JSDoc references |
| Unused deps | `npx depcheck`, `npx knip` (watch for dynamic/string imports and reflection) |
| `as any` / `any` casts | `as any`, `as unknown as X`, `@ts-ignore`, `@ts-expect-error` (the latter two are slop when the code could be typed) |
| Redundant guards | `if (x === undefined \|\| x === null \|\| x === '')` on already-validated params; `typeof x !== 'undefined'` in typed contexts |
| Pass-through wrappers | `function getUser(id) { return fetchUser(id); }` — body is a single same-arg call |
| Stale flags | Feature flag constant always true/false across all environments |
| Commented-out code | Large `// ...` / `/* ... */` blocks of former code |

## Clarity (duplication, naming, structure, consistency)

| Concern | Detection pattern |
|---------|-------------------|
| Nested ternaries | `a ? b : c ? d : e` |
| Deep nesting | `if { if { if { ... }}}` beyond 3 levels |
| Generic names | `data`, `result`, `temp`, `item`, `obj`, `arr`, `res`, `ret` |
| Boolean flags | `fetchUsers(true, false)` |
| Magic numbers | Numeric literals other than 0/1/-1 with no named constant |
| Mixed style | `function` vs arrow in same file; async/await vs `.then()`; early-return vs nested-if |

## Correctness (N+1, leaks, concurrency, silent failures)

| Concern | Detection pattern |
|---------|-------------------|
| N+1 queries | `.find()` / `.findUnique()` / `.findFirst()` inside `for`/`forEach`/`map`; missing `.include()` (Prisma), `.populate()` (Mongoose), `relations:` (TypeORM); `await` in a loop that could be `Promise.all` |
| Memory leaks | `addEventListener` without `removeEventListener`; `setInterval`/`setTimeout` without clear; unmounted React `setState`; RxJS subscription without `.unsubscribe()`; WS/SSE opened without close |
| Concurrency | `array.forEach(async ...)`; missing `Promise.all`; `new Promise(async (resolve) => ...)`; floating promises (async call without await/catch); read-then-write shared state across async |
| Silent failures | `.catch(() => {})`; empty `catch {}`; `try {} catch (e) {}` with no handling |
| Redundant computation | `.filter()`/`.sort()`/`.map()` on the same array recomputed inside a loop (O(n) work in an O(n) loop → O(n²)); must state a measurable basis per `correctness-agent.md` |

## Detection commands

```bash
npx knip                                  # unused exports/deps
npx depcheck                              # unused npm packages
npx eslint . --rule 'no-unused-vars: error'
npx tsc --noEmit                          # type errors surface `as any` gaps
grep -rn "as any" --include="*.ts" --include="*.tsx"
grep -rn "catch\s*{" --include="*.ts" | grep -v "throw\|reject\|console"
```

## Gotchas

- `knip`/`ts-prune` false-positive on exports used via string imports, reflection, or a barrel file. Always grep the symbol name before removing.
- `.catch(() => {})` may be intentional (benign error). Flag, don't auto-remove.
