from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "snapshot.py"
GIT_ENV = {
    **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
}


def load_tool():
    spec = importlib.util.spec_from_file_location("snapshot", SCRIPT)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


class SnapshotCase(unittest.TestCase):
    use_git = True

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        if self.use_git:
            self.git("init", "-q")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.root, env=GIT_ENV, check=True,
                              capture_output=True, text=True).stdout

    def commit(self, name: str, data: bytes) -> Path:
        path = self.write(name, data)
        self.git("add", "--", name)
        self.git("commit", "-qm", "base")
        return path

    def write(self, name: str, data: bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def run_tool(self, *args: str, cwd: Path | None = None, ok: bool = True) -> str:
        result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.root,
                                env=GIT_ENV, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout.strip() if ok else result.stderr

    def save(self, *names: str) -> str:
        return self.run_tool("save", *names).splitlines()[-1]


class RestoreTests(SnapshotCase):
    def test_keeps_unstaged_user_edits(self) -> None:
        path = self.commit("a.py", b"base\n")
        path.write_bytes(b"base\nuser edit\r\n\xff")
        sid = self.save("a.py")
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        self.run_tool("restore", sid)
        self.assertEqual(path.read_bytes(), b"base\nuser edit\r\n\xff")

    def test_leaves_staged_changes_alone(self) -> None:
        path = self.commit("a.py", b"base\n")
        path.write_bytes(b"staged\n")
        self.git("add", "a.py")
        path.write_bytes(b"staged\nunstaged\n")
        before = self.git("ls-files", "-s")
        sid = self.save("a.py")
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        self.run_tool("restore", sid)
        self.assertEqual(path.read_bytes(), b"staged\nunstaged\n")
        self.assertEqual(self.git("ls-files", "-s"), before)

    def test_untracked_deleted_and_created_files(self) -> None:
        untracked = self.write("dir with space/new file.py", b"mine\n")
        created = self.root / "fresh/deep/helper.py"
        sid = self.save("dir with space/new file.py", "--new", "fresh/deep/helper.py")
        untracked.unlink()
        self.write("fresh/deep/helper.py", b"swarm\n")
        self.run_tool("seal", sid)
        self.run_tool("restore", sid)
        self.assertEqual(untracked.read_bytes(), b"mine\n")
        self.assertFalse(created.exists())
        self.assertFalse((self.root / "fresh").exists())

    def test_created_folder_with_user_file_is_kept(self) -> None:
        sid = self.save("--new", "fresh/helper.py")
        self.write("fresh/helper.py", b"swarm\n")
        self.run_tool("seal", sid)
        mine = self.write("fresh/mine.py", b"mine\n")
        self.run_tool("restore", sid)
        self.assertEqual(mine.read_bytes(), b"mine\n")

    @unittest.skipIf(os.name == "nt", "POSIX file modes")
    def test_executable_bit(self) -> None:
        path = self.write("run.sh", b"#!/bin/sh\n")
        path.chmod(0o755)
        sid = self.save("run.sh")
        path.write_bytes(b"swarm\n")
        path.chmod(0o644)
        self.run_tool("seal", sid)
        self.run_tool("restore", sid)
        self.assertEqual(path.stat().st_mode & 0o777, 0o755)

    @unittest.skipUnless(hasattr(os, "chown"), "POSIX ownership")
    def test_undo_as_root_keeps_the_owner(self) -> None:
        path = self.write("a.py", b"mine\n")
        path.chmod(0o4755)
        info = path.stat()
        sid = self.save("a.py")
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        tool = load_tool()
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        def like_the_kernel(target, uid, gid) -> None:
            os.chmod(target, os.stat(target).st_mode & 0o777)  # chown clears setuid

        with mock.patch.object(os, "geteuid", return_value=0), \
             mock.patch.object(os, "chown", side_effect=like_the_kernel) as chown:
            tool.restore(self.root, store.parent, sid, False)
        self.assertEqual(chown.call_args.args[1:], (info.st_uid, info.st_gid))
        self.assertEqual(path.stat().st_mode & 0o7777, 0o4755)

        path.write_bytes(b"swarm\n")
        path.chmod(0o4755)
        with mock.patch.object(os, "geteuid", return_value=0), \
             mock.patch.object(os, "chown", side_effect=PermissionError):
            tool.restore(self.root, store.parent, sid, True)
        self.assertEqual(path.read_bytes(), b"mine\n")  # root may not set owners: still undone

    @unittest.skipUnless(hasattr(os, "chown"), "POSIX ownership")
    def test_undo_keeps_a_shared_group_without_being_root(self) -> None:
        path = self.write("a.py", b"mine\n")
        info = path.stat()
        sid = self.save("a.py")
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        tool = load_tool()
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        with mock.patch.object(os, "geteuid", return_value=1000), mock.patch.object(os, "chown") as chown:
            tool.restore(self.root, store.parent, sid, False)
        self.assertEqual(chown.call_args.args[1:], (info.st_uid, info.st_gid))

    @unittest.skipUnless(hasattr(os, "chown"), "POSIX ownership")
    def test_setuid_is_not_given_to_a_different_owner(self) -> None:
        path = self.write("run.sh", b"mine\n")
        path.chmod(0o4755)
        sid = self.save("run.sh")
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        tool = load_tool()
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        record = json.loads((store / "record.json").read_text())
        record["files"][0]["owner"][0] += 1  # saved as someone else's file
        (store / "record.json").write_text(json.dumps(record))
        with mock.patch.object(os, "chown", side_effect=PermissionError):
            tool.restore(self.root, store.parent, sid, True)
        self.assertEqual(path.read_bytes(), b"mine\n")
        self.assertEqual(path.stat().st_mode & 0o7777, 0o755)

    @unittest.skipUnless(hasattr(os, "chown"), "POSIX ownership")
    def test_undo_finishes_when_the_mode_cannot_be_set_after_the_owner(self) -> None:
        path = self.write("a.py", b"mine\n")
        sid = self.save("a.py")
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        tool = load_tool()
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        real, given = os.chmod, []

        def not_after_giving_it_away(target, mode) -> None:
            if given:
                raise PermissionError("not the owner any more")
            real(target, mode)

        with mock.patch.object(os, "chown", side_effect=lambda *a: given.append(a)), \
             mock.patch.object(os, "chmod", side_effect=not_after_giving_it_away):
            tool.restore(self.root, store.parent, sid, False)
        self.assertEqual(path.read_bytes(), b"mine\n")

    def test_paths_are_relative_to_the_current_folder(self) -> None:
        path = self.write("pkg/a.py", b"mine\n")
        sid = self.run_tool("save", "a.py", cwd=self.root / "pkg").splitlines()[-1]
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid, cwd=self.root / "pkg")
        self.run_tool("restore", sid, cwd=self.root / "pkg")
        self.assertEqual(path.read_bytes(), b"mine\n")

    @unittest.skipIf(os.name == "nt", "symlinks need privileges")
    def test_project_reached_through_a_symlink(self) -> None:
        self.write("pkg/a.py", b"mine\n")
        alias = self.base / "alias"
        alias.symlink_to(self.root)
        self.save(str(alias / "pkg/a.py"))
        shortcut = self.base / "shortcut"
        shortcut.symlink_to(self.root / "pkg")
        self.save(str(shortcut / "a.py"))
        self.assertIn("outside", self.run_tool("save", str(shortcut / "../../x.py"), ok=False))

    @unittest.skipIf(os.name == "nt", "symlinks need privileges")
    def test_path_through_a_link_that_points_at_itself(self) -> None:
        loop = self.base / "loop"
        loop.symlink_to(loop)
        self.assertIn("outside", self.run_tool("save", str(loop / "a.py"), ok=False))

    @unittest.skipIf(os.name == "nt", "symlinks need privileges")
    def test_dot_dot_after_a_symlink(self) -> None:
        # The system follows the link first, so "link/../a.py" is pkg/a.py, not a.py.
        self.write("a.py", b"top\n")
        self.write("pkg/a.py", b"inner\n")
        self.write("pkg/sub/keep", b"")
        (self.root / "link").symlink_to(self.root / "pkg" / "sub")
        self.assertIn("symlink", self.run_tool("save", "link/../a.py", ok=False))
        self.save("pkg/../a.py")

    @unittest.skipIf(os.name == "nt", "symlinks need privileges")
    def test_planted_record_cannot_remove_an_unrelated_folder(self) -> None:
        # save only ever lists parents of the new file, so anything else is planted.
        sid = self.save("--new", "x.py")
        self.run_tool("seal", sid)
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        record = json.loads((store / "record.json").read_text())
        record["files"][0]["new_dirs"] = ["link/deep"]
        (store / "record.json").write_text(json.dumps(record))
        (self.base / "elsewhere" / "deep").mkdir(parents=True)
        (self.root / "link").symlink_to(self.base / "elsewhere")
        self.assertIn("not a project file", self.run_tool("restore", sid, "--force", ok=False))
        self.assertTrue((self.base / "elsewhere" / "deep").is_dir())

    def test_project_path_typed_with_other_capitals(self) -> None:
        self.write("a.py", b"mine\n")
        shouted = self.base / "PROJECT"
        if not shouted.exists():
            self.skipTest("this disk tells capitals apart")
        self.save(str(shouted / "a.py"))

    def test_output_that_the_terminal_cannot_encode(self) -> None:
        root = self.root / "caf\u00e9"
        root.mkdir()
        self.root = root
        self.git("init", "-q")
        path = self.write("a.py", b"mine\n")
        with mock.patch.dict(GIT_ENV, PYTHONIOENCODING="ascii"):
            sid = self.save("a.py")
            path.write_bytes(b"swarm\n")
            self.run_tool("seal", sid)
            self.run_tool("restore", sid)
        self.assertEqual(path.read_bytes(), b"mine\n")

    def test_snapshots_do_not_show_in_git_status(self) -> None:
        self.commit("a.py", b"base\n")
        self.save("a.py")
        self.assertEqual(self.git("status", "--porcelain"), "")


