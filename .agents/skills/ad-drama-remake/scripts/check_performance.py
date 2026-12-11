"""Validate planned performance continuity against the actual H3 unit before sending."""
import re


def check_unit(plan, unit, prompt, images):
    def require(ok, message):
        if not ok:
            raise ValueError(message)

    windows = re.findall(r"(?m)^\[([^\]\n]+)\]\s*([^\n]*)", prompt.split("detailed_description:")[-1])
    blocked = set(plan.get("exclude", {}).get(str(unit), [])) & set(images)
    require(not blocked, f"unit {unit}: conflicting references {sorted(blocked)}")
    previous = {}
    checked = 0
    for row in plan["shots"]:
        for field in ("window", "actor", "entry", "exit", "cue", "image"):
            require(isinstance(row.get(field), str) and row[field].strip(), f"missing {field}")
        actor, start, end = row["actor"], row["entry"], row["exit"]
        require(actor not in previous or previous[actor] == start, f"{actor}: discontinuous entry at {row['window']}")
        if start != end:
            require(isinstance(row.get("trigger"), str) and row["trigger"].strip(),
                    f"{actor}: missing trigger at {row['window']}")
        previous[actor] = end
        if row["unit"] != unit:
            continue
        matches = [line for window, line in windows if window == row["window"]]
        require(len(matches) == 1 and row["cue"] in matches[0], f"{actor}: missing cue at {row['window']}")
        image = row["image"]
        require(image in images and f"<Picture {images.index(image)+1}>" in matches[0],
                f"{actor}: wrong picture at {row['window']}")
        checked += 1
    require(checked, f"no performance planned for unit {unit}")
    return checked
