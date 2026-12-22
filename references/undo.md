# Undoing the Swarm's Edits

The swarm usually runs on uncommitted work. Undo must remove the swarm's edits
and nothing else, so never undo with a git command that resets files to the last
commit or to the index: that deletes the user's own unstaged changes too.

## With the snapshot tool

`scripts/snapshot.py` ships with this skill. Run it from inside the project,
using the skill's own path. It needs Python 3.10 or newer and nothing else.

1. **Before editing**, list every file the edits will touch, including every call
   site of a rename. Name each file you will create with `--new`:
   `python3 <skill-dir>/scripts/snapshot.py save FILE [FILE ...] [--new FILE]`
   Keep the ID it prints. Paths are read from the current folder, but
   `git diff --name-only` prints them from the top of the repository, so run both
   from there. If `save` refuses, fix the list; do not edit without a snapshot.
2. **Straight after editing**, before running tests: `snapshot.py seal ID`
3. **If a check fails:** `snapshot.py restore ID`

Without git, run every command from the same folder: that is where the snapshots are.

Take one snapshot for the SAFE tier and a new one for each CAREFUL change. If you
apply several, undo the newest first.

If a formatter or test run rewrites files, or the user edits one, after the seal,
restore refuses and names the file. Do not reach for `--force`: show the user the
file and ask. The same applies when a run was interrupted before the seal.
Whatever a restore replaces is kept, and the command prints where.

The tool cannot tell an edit the user saves before the seal from your own, so a restore
undoes both. Ask the user not to save these files while you edit, and after any restore
tell them where the replaced versions are.

Before a restore, tell the user not to save files until it finishes. A save that
lands between restore's last check of a file and its replacement is lost, with no
copy kept.

## Without Python

1. Before editing, make a new empty folder outside the project for this batch. Copy
   each file you will touch into it, keeping its path inside the project, so two
   files with the same name do not overwrite each other. Note which files did not
   exist yet.
2. Straight after editing, copy your edited versions into a second folder the same way.
3. To undo, ask the user not to save until you finish. Compare each file with your
   edited copy. If they differ, someone changed it after you: stop and ask the user.
   Otherwise, in a single command, move the file into a third folder and copy the saved
   version back. A file you created is only moved. A save made after your comparison
   is then in the third folder, so tell the user where that is.

If neither method is possible, do not apply changes. Report the findings instead.
