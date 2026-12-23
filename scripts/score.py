#!/usr/bin/env python3
"""Score a simplify-swarm findings report against the seeded-issue manifest.

Usage:
    python3 scripts/score.py evals/findings.sample.json
    python3 scripts/score.py /path/to/my-findings.json --min-f1 0.8

The findings file is a JSON object with a top-level "findings" array. Each entry
needs "language", "category", "subcategory", "file" and "line". A finding counts
only if all of them match a seeded issue, within two lines. Repeats are ignored. Negative fixtures (clean code, red-herring guards) must
produce zero findings; any finding on one is a false positive. See
evals/README.md for the rationale.

Stdlib-only. Exit 0 if the total F1 reaches --min-f1 (default 1.0), otherwise 1,
also for missing or empty findings.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_manifest() -> dict:
    return json.loads((ROOT / "evals" / "manifest.json").read_text(encoding="utf-8"))


def load_findings(path: str) -> list[dict]:
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / path
    data = json.loads(p.read_text(encoding="utf-8"))
    items = data.get("findings", data if isinstance(data, list) else [])
    return items


def f1(p: float, r: float) -> float:
    if p + r == 0:
        return 0.0
    return 2 * p * r / (p + r)


def _matches_fixture(finding: dict, fixture_path: str) -> bool:
    """True if a finding's `file` field points at the given fixture path."""
    file = finding.get("file", "")
    if not file:
        return False
    file = file.replace("\\", "/")
    return file.endswith(fixture_path) or fixture_path.endswith(file)


# How far from the seeded lines a finding may point and still mean that issue.
NEARBY = 2


def _is_issue(finding: dict, fixture: str, issue: dict) -> bool:
    """Same kind of problem, in the same file, at about the same place."""
    try:
        line = int(finding.get("line"))
    except (TypeError, ValueError):
        return False
    return ((finding.get("category"), finding.get("subcategory"))
            == (issue["category"], issue["subcategory"])
            and _matches_fixture(finding, fixture)
            and any(first - NEARBY <= line <= last + NEARBY for first, last in issue["lines"]))


def check_negative_fixtures(manifest: dict, items: list[dict]) -> None:
    """Flag findings reported on clean/red-herring fixtures (expected zero)."""
    negative = manifest.get("negative", {})
    if not negative:
        return
    print()
    print("Negative fixtures (clean code — expected zero findings):")
    total_fp = 0
    for lang, paths in negative.items():
        for path in paths:
            hits = [f for f in items if _matches_fixture(f, path)]
            mark = "OK  " if not hits else "FAIL"
            print(f"  [{mark}] {lang:<10} {path}: {len(hits)} finding(s)")
            for h in hits:
                print(f"         -> {h.get('id', '?')} {h.get('category', '')}/"
                      f"{h.get('subcategory', '')} {h.get('file', '')}")
                total_fp += 1
    if total_fp:
        print(f"  WARNING: {total_fp} false positive(s) on clean fixtures — "
              f"precision regression (see references/swarm-triage-pitfalls.md)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Score a findings report.")
    parser.add_argument("findings")
    parser.add_argument("--min-f1", type=float, default=1.0, help="lowest total F1 that passes")
    args = parser.parse_args()

    manifest = load_manifest()
    items = load_findings(args.findings)

    if not items:
        print("no findings in input")
        return 1

    # A finding on a clean fixture is wrong whatever its category says.
    clean_hits: dict[str, int] = {}
    elsewhere = []
    for f in items:
        lang = next((name for name, paths in manifest.get("negative", {}).items()
                     if any(_matches_fixture(f, p) for p in paths)), None)
        if lang:
            clean_hits[lang] = clean_hits.get(lang, 0) + 1
        else:
            elsewhere.append(f)

    found_by_lang: dict[str, list] = {}
    for f in elsewhere:
        found_by_lang.setdefault(f.get("language", ""), []).append(f)

    print(f"{'language':<12} {'seed':>5} {'found':>5} {'TP':>4} {'FP':>4} {'FN':>4} "
          f"{'P':>6} {'R':>6} {'F1':>6}")
    print("-" * 68)

    tot_seed = tot_found = tot_tp = tot_fp = tot_fn = 0
    for lang, m in manifest.items():
        if lang == "negative":
            continue
        seeded = m["issues"]
        tp: set[str] = set()
        fp = []
        for finding in found_by_lang.get(lang, []):
            hits = [i["id"] for i in seeded if _is_issue(finding, m["fixture"], i)]
            tp.update(hits)  # a second report of the same issue changes nothing
            if not hits:
                fp.append(finding)
        fn = [i for i in seeded if i["id"] not in tp]
        wrong = len(fp) + clean_hits.get(lang, 0)
        reported = len(tp) + wrong
        p = len(tp) / reported if reported else 0.0
        r = len(tp) / len(seeded) if seeded else 0.0
        print(f"{lang:<12} {len(seeded):>5} {reported:>5} {len(tp):>4} {wrong:>4} "
              f"{len(fn):>4} {p:>6.2f} {r:>6.2f} {f1(p, r):>6.2f}")
        tot_seed += len(seeded)
        tot_found += reported
        tot_tp += len(tp)
        tot_fp += wrong
        tot_fn += len(fn)

    print("-" * 68)
    tp = tot_tp / tot_found if tot_found else 0.0
    tr = tot_tp / tot_seed if tot_seed else 0.0
    print(f"{'TOTAL':<12} {tot_seed:>5} {tot_found:>5} {tot_tp:>4} {tot_fp:>4} "
          f"{tot_fn:>4} {tp:>6.2f} {tr:>6.2f} {f1(tp, tr):>6.2f}")

    # warn about unseeded languages in the findings (likely a mislabel)
    unseeded = set(found_by_lang) - (set(manifest) - {"negative"})
    if unseeded:
        print(f"\nWARNING: findings reference unseeded language(s): {sorted(unseeded)}")

    check_negative_fixtures(manifest, items)

    total = f1(tp, tr)
    if total < args.min_f1:
        print(f"\nFAIL: total F1 {total:.2f} is below {args.min_f1:.2f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
