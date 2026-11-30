"""The plugin draws every poll through the pilot switch.

`sgpo_final_input::drawn` decides what one poll shows: the pad as polled, or the game's final word
while the CPU pilot drives Player 1. These tests read the plugin's source to make sure nothing goes
around that function and nothing remembers the pilot's answer between polls.
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"


def function_body(text: str, signature: str) -> str:
    """The text of the function that starts with `signature`, up to its closing brace at column 0."""
    start = text.index(signature)
    end = text.index("\n}\n", start)
    return text[start:end]


class PilotSwitch(unittest.TestCase):
    def test_every_poll_goes_through_the_pilot_switch(self):
        text = (SRC / "final_input.rs").read_text(encoding="utf-8")
        apply = function_body(text, "pub(crate) unsafe fn apply(")
        self.assertIn("drawn(", apply)
        self.assertIn("crate::pilot::answer()", apply)
        # Reading the game's word happens only inside the closure `drawn` may call.
        self.assertNotIn("read_local(", apply)
        self.assertNotIn("ENABLED", apply)

    def test_the_plugin_never_calls_display_itself(self):
        for path in sorted(SRC.rglob("*.rs")):
            text = path.read_text(encoding="utf-8")
            if path.name == "final_input.rs":
                # `read_player` builds the view for `drawn`'s closure; that is its only caller.
                self.assertEqual(text.count("display("), 1, path)
                self.assertIn("display(", function_body(text, "unsafe fn read_player("))
            else:
                self.assertNotIn("sgpo_final_input::display", text, path)

    def test_the_pilot_is_asked_on_every_poll_and_nothing_is_remembered(self):
        text = (SRC / "pilot.rs").read_text(encoding="utf-8")
        self.assertIn('c"ssbu_cpu_pilot_state_v1"', text)
        statics = re.findall(r"^static (\w+):", text, re.M)
        # Only the export's address and the countdown to the next lookup outlive a poll.
        self.assertEqual(sorted(statics), ["PILOT_LOOKUP_WAIT", "PILOT_STATE_FN"])
        answer = function_body(text, "pub(crate) unsafe fn answer(")
        self.assertIn("state_fn(&mut state)", answer)
        for word in ("Mutex", "RwLock", "OnceLock", "Instant", "Box", "Vec", "String", "format!"):
            self.assertNotIn(word, text, word)


if __name__ == "__main__":
    unittest.main()
