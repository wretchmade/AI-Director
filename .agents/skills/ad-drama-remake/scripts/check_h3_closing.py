"""Check a locked final spoken line in the actual last drama unit, before gameplay."""

import argparse
import json
import re
import unicodedata
from pathlib import Path


def spoken_text(text):
    text = unicodedata.normalize("NFKC", text)
    return "".join(c for c in text if not c.isspace() and not unicodedata.category(c).startswith("P"))


def check_closing(handoff, prompt):
    line = handoff["adaptation"]["closing_line"]
    if not isinstance(line, str) or not spoken_text(line):
        raise ValueError("a locked spoken closing_line is required")
    dialogue = re.findall(r"<d>\s*(?:\[[^\]]+\]\s*)?([^<]+)</d>", prompt)
    if not dialogue or not spoken_text("".join(dialogue)).endswith(spoken_text(line)):
        raise ValueError(f"last drama unit does not end its spoken dialogue with {line!r}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("handoff", type=Path)
    parser.add_argument("last_drama_prompt", type=Path)
    args = parser.parse_args()
    try:
        check_closing(json.loads(args.handoff.read_bytes()),
                      args.last_drama_prompt.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Cannot verify H3 closing dialogue: {exc}\n")
    print("Closing dialogue verified in final drama prompt.")
