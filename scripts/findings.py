#!/usr/bin/env python3
"""Merge the agents' findings.

    python3 scripts/findings.py merge REPORT [REPORT ...] --out merged.json [--scope FILE ...]
    python3 scripts/findings.py claims merged.json --out FOLDER
    python3 scripts/findings.py verdicts merged.json VERDICT [VERDICT ...]
    python3 scripts/findings.py set merged.json ID STATUS [--reason TEXT]
                                    [--snapshot ID --tests FILE]

Each REPORT is one agent's JSON, with or without a code fence around it. Every
finding ends up kept, counted as a duplicate (same file, line and subcategory, from
another agent or a word-for-word repeat) or listed as rejected with the reason. The tier is the higher of what the agent said
and the lowest tier the type of change allows. --scope names the files that were
meant to be analysed; anything skipped, unsupported or missing an agent's report is
listed as not checked, and only a run with no gaps says "no issues found".

"claims" writes one batch per file for the checkers, without the finders' confidence,
reasoning or agreement. "verdicts" records what the checkers found: refuted findings
move to their own list, and anything missing, unclear or contradictory is not_checked,
never confirmed.

A finding is open, fixed, rejected, deferred or not_checked. "fixed" needs the
snapshot taken before the edit and the testgate.py state file: the code must have
changed and the last `after` check must have passed since. The others that close
a finding need a reason.

Stdlib-only. Exit 0 on success, 1 on refusal, 2 if a report could not be read.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TIERS = ("SAFE", "CAREFUL", "RISKY")
REQUIRED = ("id", "file", "line", "language", "category", "subcategory", "description",
            "override_risk", "evidence")
AGENTS = ("hygiene", "clarity", "correctness")
LANGUAGES = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".pyi", ".go", ".rs")
# Pure deletions and inlines. Anything not listed needs at least a test run per file.
DELETIONS = {"unused_import", "unused_variable", "unused_export", "unreachable_branch",
             "commented_code", "stale_flag", "unused_dep", "extra_comment", "what_comment",
             "stale_comment", "pass_through", "any_cast"}
# Fixes that change behaviour.
BEHAVIOUR = {"n_plus_one", "memory_leak", "concurrency", "leaky_abstraction", "silent_failure"}


def floor(finding: dict) -> str:
    if (finding["category"] in BEHAVIOUR or finding.get("breaking_change")
            or finding.get("is_public_api")):
        return "RISKY"
    return "SAFE" if finding["subcategory"] in DELETIONS else "CAREFUL"


def read_json(path: Path, key: str) -> dict:
    text = path.read_text(encoding="utf-8-sig")
    fenced = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.S)
    report = json.loads(fenced.group(1) if fenced else text)
    if not isinstance(report, dict) or not isinstance(report.get(key), list):
        raise ValueError(f"no '{key}' list")
    return report


def problem(finding: object) -> str | None:
    if not isinstance(finding, dict):
        return "not an object"
    missing = [name for name in REQUIRED if finding.get(name) in (None, "")]
    if missing:
        return "missing " + ", ".join(missing)
    if finding["override_risk"] not in TIERS:
        return f"unknown risk {finding['override_risk']!r}"
    return None


def merge(paths: list[str], scope: list[str], expected: list[str] = AGENTS) -> dict:
    kept: dict[tuple, dict] = {}
    rejected, errors, ids = [], [], set()
    total = duplicates = 0
    reported, skipped = set(), []
    for name in paths:
        try:
            report = read_json(Path(name), "findings")
        except (OSError, ValueError) as exc:
            errors.append({"report": name, "reason": str(exc)})
            continue
        agent = str(report.get("agent") or Path(name).stem)
        reported.add(agent)
        for item in report.get("not_checked") or []:
            item = item if isinstance(item, dict) else {"file": str(item)}
            skipped.append({"file": str(item.get("file", "?")), "agent": agent,
                            "reason": str(item.get("reason") or "not given")})
        for finding in report["findings"]:
            total += 1
            reason = problem(finding)
            if reason:
                rejected.append({"agent": agent, "reason": reason, "finding": finding})
                continue
            key = (str(finding["file"]), str(finding["line"]), str(finding["subcategory"]))
            tier = max(finding["override_risk"], floor(finding), key=TIERS.index)
            # One agent listing two things on a line means two things, not a repeat.
            while key in kept and agent in kept[key]["agents"]:
                key += (str(finding.get("current_code")),)
                if key in kept and kept[key].get("current_code") == finding.get("current_code"):
                    break
            if key in kept:
                duplicates += 1
                entry = kept[key]
                entry["tier"] = max(entry["tier"], tier, key=TIERS.index)
                if agent not in entry["agents"]:
                    entry["agents"].append(agent)
                continue
            ident, n = str(finding["id"]), 2
            while ident in ids:
                ident, n = f"{finding['id']}-{n}", n + 1
            ids.add(ident)
            kept[key] = dict(finding, id=ident, tier=tier, agents=[agent], status="open")
    for entry in kept.values():
        entry["priority"] = len(entry["agents"])  # how soon to look at it, not how safe it is
    findings = sorted(kept.values(), key=lambda f: (
        TIERS.index(f["tier"]), -f["priority"], str(f["file"]), str(f["line"])))
    for file in scope:
        if not file.lower().endswith(LANGUAGES):
            skipped.append({"file": file, "agent": "all", "reason": "unsupported language"})
        skipped += [{"file": file, "agent": agent, "reason": "no report from this agent"}
                    for agent in expected if agent not in reported]
    return {"findings": findings, "rejected": rejected, "errors": errors, "not_checked": skipped,
            "counts": {"in": total, "kept": len(findings), "duplicates": duplicates,
                       "rejected": len(rejected)}}


STATUSES = ("open", "fixed", "rejected", "deferred", "not_checked")


class Refused(Exception):
    pass


def unindented(text: bytes) -> bytes:
    """Agents often drop indentation when quoting, so compare without it."""
    return b"\n".join(line.strip() for line in text.splitlines()).strip()


def proven(finding: dict, sid: str, tests: Path) -> None:
    """Refuse unless the code changed and the tests passed after the change."""
    import snapshot

    root, base = snapshot.locate()
    store, record = snapshot.load(base, sid)
    index = next((i for i, e in enumerate(record["files"]) if e["path"] == finding["file"]), None)
    if index is None:
        raise Refused(f"snapshot {sid} does not hold {finding['file']}")
    path = snapshot.check_path(root, finding["file"])
    old = (store / "saved" / str(index)).read_bytes() if record["files"][index]["before"] else b""
    new = path.read_bytes() if snapshot.exists(path) else b""
    code = unindented(str(finding.get("current_code") or "").encode())
    was, now = unindented(old), unindented(new)
    if not code or code not in was:
        raise Refused(f"the quoted code is not in the saved copy of {finding['file']}: "
                      "quote it exactly, or leave the finding open")
    if old == new or now.count(code) >= was.count(code):
        raise Refused(f"the code is still there in {finding['file']}")
    try:
        passed = json.loads(tests.read_text(encoding="utf-8")).get("after") == "pass"
    except (OSError, ValueError, AttributeError):
        passed = False
    if not passed:
        raise Refused(f"the last test check in {tests} did not pass")
    if snapshot.exists(path) and path.stat().st_mtime > tests.stat().st_mtime:
        raise Refused(f"{finding['file']} changed after the test check; run it again")


def set_status(args: argparse.Namespace) -> None:
    result = json.loads(args.merged.read_text(encoding="utf-8"))
    finding = next((f for f in result["findings"] if f["id"] == args.id), None)
    if finding is None:
        raise Refused(f"no finding called {args.id}")
    if args.status == "fixed":
        if not args.snapshot or not args.tests:
            raise Refused("fixed needs --snapshot ID and --tests FILE")
        proven(finding, args.snapshot, args.tests)
    elif args.status != "open" and not args.reason:
        raise Refused(f"{args.status} needs a --reason")
    finding["status"] = args.status
    finding.pop("reason", None)
    if args.reason:
        finding["reason"] = args.reason
    args.merged.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"{args.id}: {args.status}")


# All a checker is told: the claim and where to look.
CLAIM = ("id", "file", "line", "language", "subcategory", "description", "current_code",
         "suggested_change")
VERDICTS = ("confirmed", "refuted", "not_checked")


def claims(merged: Path, out: Path) -> None:
    result = json.loads(merged.read_text(encoding="utf-8"))
    by_file: dict[str, list] = {}
    for f in result["findings"]:
        by_file.setdefault(str(f["file"]), []).append({k: f.get(k) for k in CLAIM})
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("claims-*.json"):
        old.unlink()
    for n, (file, batch) in enumerate(sorted(by_file.items()), 1):
        (out / f"claims-{n}.json").write_text(
            json.dumps({"file": file, "claims": batch}, indent=2), encoding="utf-8")
    print(f"{len(by_file)} batches in {out}")


def apply_verdicts(merged: Path, paths: list[str]) -> int:
    result = json.loads(merged.read_text(encoding="utf-8"))
    said: dict[str, list] = {}
    unreadable = 0
    for name in paths:
        try:
            rows = read_json(Path(name), "verdicts")["verdicts"]
        except (OSError, ValueError) as exc:
            print(f"  UNREADABLE {name}: {exc}")
            unreadable += 1
            continue
        for row in rows:
            if isinstance(row, dict):
                said.setdefault(str(row.get("id")), []).append(row)
    kept, refuted = [], result.get("refuted", [])
    for f in result["findings"]:
        rows = said.get(f["id"], [])
        answers = {r.get("verdict") for r in rows if r.get("verdict") in VERDICTS and r.get("evidence")}
        clear = len(answers) == 1 and len(answers) == len({r.get("verdict") for r in rows})
        f["check"] = answers.pop() if clear else "not_checked"
        if clear:
            f["check_evidence"] = str(rows[0]["evidence"])
        (refuted if f["check"] == "refuted" else kept).append(f)
    result["findings"], result["refuted"] = kept, refuted
    merged.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for f in kept:
        print(f"  {f['check'].upper()} {f['id']} [{f['tier']}] {f['file']}:{f['line']} {f['description']}")
    for f in refuted:
        print(f"  REFUTED {f['id']} {f['file']}:{f['line']}: {f.get('check_evidence')}")
    return 2 if unreadable else 0


def show(result: dict) -> None:
    c = result["counts"]
    print(f"{c['in']} findings in: {c['kept']} kept, {c['duplicates']} duplicates, "
          f"{c['rejected']} rejected")
    for f in result["findings"]:
        print(f"  [{f['tier']}] {f['id']} {f['file']}:{f['line']} {f['subcategory']}: {f['description']}")
    for r in result["rejected"]:
        print(f"  REJECTED from {r['agent']}: {r['reason']}")
    for e in result["errors"]:
        print(f"  UNREADABLE {e['report']}: {e['reason']}")
    for n in result["not_checked"]:
        print(f"  NOT CHECKED {n['file']} by {n['agent']}: {n['reason']}")
    if not result["findings"]:
        gaps = result["rejected"] or result["errors"] or result["not_checked"]
        print("NOT A CLEAN RESULT: see the gaps above" if gaps else "NO ISSUES FOUND")


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge the agents' findings.")
    sub = parser.add_subparsers(dest="command", required=True)
    merging = sub.add_parser("merge")
    merging.add_argument("reports", nargs="+")
    merging.add_argument("--out", required=True, type=Path)
    merging.add_argument("--expect", nargs="+", default=AGENTS, help="agents that should report")
    merging.add_argument("--scope", nargs="*", default=[], help="files meant to be analysed")
    claiming = sub.add_parser("claims")
    claiming.add_argument("merged", type=Path)
    claiming.add_argument("--out", required=True, type=Path)
    judging = sub.add_parser("verdicts")
    judging.add_argument("merged", type=Path)
    judging.add_argument("verdicts", nargs="+")
    setting = sub.add_parser("set")
    setting.add_argument("merged", type=Path)
    setting.add_argument("id")
    setting.add_argument("status", choices=STATUSES)
    setting.add_argument("--reason")
    setting.add_argument("--snapshot")
    setting.add_argument("--tests", type=Path)
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")
    if args.command in ("claims", "verdicts"):
        try:
            if args.command == "claims":
                claims(args.merged, args.out)
                return 0
            return apply_verdicts(args.merged, args.verdicts)
        except (OSError, ValueError, KeyError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
    if args.command == "set":
        try:
            set_status(args)
        except Exception as exc:  # any failure means the status is not changed
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        return 0
    result = merge(args.reports, args.scope, args.expect)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    show(result)
    return 2 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
