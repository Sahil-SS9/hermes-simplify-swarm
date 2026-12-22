# Python — Detector Catalogue

Consolidated per-language detection signatures for the simplify-swarm agents.
This is the authoritative catalogue for Python; the agent prompts carry illustrative
examples of the same concerns.

## Hygiene (dead code, slop, redundant abstraction, stale state)

| Concern | Detection pattern |
|---------|-------------------|
| Unused imports | `import x` / `from x import y` never referenced |
| Unused variables | Assigned but never read (watch try/except + `as e` bindings) |
| Unused deps | `vulture`, `autoflake --check`, `pipdeptree` |
| Redundant guards | `if x is not None:` after an assertion upstream; defensive `isinstance` on a trusted type |
| Pass-through wrappers | `def get_user(id): return fetch_user(id)` |
| Commented-out code | Large `# ...` blocks of former code |

## Clarity (duplication, naming, structure, consistency)

| Concern | Detection pattern |
|---------|-------------------|
| Nested ternaries | `a if c else b if c2 else d` |
| Deep nesting | >3 levels of `if`/`for`/`try` |
| Generic names | `data`, `result`, `temp`, `val`, `obj`, `x`, `y` |
| Magic numbers | Bare literals other than 0/1/-1 with no named constant |
| Mixed style | `async def` + `asyncio.run` vs sync in same module; `%` vs `.format()` vs f-strings |

## Correctness (N+1, leaks, concurrency, silent failures)

| Concern | Detection pattern |
|---------|-------------------|
| N+1 queries | `Model.objects.get()`/`.filter()` inside `for`; missing `.select_related()`/`.prefetch_related()` (Django); `session.query().filter()` in loop without `joinedload` (SQLAlchemy); `cursor.execute("SELECT ...")` in loop |
| Memory leaks | `open()` without context manager; `socket`/`requests.Session()` without close; circular refs with `__del__`; global list/dict that only grows; `threading.Thread` never joined; un-exhausted generators holding big data |
| Concurrency | shared mutable state in `asyncio.gather` without `asyncio.Lock`; `asyncio.create_task` without reference; GIL-assumed atomicity on compound ops; bare `threading.Thread` without join |
| Silent failures | `except: pass`; bare `except:`; `except Exception:` that swallows; `logging.error` without re-raise |

## Detection commands

```bash
vulture .                                 # dead code
autoflake --check .                       # unused imports
ruff check --select F401,F841 .           # unused import / unused var
mypy .                                    # type errors
grep -rn "except:" --include="*.py" | grep -v "# "
grep -rn "except Exception:" --include="*.py"
```

## Gotchas

- `except ImportError:` at a top-level try often guards an optional dependency — read the callee before flagging as swallowed.
- `vulture` false-positives on dynamic access (`getattr`, `globals()[name]`, plugin registries). Grep before removing.

## sqlite3 connections

`with sqlite3.connect(path) as con:` commits or rolls back but does **not** close the
connection. Fix an unclosed one with `contextlib.closing(sqlite3.connect(path))`, or
`.close()` in `finally`. CPython closes an unreferenced connection when it is collected,
so measure before calling it a leak: a small, bounded growth is low severity.