class RefusalTests(SnapshotCase):
    def test_name_that_matches_no_file(self) -> None:
        # `git diff --name-only` prints paths from the top of the repo. Run from a
        # subfolder they match nothing, and undo would have nothing to restore.
        path = self.write("pkg/a.py", b"mine\n")
        message = self.run_tool("save", "pkg/a.py", cwd=path.parent, ok=False)
        self.assertIn("no such file", message)
        for name in ("typo.py", "pkg/*.py", "pkg/a.py:4"):
            self.assertIn("no such file", self.run_tool("save", name, ok=False))
        self.run_tool("save", ok=False)

    def test_new_file_must_not_exist_yet(self) -> None:
        self.write("a.py", b"mine\n")
        self.assertIn("already exists", self.run_tool("save", "--new", "a.py", ok=False))

    @unittest.skipIf(os.name == "nt" or os.access("/", os.W_OK), "needs an unreadable folder")
    def test_unreadable_folder_is_not_taken_as_missing(self) -> None:
        folder = self.write("pkg/a.py", b"mine\n").parent
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o755)
        self.run_tool("save", "pkg/a.py", ok=False)
        self.run_tool("save", "--new", "pkg/a.py", ok=False)

    def test_later_user_edit_blocks_the_whole_restore(self) -> None:
        a, b = self.write("a.py", b"a\n"), self.write("b.py", b"b\n")
        sid = self.save("a.py", "b.py")
        a.write_bytes(b"swarm a\n")
        b.write_bytes(b"swarm b\n")
        self.run_tool("seal", sid)
        b.write_bytes(b"user after swarm\n")
        self.assertIn("b.py", self.run_tool("restore", sid, ok=False))
        self.assertEqual(a.read_bytes(), b"swarm a\n")
        self.assertEqual(b.read_bytes(), b"user after swarm\n")

    def test_interrupted_run_needs_force_and_keeps_a_copy(self) -> None:
        path = self.write("a.py", b"mine\n")
        sid = self.save("a.py")
        path.write_bytes(b"half finished\n")
        message = self.run_tool("restore", sid, ok=False)
        self.assertIn("not sealed", message)
        self.assertIn("ask before using --force", message)
        self.assertEqual(path.read_bytes(), b"half finished\n")
        out = self.run_tool("restore", sid, "--force")
        self.assertEqual(path.read_bytes(), b"mine\n")
        kept = Path(out.splitlines()[-1].split(": ", 1)[1])
        self.assertIn(b"half finished\n", [p.read_bytes() for p in kept.iterdir()])

    @unittest.skipIf(os.name == "nt" or os.access("/", os.W_OK), "needs a read-only folder")
    def test_restore_that_stops_part_way_says_so(self) -> None:
        first, second = self.write("a.py", b"a\n"), self.write("locked/b.py", b"b\n")
        sid = self.save("a.py", "locked/b.py")
        first.write_bytes(b"swarm\n")
        second.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        second.parent.chmod(0o555)
        self.addCleanup(second.parent.chmod, 0o755)
        message = self.run_tool("restore", sid, ok=False)
        self.assertIn("stopped part way: 1 of 2 files", message)
        self.assertIn("replaced-", message)
        second.parent.chmod(0o755)
        self.run_tool("restore", sid)
        self.assertEqual((first.read_bytes(), second.read_bytes()), (b"a\n", b"b\n"))

    @unittest.skipIf(os.name == "nt", "POSIX file modes")
    def test_permission_change_after_the_seal(self) -> None:
        path = self.write("run.sh", b"mine\n")
        path.chmod(0o644)
        sid = self.save("run.sh")
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        path.chmod(0o755)
        self.assertIn("run.sh", self.run_tool("restore", sid, ok=False))
        self.assertEqual(path.stat().st_mode & 0o777, 0o755)
        kept = Path(self.run_tool("restore", sid, "--force").split(": ", 1)[1])
        self.assertEqual((kept / "0").stat().st_mode & 0o777, 0o755)

    def test_one_file_listed_twice(self) -> None:
        # On a disk that ignores capitals, "a.py" and "A.py" are one file.
        path = self.write("a.py", b"mine\n")
        sid = self.save("a.py")
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        record = json.loads((store / "record.json").read_text())
        record["files"].append(record["files"][0])
        (store / "record.json").write_text(json.dumps(record))
        (store / "saved" / "1").write_bytes(b"mine\n")
        self.run_tool("restore", sid)
        self.assertEqual(path.read_bytes(), b"mine\n")

    def test_edit_that_lands_during_the_restore(self) -> None:
        path = self.write("a.py", b"mine\n")
        sid = self.save("a.py")
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        tool = load_tool()
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        original, checked = tool.write_atomic, tool.mode_of

        def editor_saves_after_the_copy(target: Path, data: bytes, mode: int) -> None:
            original(target, data, mode)
            if target.parent.name.startswith("replaced-"):
                path.write_bytes(b"saved by the user\n")

        with mock.patch.object(tool, "write_atomic", editor_saves_after_the_copy):
            with self.assertRaisesRegex(tool.Refused, "changed during the restore"):
                tool.restore(self.root, store.parent, sid, False)
        self.assertEqual(path.read_bytes(), b"saved by the user\n")
        path.write_bytes(b"swarm\n")

        def editor_saves_after_the_check(target: Path) -> int | None:
            mode = checked(target)
            path.write_bytes(b"saved by the user\n")
            return mode

        with mock.patch.object(tool, "mode_of", editor_saves_after_the_check):
            with self.assertRaisesRegex(tool.Refused, "changed during the restore"):
                tool.restore(self.root, store.parent, sid, False)
        self.assertEqual(path.read_bytes(), b"saved by the user\n")

    def test_file_that_vanishes_during_the_restore(self) -> None:
        path = self.write("a.py", b"mine\n")
        sid = self.save("a.py")
        self.run_tool("seal", sid)
        tool = load_tool()
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        real = Path.read_bytes
        reads = []

        def vanish_on_the_restore_read(target: Path) -> bytes:
            data = real(target)
            if target == path:
                reads.append(target)
                if len(reads) == 2:
                    path.unlink()
            return data

        with mock.patch.object(Path, "read_bytes", vanish_on_the_restore_read):
            with self.assertRaisesRegex(tool.Refused, "stopped part way"):
                tool.restore(self.root, store.parent, sid, False)

    def test_paths_outside_the_project(self) -> None:
        (self.base / "secret.txt").write_text("x")
        self.assertIn("outside", self.run_tool("save", "../secret.txt", ok=False))

    def test_git_internals_and_folders(self) -> None:
        (self.root / "pkg").mkdir()
        self.write("vendor/lib/.git/index", b"x")
        self.write("a.py", b"x")
        for name in (".git/config", ".GIT/config", "vendor/lib/.git/index"):
            self.assertIn("not a project file", self.run_tool("save", name, ok=False))
        self.run_tool("save", "config", cwd=self.root / ".git", ok=False)
        self.assertIn("not a regular file", self.run_tool("save", "pkg", ok=False))

    @unittest.skipIf(os.name == "nt", "symlinks need privileges")
    def test_symlinked_file_and_folder(self) -> None:
        (self.base / "real").mkdir()
        (self.base / "real/a.py").write_text("x")
        (self.root / "link").symlink_to(self.base / "real")
        (self.root / "a.py").symlink_to(self.base / "real/a.py")
        self.assertIn("symlink", self.run_tool("save", "a.py", ok=False))
        self.assertIn("symlink", self.run_tool("save", "link/a.py", ok=False))

    def test_hard_linked_file(self) -> None:
        # Restoring one name would leave the swarm's edit in the other.
        path = self.write("a.py", b"mine\n")
        os.link(path, self.root / "twin.py")
        self.assertIn("hard link", self.run_tool("save", "a.py", ok=False))

    @unittest.skipIf(os.name == "nt", "symlinks need privileges")
    def test_folder_swapped_for_symlink_before_restore(self) -> None:
        self.write("pkg/a.py", b"mine\n")
        sid = self.save("pkg/a.py")
        self.run_tool("seal", sid)
        (self.root / "pkg").rename(self.base / "elsewhere")
        (self.base / "elsewhere/a.py").write_bytes(b"other\n")
        (self.root / "pkg").symlink_to(self.base / "elsewhere")
        self.run_tool("restore", sid, "--force", ok=False)
        self.assertEqual((self.base / "elsewhere/a.py").read_bytes(), b"other\n")

    def test_damaged_snapshot(self) -> None:
        path = self.write("a.py", b"mine\n")
        sid = self.save("a.py")
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        (store / "saved" / "0").write_bytes(b"corrupt")
        self.assertIn("damaged", self.run_tool("restore", sid, ok=False))
        self.assertEqual(path.read_bytes(), b"swarm\n")

    def test_record_cut_short(self) -> None:
        path = self.write("a.py", b"mine\n")
        sid = self.save("a.py")
        record = Path(json.loads(self.run_tool("status", sid))["store"]) / "record.json"
        path.write_bytes(b"swarm\n")
        record.write_bytes(record.read_bytes()[:40])
        self.assertIn("record is damaged", self.run_tool("restore", sid, "--force", ok=False))
        self.assertEqual(path.read_bytes(), b"swarm\n")

    def test_planted_record_cannot_reach_outside_the_project_files(self) -> None:
        self.write("a.py", b"mine\n")
        sid = self.save("a.py")
        self.run_tool("seal", sid)
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        original = (store / "record.json").read_text()
        hook = self.root / ".git" / "hooks" / "planted"
        for name, target in (("../planted.py", self.base / "planted.py"),
                             (str(self.base / "absolute.py"), self.base / "absolute.py"),
                             (".git/hooks/planted", hook)):
            with self.subTest(name=name):
                record = json.loads(original)
                record["files"][0].update(path=name, after=None, after_mode=None)
                (store / "record.json").write_text(json.dumps(record))
                self.assertIn("not a project file", self.run_tool("restore", sid, ok=False))
                self.assertFalse(target.exists())
        record = json.loads(original)
        record["files"][0].update(before=None, new_dirs=["../project"])
        (store / "record.json").write_text(json.dumps(record))
        self.assertIn("not a project file", self.run_tool("restore", sid, "--force", ok=False))

    def test_id_cannot_point_at_another_folder(self) -> None:
        path = self.write("a.py", b"mine\n")
        sid = self.save("a.py")
        store = Path(json.loads(self.run_tool("status", sid))["store"])
        store.rename(self.base / "planted")
        planted = os.path.relpath(self.base / "planted", store.parent)
        path.write_bytes(b"current\n")
        self.assertIn("no snapshot", self.run_tool("restore", planted, "--force", ok=False))
        self.assertEqual(path.read_bytes(), b"current\n")

    def test_unknown_or_unsafe_id(self) -> None:
        for sid in ("nope", "../x", "/etc"):
            self.assertIn("no snapshot", self.run_tool("restore", sid, ok=False))


