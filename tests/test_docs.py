"""Safety rules that exist only as text. Losing one of these would break no other test."""

from __future__ import annotations

import unittest

from helpers import ROOT

AGENT_RULE = "Do not create, edit or delete any file, including build output."

SKIPPED_RULE = "List every file you skipped or only partly read in `not_checked`"

PROMISES = {
    "references/hygiene-agent.md": [AGENT_RULE, SKIPPED_RULE],
    "references/clarity-agent.md": [AGENT_RULE, SKIPPED_RULE],
    "references/correctness-agent.md": [AGENT_RULE, SKIPPED_RULE],
    "SKILL.md": [
        "**Save before you edit.**",
        "Please don't save these files while I edit or undo: an edit saved then can be lost.",
        "Never reset files with git.",
        "Agreement raises priority, never safety.",
        "Check that the workers wrote nothing",
        "Make the smallest change that fixes each finding",
        "give the reason or undo",
        "leave the edits uncommitted by default",
        "Just before each commit, check",
        'testgate.py before --state <outside>/tests.json -- "{project_test_command}"',
        "If `before` fails, apply nothing",
        "apply only edits the user picks by name",
        "Run every later check the same way.",
        "ask the user before going on to CAREFUL",
    ],
    "references/undo.md": [
        "Do not reach for `--force`",
        "Ask the user not to save these files while you edit",
        "tell them where the replaced versions are",
        "tell the user not to save files until it finishes",
        "move the file into a third folder",
        "do not apply changes",
    ],
    "README.md": [
        "**Do not save files while the swarm is editing or undoing.**",
        "Without Python the agent undoes by hand, and the gap can be several seconds.",
    ],
    "SECURITY.md": [
        "an edit saved while the swarm is still editing is undone",
        "can be several seconds when the undo is done by hand",
    ],
}


def flat(text: str) -> str:
    """Line wrapping does not matter; wording does."""
    return " ".join(text.split())


class PromiseTests(unittest.TestCase):
    def test_safety_sentences_are_still_there(self) -> None:
        for name, sentences in PROMISES.items():
            text = flat((ROOT / name).read_text(encoding="utf-8"))
            for sentence in sentences:
                with self.subTest(file=name, sentence=sentence):
                    self.assertIn(flat(sentence), text)


if __name__ == "__main__":
    unittest.main()
