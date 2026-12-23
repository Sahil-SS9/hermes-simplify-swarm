#!/usr/bin/env python3
"""Deterministic validator for the simplify-swarm skill repo.

Stdlib-only so it runs in any CI / clean checkout. Exit code 0 = pass, 1 = fail.

Checks:
  1. SKILL.md frontmatter (name, description, version, author, license)
  2. Description is a single non-empty line, sane length
  3. Every relative link/path mentioned in the docs resolves to a real file
  4. No reference file chains into another reference file (one-level-deep rule)
  5. Every language pack is registered in SKILL.md's "Supported Languages" table
  6. No machine-local paths in the skill's loadable content (SKILL.md, references)
  7. No directive-injection markers in the skill's loadable content
  8. No git commands that throw away uncommitted work
  9. No test or build command run in a way that hides its exit code
  10. Every agent's example finding has the shared fields
  11. Deep mode gives every category to exactly one finder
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
    required = ["name:", "description:", "version:", "author:", "license:"]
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
    for d in ("references/", "scripts/", "evals/", "CONTRIBUTING.md",
              "BENCHMARK.md", "CHANGELOG.md", "SECURITY.md"):
        for m in re.finditer(re.escape(d) + r"[\w\-./]*", text):
            paths.add(m.group(0).rstrip(".,;:)`'"))
    return paths


def check_links_resolve() -> None:
    doc_files = ["SKILL.md", "CONTRIBUTING.md", "BENCHMARK.md",
                 "CHANGELOG.md", "README.md", "SECURITY.md"]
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


# --- 4. Language pack registration -------------------------------------------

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


# --- 5. No machine-local paths in skill content --------------------------------

# Paths that break for any other user if baked into the loadable skill content.
MACHINE_PATH_RE = re.compile(
    r"(/home/[\w.\-]+|/Users/[\w.\-]+|C:\\Users\\)"
)


def check_no_machine_paths() -> None:
    # Skill's loadable content only. The repo's own scripts/ and evals/ may
    # legitimately reference temp paths; install docs (README) mention
    # install targets. None of those are skill content.
    targets = [ROOT / "SKILL.md"]
    targets += list((ROOT / "references").rglob("*.md"))
    for f in targets:
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for m in MACHINE_PATH_RE.finditer(text):
            err(f"{f.relative_to(ROOT)}: machine-local path -> {m.group(0)}")


# --- 6. Directive-injection scan ----------------------------------------------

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
    targets = [ROOT / "SKILL.md"]
    targets += list((ROOT / "references").rglob("*.md"))
    for f in targets:
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for pat in INJECTION_PATTERNS:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                err(f"{f.relative_to(ROOT)}: possible directive-injection -> "
                    f"'{m.group(0)}'")


# --- 7. No commands that discard user work --------------------------------------

# The swarm runs on uncommitted changes, so these would delete the user's work.
DISCARD_RE = re.compile(
    r"\bgit(?:\.exe)?(?: +-[\w-]+(?:[= ](?:\"[^\"\n]*\"|[^\s-]\S*))?){0,4} +(?:"  # options may come first: git -C . reset
    r"checkout --|checkout\b[^`\n]{0,200}? (?:--(?!\S)|--force\b|-[a-z]*f[a-z]*\b|\.)"
    r"|switch\b[^`\n]{0,200}? (?:--force\b|-[a-z]*f[a-z]*\b|--discard-changes\b)"
    r"|reset\b[^`\n]{0,200}?--(?:hard|merge)"
    r"|(?:restore|clean|stash|checkout-index|read-tree|rm)\b"
    r")[^`\n]*"
)


def joined_lines(path: Path) -> str:
    """File text with shell line continuations joined, so a command is one line."""
    return path.read_text(encoding="utf-8", errors="ignore").replace("\\\n", " ")


def check_no_discard_commands() -> None:
    for f in [ROOT / "SKILL.md", *(ROOT / "references").rglob("*.md")]:
        if not f.is_file():
            continue
        for m in DISCARD_RE.finditer(joined_lines(f)):
            err(f"{f.relative_to(ROOT)}: discards uncommitted work -> {m.group(0)}")


# --- 8. No hidden exit codes ----------------------------------------------------

# `tests | tail` and `tests || true` report the second command, so a failing
# suite looks green.
HIDDEN_EXIT_RE = re.compile(
    r"(?:(\{project_\w+_command\})[^\n`]*[|;]"
    r"|\b(pytest|unittest|jest|vitest|tox|tsc|make (?:test|check|build)"
    r"|(?:npm|pnpm|yarn|bun)(?: run)? (?:test|build)|(?:go|cargo) (?:test|build|check))\b"
    r"[^\n`]*(?:\||; *(?:echo|true|tail|head|cat|grep|exit)\b))"
)
# In a table row a pipe is a cell border, unless it is escaped or inside code.
ROW_RE = re.compile(r"^[ \t]*\|.*", re.M)
BORDER_RE = re.compile(r"(`[^`\n]*`)|(?<!\\)\|")


def check_no_hidden_exit_codes() -> None:
    for f in [ROOT / "SKILL.md", *(ROOT / "references").rglob("*.md")]:
        if not f.is_file():
            continue
        text = ROW_RE.sub(lambda row: BORDER_RE.sub(lambda m: m[1] or "`", row[0]), joined_lines(f))
        for m in HIDDEN_EXIT_RE.finditer(text):
            err(f"{f.relative_to(ROOT)}: hides the exit code of {m.group(1) or m.group(2)}")


# --- 9. One finding format ------------------------------------------------------

SHARED_FIELDS = ("id", "file", "line", "language", "category", "subcategory", "description",
                 "current_code", "suggested_change", "confidence", "override_risk", "evidence")


def check_finding_format() -> None:
    for f in sorted((ROOT / "references").glob("*-agent.md")):
        text = f.read_text(encoding="utf-8", errors="ignore")
        start = text.find('"findings": [')
        example = text[start:text.find("\n    }", start)] if start >= 0 else ""
        for name in SHARED_FIELDS:
            if f'"{name}":' not in example:
                err(f"{f.name}: example finding lacks '{name}'")


# --- 10. Deep mode covers every category once -----------------------------------


def check_deep_mode() -> None:
    deep = ROOT / "references" / "deep-mode.md"
    if not deep.is_file():
        return
    known: set[str] = set()
    for f in (ROOT / "references").glob("*-agent.md"):
        for m in re.finditer(r'"category": "([a-z0-9_ |]+)"', f.read_text(encoding="utf-8")):
            known.update(part.strip() for part in m.group(1).split("|"))
    rows = [line.split("|") for line in deep.read_text(encoding="utf-8").splitlines()
            if line.startswith("|")]
    listed = [name for row in rows if len(row) > 3 for name in re.findall(r"`(\w+)`", row[3])]
    for name in sorted(known | set(listed)):
        if name not in known:
            err(f"deep mode lists unknown category {name}")
        elif listed.count(name) != 1:
            err(f"{name} belongs to {listed.count(name)} deep-mode finders")


# --- main ---------------------------------------------------------------------

def main() -> int:
    check_skill_frontmatter()
    check_links_resolve()
    check_no_reference_chains()
    check_language_packs_registered()
    check_no_machine_paths()
    check_no_directive_injection()
    check_no_discard_commands()
    check_no_hidden_exit_codes()
    check_finding_format()
    check_deep_mode()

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
