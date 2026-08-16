# Rust — Detector Catalogue

Per-language detection signatures for the simplify-swarm agents. Rust's ownership
model shifts the emphasis of each concern: the compiler catches most dead code and
data races, so the swarm's value concentrates on the *holes the compiler leaves* —
ignored errors, needless clones, `unsafe` escape hatches, and abstraction bloat.

## Hygiene (dead code, slop, redundant abstraction, stale state)

| Concern | Detection pattern |
|---------|-------------------|
| Dead code suppressions | `#[allow(dead_code)]`, `#[allow(unused)]`, `#[allow(unused_imports)]` — each hides a decision the author punted on |
| Ignored values | `let _ = value;` — explicitly dropping a `Result`/future/must-use value |
| Leftover markers | `todo!()`, `unimplemented!()`, `unreachable!()` surviving in non-prototype code |
| `unsafe` escape hatches | `unsafe { ... }` blocks and `unsafe impl Send/Sync` — flag for justification; most are avoidable |
| Needless `clone()` | `.clone()` on an owned value, or a `&T` that's cloned then only read; `to_owned()` on a `&str` that could borrow |
| Commented-out code | Large `// ...` blocks of former code |

## Clarity (duplication, naming, structure, consistency)

| Concern | Detection pattern |
|---------|-------------------|
| `match` vs `if let` | `match` with a single meaningful arm + `_ => {}` — use `if let`; conversely a chain of `if let`/`else if` that a `match` would express |
| Deep nesting | >3 levels of `if`/`for`/`match`; extract guards or use early `return` |
| Generic names | `data`, `result`, `tmp`, `x`, single-letter beyond loop indices |
| Over-genericization | `Box<dyn Trait>` where a concrete type or a generic param suffices; needless lifetime annotations |
| Turbofish / type verbosity | `let x: Vec<u32> = vec![...]` where inference would suffice; `::<T>` turbofish on a call that can infer |
| Magic numbers | Bare literals other than 0/1 with no named constant |

## Correctness (N+1, leaks, concurrency, silent failures)

| Concern | Detection pattern |
|---------|-------------------|
| N+1 queries | `sqlx::query(...).fetch_one/all` / `.bind()` inside `for`; `diesel` `::load()` in loop; `reqwest::get()` / `.send()` in loop; per-item `.await` on a DB/HTTP call where batch/`join_all` would do |
| Memory leaks | `std::mem::forget`; `Box::leak`; `Rc<RefCell<T>>` / `Arc<Mutex<T>>` reference cycles; `thread::spawn` with handle never joined and no scope; leaked `Sender` keeping a channel open forever |
| Concurrency | `Mutex`/`RwLock` guard held across `.await` (deadlock + `!Send` future); `.lock().unwrap()` poisoning panic risk; `unsafe impl Send/Sync` on types with raw pointers; non-atomic shared mutable state |
| Silent failures | `let _ = result;` (ignored `Result`); `if let Err(_) = ... {}` swallowing; `.unwrap()`/`.expect()` in production paths; `unwrap_or_default()` masking an error; `match result { Ok(v) => v, Err(_) => fallback }` with no log |

## Detection commands

```bash
cargo clippy -- -W clippy::all -W clippy::pedantic   # lints, including needless clones
cargo check                                         # type + borrow errors
cargo machete                                       # unused dependencies (cargo-machete)
cargo udeps                                         # unused deps (cargo-udeps, nightly)
cargo clippy -- -W clippy::unwrap_used -W clippy::expect_used   # find unwrap/expect
grep -rn "let _ =" --include="*.rs"
grep -rn "unsafe" --include="*.rs"
```

## Gotchas

- The compiler already rejects unused imports/variables and data races, so do NOT re-flag what `cargo check` catches — focus on `#[allow(...)]` suppressions, ignored `Result`s, and `unsafe`.
- `.clone()` in Rust is sometimes cheaper than a borrow in hot paths (e.g. cloning an `Arc` is an atomic increment). Only flag clones of owned, non-`Arc` data.
- `unwrap()` in tests/examples is idiomatic; only flag it in production code paths. `cargo clippy -- -W clippy::unwrap_used` without scope will false-positive on tests.

## Contribute more languages

To add a pack (e.g. Zig, Kotlin, Java, C#): copy this file, mirror the
Hygiene/Clarity/Correctness table structure, add the language's detection
commands, and register it in `SKILL.md` under "Supported Languages". See
`CONTRIBUTING.md`.
