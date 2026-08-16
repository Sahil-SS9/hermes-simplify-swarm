# Go — Detector Catalogue

Consolidated per-language detection signatures for the simplify-swarm agents.
This is the authoritative catalogue for Go; the agent prompts carry illustrative
examples of the same concerns.

## Hygiene (dead code, slop, redundant abstraction, stale state)

| Concern | Detection pattern |
|---------|-------------------|
| Unused imports/vars | The compiler errors on these — look instead for `_ = x` blank-assignments and `//nolint` suppressions hiding them |
| Unused deps | `go mod tidy` (removes unused), `golangci-lint` unused check |
| Redundant abstraction | Interface with a single implementation used only for testing; wrapper that adds no behavior |
| Commented-out code | Large `// ...` blocks of former code |

## Clarity (duplication, naming, structure, consistency)

| Concern | Detection pattern |
|---------|-------------------|
| Deep nesting | >3 levels of `if`/`for`/`switch`; use early `return` |
| Generic names | `data`, `result`, `tmp`, `val`, `x`, single-letter beyond loop indices |
| Error-handling style | Inconsistent `if err != nil { return err }` vs `panic` vs ignoring |
| Magic numbers | Bare literals other than 0/1/-1 with no named constant |

## Correctness (N+1, leaks, concurrency, silent failures)

| Concern | Detection pattern |
|---------|-------------------|
| N+1 queries | `db.Query()`/`db.QueryRow()`/`QueryContext` inside `for`; `gorm.First()`/`.Find()` in loop without `.Preload()`/`.Joins()`; `sqlx.Get()`/`.Select()` in loop; `bun.NewSelect()` in loop |
| Memory leaks | Goroutine without cancellation (`context.Context`/done channel); `http.Get()` without `defer resp.Body.Close()`; `os.Open()` without `defer f.Close()`; unbuffered channel with sender but no reader; `time.NewTicker()` without `defer t.Stop()`; slice retaining large backing array |
| Concurrency | Data race on shared var across goroutines; `sync.Mutex` without `defer mu.Unlock()`; `wg.Add()` inside goroutine; `select {}` with no default/timeout that can block forever; send on unbuffered channel with no concurrent receiver |
| Silent failures | `_ = err`; `result, _ := ...`; `_ = result`; error not checked before use |

## Detection commands

```bash
go vet ./...                              # standard vet
staticcheck ./...                         # more comprehensive
golangci-lint run                         # multi-linter
grep -rn "_ = err" --include="*.go"
grep -rn "defer.*Close" --include="*.go"  # verify close coverage
```

## Gotchas

- `go vet` misses many races; pair with `go test -race ./...` when concurrency findings surface.
- A goroutine blocked on a channel send with no reader is a leak, not a deadlock — `runtime.NumGoroutine()` growth is the tell.