class NoGitTests(SnapshotCase):
    use_git = False

    def setUp(self) -> None:
        super().setUp()
        # The temp folder may itself sit inside someone's repository.
        ceiling = mock.patch.dict(GIT_ENV, GIT_CEILING_DIRECTORIES=str(self.base))
        ceiling.start()
        self.addCleanup(ceiling.stop)

    @unittest.skipIf(os.name == "nt", "symlinks need privileges")
    def test_snapshot_folder_must_not_be_a_symlink(self) -> None:
        self.write("a.py", b"mine\n")
        (self.base / "other").mkdir()
        (self.root / ".simplify-swarm").symlink_to(self.base / "other")
        self.assertIn("symlink", self.run_tool("save", "a.py", ok=False))
        self.assertEqual(list((self.base / "other").iterdir()), [])

    @unittest.skipIf(os.name == "nt", "symlinks need privileges")
    def test_planted_gitignore_link_is_replaced_not_followed(self) -> None:
        self.write("a.py", b"mine\n")
        notes = self.base / "notes.txt"
        notes.write_bytes(b"outside the project\n")
        (self.root / ".simplify-swarm").mkdir()
        (self.root / ".simplify-swarm/.gitignore").symlink_to(notes)
        self.save("a.py")
        self.assertEqual(notes.read_bytes(), b"outside the project\n")

    def test_works_without_git(self) -> None:
        path = self.write("a.py", b"mine\n")
        sid = self.save("a.py")
        path.write_bytes(b"swarm\n")
        self.run_tool("seal", sid)
        self.run_tool("restore", sid)
        self.assertEqual(path.read_bytes(), b"mine\n")


if __name__ == "__main__":
    unittest.main()
