# The Consolidation Report

One plan, in tier order. Show what was checked, what was thrown out and why.

```
## Simplify Swarm — Consolidation Report

### Scope: {N} files analysed
### Not checked: {files and why, or "none"}

### SAFE ({count})
- path/to/file.ts:42 — Unused import `lodash` (confirmed: no other reference found)

### CAREFUL ({count})
- path/to/file.ts:15 — Nested ternary to if/else (confirmed)

### RISKY ({count})
- path/to/file.ts:120 — Query inside a loop (not checked: could not read the model file)

### Refuted ({count})
- path/to/file.ts:7 — "Unused export": imported by name in scripts/build.js
```

With checking off, leave out the confirmed marks and the Refuted section.

With checking on, mark each finding `confirmed` or `not checked`. A `not checked` finding is never applied
automatically.

## Correction rate

Report how many findings were confirmed, refuted and not checked. The share refuted is
the swarm's own intervention metric ([SWE-Together](https://arxiv.org/abs/2606.29957)):
high means the finders over-flagged.
