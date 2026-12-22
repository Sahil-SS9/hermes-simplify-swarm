#!/usr/bin/env python3
"""Say whether a cleanup made the code smaller and simpler.

    python3 scripts/measure.py ID [ID ...] [--json]

IDs are the snapshots from snapshot.py, oldest first. Each file is compared as it
is now with the copy taken before its first edit. Lines are counted for every
file. Complexity (one plus each branch) is measured for Python only; other
languages say "not measured" rather than guess.

Stdlib-only. Exit 0 on success, 1 on refusal.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import json
import sys

import snapshot

BRANCHES = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler,
            ast.Assert, ast.match_case, ast.comprehension)


def complexity(data: bytes) -> int | None:
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError):
        return None
    total = 1
    for node in ast.walk(tree):
        if isinstance(node, BRANCHES):
            total += 1
        elif isinstance(node, ast.BoolOp):
            total += len(node.values) - 1
    return total


def originals(ids: list[str]) -> dict[str, bytes]:
    """Each file's content before the first of these snapshots that holds it."""
    root, base = snapshot.locate()
    before: dict[str, bytes] = {}
    for sid in ids:
        store, record = snapshot.load(base, sid)
        for i, entry in enumerate(record["files"]):
            if entry["path"] not in before:
                before[entry["path"]] = (store / "saved" / str(i)).read_bytes() if entry["before"] else b""
    return before


def measure(ids: list[str]) -> dict:
    root, _ = snapshot.locate()
    files = []
    for name, old in originals(ids).items():
        path = snapshot.check_path(root, name)
        new = path.read_bytes() if snapshot.exists(path) else b""
        diff = difflib.SequenceMatcher(None, old.splitlines(), new.splitlines(), autojunk=False)
        added = sum(j2 - j1 for tag, _, _, j1, j2 in diff.get_opcodes() if tag != "equal")
        removed = sum(i2 - i1 for tag, i1, i2, _, _ in diff.get_opcodes() if tag != "equal")
        python = name.endswith((".py", ".pyi"))
        files.append({"file": name, "added": added, "removed": removed, "net": added - removed,
                      "complexity_before": complexity(old) if python else None,
                      "complexity_after": complexity(new) if python else None})
    total = {key: sum(f[key] for f in files) for key in ("added", "removed", "net")}
    harder = any(None not in (f["complexity_before"], f["complexity_after"])
                 and f["complexity_after"] > f["complexity_before"] for f in files)
    return {"files": files, "total": total, "grew": total["net"] > 0 or harder}


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure what a cleanup changed.")
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")
    try:
        report = measure(args.ids)
    except (snapshot.Refused, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    for f in report["files"]:
        was, now = f["complexity_before"], f["complexity_after"]
        shape = "not measured" if was is None or now is None else f"{was} -> {now}"
        print(f"{f['file']}: +{f['added']} -{f['removed']} (net {f['net']:+d}), complexity {shape}")
    t = report["total"]
    print(f"total: +{t['added']} -{t['removed']} (net {t['net']:+d})")
    if report["grew"]:
        print("GREW: the code is longer or more complex than before. Give a reason or undo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
