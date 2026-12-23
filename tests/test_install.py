"""The Hermes Skills Hub refuses a skill whose SKILL.md names a folder as if it were a file."""

from __future__ import annotations

import re
import unittest

from helpers import ROOT

# The pattern Hermes uses to pick support files out of SKILL.md.
LINK = re.compile(
    r"(?:\]\(|`|(?:^|[\s\"']))((?:references|templates|scripts|assets|examples)/[^\s)`\"'<>]+)", re.M)


class HubInstallTests(unittest.TestCase):
    def test_every_path_in_skill_md_is_a_file(self) -> None:
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for found in LINK.findall(text):
            path = found.rstrip(".,;:").split("#")[0].split("?")[0].rstrip("/")
            if any(c in path for c in "*[]") or not path[-1:].isalnum():
                continue
            with self.subTest(path=found):
                self.assertTrue((ROOT / path).is_file(), f"{found!r} is not a file")


if __name__ == "__main__":
    unittest.main()
