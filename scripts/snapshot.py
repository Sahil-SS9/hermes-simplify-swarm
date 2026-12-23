#!/usr/bin/env python3
"""Save files before the swarm edits them, and undo only those edits.

    python3 scripts/snapshot.py save FILE [FILE ...] [--new FILE]   # before editing
    python3 scripts/snapshot.py seal ID                # straight after editing
    python3 scripts/snapshot.py restore ID [--force]   # undo
    python3 scripts/snapshot.py status ID

Save prints the ID the other commands need. Paths are read from the current
folder. Name each file you are about to create with --new, so restore can remove
it. Uncommitted work is part of what gets saved, and the git index is never touched.

Restore checks every file before changing any. It refuses if a file changed
after the seal, or if the snapshot was never sealed (an interrupted run). Show
the user the files and ask before using --force. Whatever restore replaces is
kept as well.

Stdlib-only. Exit 0 on success, 1 on refusal.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path


JUNCTION = 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT


class Refused(Exception):
    pass


def git_path(*args: str) -> Path | None:
    try:
        out = subprocess.run(["git", "rev-parse", *args], capture_output=True)
    except FileNotFoundError:
        return None
    return Path(os.fsdecode(out.stdout).rstrip("\r\n")).resolve() if out.returncode == 0 else None


def locate() -> tuple[Path, Path]:
    """Return (project root, folder that holds snapshots)."""
    root = git_path("--show-toplevel")
    if root:
        return root, git_path("--git-path", "simplify-swarm")
    if git_path("--git-dir"):
        raise Refused("run this from the project's files, not from inside .git")
    root = Path.cwd().resolve()
    if is_link(root / ".simplify-swarm"):
        raise Refused(".simplify-swarm: symlink, not supported")
    return root, root / ".simplify-swarm"


def is_link(path: Path) -> bool:
    """True for symlinks, and for Windows junctions, which is_symlink misses."""
    try:
        info = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == JUNCTION


def exists(path: Path) -> bool:
    """Like Path.exists, but an unreadable folder is an error, not a missing file."""
    try:
        path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    return True


def check_path(root: Path, rel: str) -> Path:
    """Refuse anything that is not a plain file location inside the project."""
    current = root
    for part in Path(rel).parts:
        current = current / part
        if is_link(current):
            raise Refused(f"{rel}: symlink, not supported")
    if exists(current) and not current.is_file():
        raise Refused(f"{rel}: not a regular file")
    if exists(current) and current.stat().st_nlink > 1:
        raise Refused(f"{rel}: has a second hard link, not supported")
    return current


def off_limits(rel: Path) -> bool:
    """True unless this is a plain path to a project file, relative to the root."""
    parts = [part.lower() for part in rel.parts]  # disks may ignore case
    return (not parts or bool(rel.anchor) or ".." in parts or ".git" in parts
            or parts[0] == ".simplify-swarm")


def relative(root: Path, name: str) -> str:
    # normpath, not resolve: resolving would hide a symlink from check_path
    full = Path(os.path.normpath(Path.cwd().resolve() / name))
    if not full.is_relative_to(root):  # the project may have been reached through a symlink
        same = next((p for p in reversed(full.parents) if p.exists()
                     and (p.samefile(root) or p.resolve().is_relative_to(root))), None)
        if same:
            full = (root if same.samefile(root) else same.resolve()) / full.relative_to(same)
    if not full.is_relative_to(root):
        raise Refused(f"{name}: outside the project")
    # normpath dropped any "..". If that changed which file is meant, a link was involved.
    if ".." in Path(name).parts and os.path.realpath(name) != os.path.realpath(full):
        raise Refused(f"{name}: '..' after a symlink, not supported")
    rel = full.relative_to(root)
    if off_limits(rel):
        raise Refused(f"{name}: not a project file")
    return rel.as_posix()


def digest(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if exists(path) else None


def mode_of(path: Path) -> int | None:
    return stat.S_IMODE(path.stat().st_mode) if exists(path) else None


def write_atomic(path: Path, data: bytes, mode: int, owner: list[int] | None = None) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".simplify-swarm-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        # setuid and setgid wait until the owner is known to be the right one.
        os.chmod(tmp, mode & 0o777 if owner else mode)
        if owner:
            if hasattr(os, "chown"):  # else it belongs to whoever runs this
                with contextlib.suppress(OSError):  # some sandboxes do not let root set owners
                    os.chown(tmp, *owner)
            info = os.stat(tmp)
            if [info.st_uid, info.st_gid] == owner:
                with contextlib.suppress(OSError):  # root may set owners but not modes
                    os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_record(store: Path, record: dict) -> None:
    write_atomic(store / "record.json", json.dumps(record, indent=2).encode(), 0o600)


def load(base: Path, sid: str) -> tuple[Path, dict]:
    store = base / sid
    if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{6}", sid) or not (store / "record.json").is_file():
        raise Refused(f"no snapshot called {sid}")
    try:
        record = json.loads((store / "record.json").read_text(encoding="utf-8"))
    except ValueError as exc:
        raise Refused(f"{sid}: the record is damaged; saved copies are in {store}") from exc
    # Without git a project can arrive with a record someone else wrote.
    for entry in record["files"]:
        parents = set(Path(entry["path"]).parents)
        for name in (entry["path"], *entry.get("new_dirs", [])):
            if off_limits(Path(name)) or (name != entry["path"] and Path(name) not in parents):
                raise Refused(f"{name}: not a project file")
    return store, record


def save(root: Path, base: Path, names: list[str], new: list[str]) -> str:
    if not names and not new:
        raise Refused("no files named")
    for name in names:
        if not exists(check_path(root, relative(root, name))):
            raise Refused(f"{name}: no such file in {Path.cwd()}. "
                          "For a file you are about to create, use --new")
    for name in new:
        if exists(check_path(root, relative(root, name))):
            raise Refused(f"{name}: already exists, so name it without --new")
    rels = list(dict.fromkeys(relative(root, n) for n in [*names, *new]))
    paths = [check_path(root, rel) for rel in rels]
    sid = f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
    store = base / sid
    (store / "saved").mkdir(parents=True, mode=0o700)
    if base.parent == root:
        write_atomic(base / ".gitignore", b"*\n", 0o644)  # replaces a planted link
    files = []
    for i, (rel, path) in enumerate(zip(rels, paths)):
        entry = {"path": rel, "before": None}
        if exists(path):
            data = path.read_bytes()
            write_atomic(store / "saved" / str(i), data, 0o600)
            entry["before"] = hashlib.sha256(data).hexdigest()
            entry["mode"] = mode_of(path)
            entry["owner"] = [path.stat().st_uid, path.stat().st_gid]
        else:
            entry["new_dirs"] = [p.relative_to(root).as_posix() for p in path.parents
                                 if p.is_relative_to(root) and not exists(p)]
        files.append(entry)
    write_record(store, {"sealed": False, "files": files})
    return sid


def seal(root: Path, base: Path, sid: str) -> None:
    store, record = load(base, sid)
    for entry in record["files"]:
        path = check_path(root, entry["path"])
        entry["after"], entry["after_mode"] = digest(path), mode_of(path)
    record["sealed"] = True
    write_record(store, record)


def restore(root: Path, base: Path, sid: str, force: bool) -> Path:
    store, record = load(base, sid)
    if not record["sealed"] and not force:
        raise Refused("not sealed: the run was interrupted, so later edits cannot be told "
                      "apart. Show the user the files and ask before using --force")
    # Check everything first, so a refusal changes nothing.
    checked = []
    for i, entry in enumerate(record["files"]):
        path = check_path(root, entry["path"])
        now = (digest(path), mode_of(path))
        checked.append(now[0])
        ours = [(entry["before"], entry.get("mode")), (entry.get("after"), entry.get("after_mode"))]
        if entry["before"] and digest(store / "saved" / str(i)) != entry["before"]:
            raise Refused(f"{entry['path']}: saved copy is damaged")
        if record["sealed"] and not force and now not in ours:
            raise Refused(f"{entry['path']}: changed after the swarm's edit")
    replaced = store / f"replaced-{time.time_ns()}"
    replaced.mkdir(mode=0o700)
    for i, entry in enumerate(record["files"]):
        try:
            path = check_path(root, entry["path"])
            if exists(path):
                data = path.read_bytes()
                write_atomic(replaced / str(i), data, stat.S_IMODE(path.stat().st_mode))
                # Hash first: it keeps the gap between the last read and the replace short.
                if (hashlib.sha256(data).hexdigest() not in (checked[i], entry["before"])
                        or path.read_bytes() != data):
                    raise Refused(f"{entry['path']}: changed during the restore")
            if entry["before"]:
                path.parent.mkdir(parents=True, exist_ok=True)
                write_atomic(path, (store / "saved" / str(i)).read_bytes(), entry["mode"], entry["owner"])
            else:
                path.unlink(missing_ok=True)
        except (Refused, OSError) as exc:
            raise Refused(f"stopped part way: {i} of {len(record['files'])} files restored. "
                          f"{exc}. Fix the cause and run restore again. "
                          f"Replaced versions are in: {replaced}") from exc
        for folder in entry.get("new_dirs", []):
            try:
                (root / folder).rmdir()
            except OSError:  # missing, or holds files that are not ours
                pass
    return replaced


def main() -> int:
    parser = argparse.ArgumentParser(description="Save files before edits; undo only those edits.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("save").add_argument("files", nargs="*")
    sub.choices["save"].add_argument("--new", action="append", default=[], metavar="FILE")
    for name in ("seal", "restore", "status"):
        sub.add_parser(name).add_argument("id")
    sub.choices["restore"].add_argument("--force", action="store_true")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):  # never fail on printing an unusual path
        stream.reconfigure(errors="backslashreplace")
    try:
        root, base = locate()
        if args.command == "save":
            print(save(root, base, args.files, args.new))
        elif args.command == "seal":
            seal(root, base, args.id)
        elif args.command == "restore":
            print(f"restored; replaced versions kept in: {restore(root, base, args.id, args.force)}")
        else:
            store, record = load(base, args.id)
            print(json.dumps({"store": str(store), **record}, indent=2))
    except (Refused, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
