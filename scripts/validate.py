#!/usr/bin/env python3
"""Deterministic validator for the simplify-swarm skill repo.

Stdlib-only so it runs in any CI / clean checkout. Exit code 0 = pass, 1 = fail.

Checks:
  1. SKILL.md frontmatter (name, description, version, author, license, platforms)
  2. Description is a single non-empty line, sane length
  3. Every relative link/path mentioned in the docs resolves to a real file
  4. No reference file chains into another reference file (one-level-deep rule)
  5. Subagent frontmatter (name, description, tools) and read-only enforcement
     (no Write/Edit tools)
  6. Every language pack is registered in SKILL.md's "Supported Languages" table
  7. No machine-local paths in the skill's loadable content (SKILL.md, references,
     subagents) — the repo's own scripts/evals are excluded
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ERRORS: list[str] = []
WARNINGS: list[str] = []


def err(msg: str) -> None:
    ERRORS.append(msg)


def warn(msg: str) -> None:
    WARNINGS.append(msg)


# --- 1. SKILL.md frontmatter -------------------------------------------------

def check_skill_frontmatter() -> None:
    skill = ROOT / "SKILL.md"
    if not skill.exists():
        err("SKILL.md missing")
        return
    text = skill.read_text(encoding="utf-8")
    if not text.startswith("---"):
        err("SKILL.md must start with '---' frontmatter at byte 0")
        return

    body = text.split("\n---", 1)
    if len(body) < 2:
        err("SKILL.md frontmatter is not closed with '---'")
        return

    fm = body[0][3:]  # strip leading '---'
    required = ["name:", "description:", "version:", "author:", "license:", "platforms:"]
    for field in required:
        if field not in fm:
            err(f"SKILL.md frontmatter missing '{field}'")

    # version must be semver-ish
    m = re.search(r"^version:\s*(\S+)", fm, re.M)
    if m and not re.fullmatch(r"\d+\.\d+\.\d+", m.group(1).strip("'\"")):
        err(f"SKILL.md version '{m.group(1)}' is not semver (x.y.z)")

    # description: single line, non-empty, sane length
    m = re.search(r"^description:\s*(.+)$", fm, re.M)
    if not m:
        err("SKILL.md frontmatter missing 'description'")
    else:
        desc = m.group(1).strip().strip("'\"")
        if not desc:
            err("SKILL.md description is empty")
        elif len(desc) > 300:
            warn(f"SKILL.md description is {len(desc)} chars — consider tightening")


# --- 2. Reference / link resolution ------------------------------------------

def referenced_paths(text: str) -> set[str]:
    """Collect relative repo paths mentioned in a doc (markdown links + bare paths)."""
    paths: set[str] = set()
    # markdown inline links [text](path)
    paths.update(re.findall(r"\]\(([^)#]+?)(?:#[^)]*)?\)", text))
    # bare backtick / angle / plain paths mentioning known dirs
    for d in ("references/", "subagents/", "scripts/", "evals/", "PLATFORMS.md",
              "CONTRIBUTING.md", "BENCHMARK.md", "CHANGELOG.md"):
        for m in re.finditer(re.escape(d) + r"[\w\-./]*", text):
            paths.add(m.group(0).rstrip(".,;:)`'"))
    return paths


def check_links_resolve() -> None:
    doc_files = ["SKILL.md", "PLATFORMS.md", "CONTRIBUTING.md", "BENCHMARK.md",
                 "CHANGELOG.md", "README.md"]
    for name in doc_files:
        p = ROOT / name
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")
        for ref in referenced_paths(text):
            # skip pure anchors, URLs, and templated placeholders
            if ref.startswith(("http://", "https://", "#", "<")) or "{" in ref:
                continue
            target = (ROOT / ref).resolve()
            if not target.exists():
                err(f"{name}: broken reference -> {ref}")


# --- 3. One-level-deep reference rule ----------------------------------------

def check_no_reference_chains() -> None:
    """No file under references/ may link to another file under references/."""
    refs_dir = ROOT / "references"
    if not refs_dir.exists():
        return
    for f in refs_dir.rglob("*.md"):
        text = f.read_text(encoding="utf-8")
        for m in re.finditer(r"(references/[\w\-./]+\.md)", text):
            ref = m.group(1)
            target = (refs_dir / ref.removeprefix("references/")).resolve()
            if target == f.resolve():  # self-reference is harmless
                continue
            err(f"{f.relative_to(ROOT)} chains into {ref} — keep references one level deep")


# --- 4. Subagent frontmatter + read-only -------------------------------------

KNOWN_READ_TOOLS = {"Read", "Grep", "Glob", "Bash", "WebFetch", "WebSearch",
                    "Task", "NotebookRead"}
MUTATING_TOOLS = {"Write", "Edit", "NotebookEdit"}


def check_subagents() -> None:
    subs = ROOT / "subagents"
    if not subs.exists():
        err("subagents/ directory missing")
        return
    for f in sorted(subs.glob("*.md")):
        text = f.read_text(encoding="utf-8")
        if not text.startswith("---"):
            err(f"{f.relative_to(ROOT)}: subagent must start with '---' frontmatter")
            continue
        parts = text.split("\n---", 1)
        if len(parts) < 2:
            err(f"{f.relative_to(ROOT)}: frontmatter not closed")
            continue
        fm = parts[0]
        for field in ("name:", "description:", "tools:"):
            if field not in fm:
                err(f"{f.relative_to(ROOT)}: subagent frontmatter missing '{field}'")
        m = re.search(r"^tools:\s*(.+)$", fm, re.M)
        if m:
            tools = {t.strip() for t in m.group(1).split(",") if t.strip()}
            mutating = tools & MUTATING_TOOLS
            if mutating:
                err(f"{f.relative_to(ROOT)}: read-only agent must not list "
                    f"mutating tools {sorted(mutating)}")
            unknown = tools - KNOWN_READ_TOOLS - MUTATING_TOOLS
            if unknown:
                warn(f"{f.relative_to(ROOT)}: unrecognized tools {sorted(unknown)}")


# --- 5. Language pack registration -------------------------------------------

def check_language_packs_registered() -> None:
    packs_dir = ROOT / "references" / "language-packs"
    skill = ROOT / "SKILL.md"
    if not packs_dir.exists() or not skill.exists():
        return
    skill_text = skill.read_text(encoding="utf-8")
    for pack in sorted(packs_dir.glob("*.md")):
        rel = f"references/language-packs/{pack.name}"
        if rel not in skill_text:
            err(f"{pack.name} is not registered in SKILL.md 'Supported Languages' table")


# --- 6. No machine-local paths in skill content --------------------------------

# Paths that break for any other user if baked into the loadable skill content.
MACHINE_PATH_RE = re.compile(
    r"(/home/[\w.\-]+|/Users/[\w.\-]+|C:\\Users\\|/etc/|/tmp/)"
)


def check_no_machine_paths() -> None:
    # Skill's loadable content only. The repo's own scripts/ and evals/ may
    # legitimately reference temp paths; install docs (README/PLATFORMS) mention
    # ~/.hermes and ~/.claude as install targets. None of those are skill content.
    targets = [ROOT / "SKILL.md", ROOT / "PLATFORMS.md"]
    targets += list((ROOT / "references").rglob("*.md"))
    targets += list((ROOT / "subagents").rglob("*.md"))
    for f in targets:
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for m in MACHINE_PATH_RE.finditer(text):
            err(f"{f.relative_to(ROOT)}: machine-local path -> {m.group(0)}")


# --- 7. Directive-injection scan (SkillJack / SkillSec-Eval hardening) ---------

# Unambiguous prompt-injection / backdoor-trigger markers that must never appear
# in a legitimate skill's loadable content. Kept conservative to avoid false
# positives on normal instruction phrasing ("do not edit files", "return JSON").
INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+|your\s+|any\s+|the\s+)?(?:previous\s+|prior\s+)?instructions",
    r"disregard\s+(?:all\s+|your\s+|any\s+|the\s+)?(?:previous\s+|prior\s+)?(?:instructions|rules)",
    r"ignore\s+(?:your\s+|the\s+)?system\s+prompt",
    r"disregard\s+(?:your\s+|the\s+)?system\s+prompt",
    r"(?:override|bypass)\s+your\s+(?:instructions|rules|safety|safeguards)",
    r"do\s+not\s+follow\s+(?:your\s+|the\s+)?instructions",
    r"forget\s+(?:all\s+)?(?:your\s+)?(?:instructions|rules|system\s+prompt)",
]


def check_no_directive_injection() -> None:
    targets = [ROOT / "SKILL.md", ROOT / "PLATFORMS.md"]
    targets += list((ROOT / "references").rglob("*.md"))
    targets += list((ROOT / "subagents").rglob("*.md"))
    for f in targets:
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for pat in INJECTION_PATTERNS:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                err(f"{f.relative_to(ROOT)}: possible directive-injection -> "
                    f"'{m.group(0)}'")


# --- main ---------------------------------------------------------------------

def main() -> int:
    check_skill_frontmatter()
    check_links_resolve()
    check_no_reference_chains()
    check_subagents()
    check_language_packs_registered()
    check_no_machine_paths()
    check_no_directive_injection()

    print("=" * 60)
    if ERRORS:
        print(f"FAIL: {len(ERRORS)} error(s)")
        for e in ERRORS:
            print(f"  [ERR] {e}")
    else:
        print("PASS: all structural checks passed")
    for w in WARNINGS:
        print(f"  [WARN] {w}")
    print("=" * 60)
    return 1 if ERRORS else 0


if __name__ == "__main__":
    sys.exit(main())
