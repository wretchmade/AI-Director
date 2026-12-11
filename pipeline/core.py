"""Offline contracts shared by the CLI, regression case and paid worker."""
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".agents/skills/ad-drama-remake/scripts"
sys.path.insert(0, str(SCRIPTS))
from check_h3_closing import check_closing
from check_performance import check_unit

SECTIONS = ["subject_definitions", "summary", "retention_analysis",
            "detailed_description", "overall_soundscape", "non_diegetic_music"]
KINDS = {".jpg": "Picture", ".jpeg": "Picture", ".png": "Picture",
         ".mp4": "Video", ".wav": "Audio"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             allow_nan=False, separators=(",", ":")).encode())


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        tmp = Path(file.name)
    try:
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", "utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def safe_name(name):
    require(isinstance(name, str) and name not in ("", ".", "..")
            and not re.search(r'[/\\:<>"|?*\x00-\x1f]', name)
            and name == name.strip(" .") and not Path(name).is_reserved(), "unsafe media name")
    return name


def validate_plan(plan):
    require(plan["version"] == 1 and plan["model"] == "minimax-video-h3"
            and plan["resolution"] == "768P" and plan["ratio"] == "9:16",
            "v1 only supports vertical MiniMax H3 768P")
    for key in ("start", "end", "fps", "max_units", "max_seconds", "rerolls"):
        require(type(plan[key]) is int, f"{key} must be an integer")
    require(0 < plan["fps"] <= 120 and 0 <= plan["start"] < plan["end"], "invalid timeline")
    seconds, frames = plan["seconds"], plan["frames"]
    require(isinstance(seconds, list) and isinstance(frames, list)
            and 0 < len(seconds) == len(frames) == len(plan["dependencies"]) <= plan["max_units"],
            "unit count exceeds cap or inconsistent arrays")
    require(all(type(x) is int and 4 <= x <= 15 for x in seconds)
            and sum(seconds) <= plan["max_seconds"] and plan["rerolls"] == 0, "invalid seconds or rerolls")
    require(all(type(x) is int and x > 0 for x in frames)
            and sum(frames) == plan["end"] - plan["start"], "frames do not match selection")
    require(plan["ending"] in ("spoken", "action"), "unknown ending")
    for i, deps in enumerate(plan["dependencies"], 1):
        require(isinstance(deps, list) and all(type(j) is int and 0 < j < i for j in deps),
                f"unit {i}: dependencies must refer to previous units")
    return plan


def handoff(job, plan):
    mode = plan.get("input", "video")
    require(mode in ("script", "video"), "unknown input mode")
    if mode == "script":
        story = (job / "story.md").read_bytes()
        brief = read(job / "adaptation.json")
        require(story.decode("utf-8-sig").strip() and plan["start"] == 0, "script needs story.md and start=0")
        decisions = brief["decisions"]
        require(isinstance(decisions, list) and decisions and all(
            isinstance(row.get(k), str) and row[k].strip() for row in decisions
            for k in ("preserve", "translation", "acceptance")), "incomplete script decisions")
        require(bool(brief.get("closing_line")) == (plan["ending"] == "spoken"), "closing_line mismatch")
        return {"schema_version": 1, "input": "script", "key_beats": [], "adaptation": brief,
                "input_hashes": {"story_sha256": digest(story), "adaptation_sha256": fingerprint(brief)}}
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp) / "handoff.json"
        args = [sys.executable, "-X", "utf8", "-B", str(SCRIPTS / "prepare_reference.py"),
                job / "breakdown.json", job / "observations.json", out,
                "--frames", str(plan["start"]), str(plan["end"]),
                "--adaptation", job / "adaptation.json", "--require-visual-choices"]
        result = subprocess.run(args, capture_output=True, encoding="utf-8")
        require(result.returncode == 0, result.stderr.strip()[:600])
        data = read(out)
    require(math.isclose(plan["fps"], data["selection"]["fps"]), "plan fps differs")
    require(isinstance(data.get("key_beats"), list), "new projects require key_beats")
    require(bool(data["adaptation"].get("closing_line")) == (plan["ending"] == "spoken"),
            "ending must agree with closing_line")
    return data


def check(job):
    plan = validate_plan(read(job / "plan.json"))
    data = handoff(job, plan)
    media = read(job / "media.json")
    acting = read(job / "performance.json")
    require(len(media) == len(plan["seconds"]), "media count mismatch")
    records, order = [], {}
    for i, names in enumerate(media, 1):
        require(isinstance(names, list) and len(names) <= 12
                and len({safe_name(n).casefold() for n in names}) == len(names),
                f"unit {i}: duplicate or too many assets")
        prompt = (job / "prompts" / f"{i}.txt").read_text("utf-8-sig").strip()
        require(len(prompt) < 7000 and re.findall(r"(?m)^([a-z_]+):\s*$", prompt) == SECTIONS,
                f"unit {i}: invalid H3 sections or length")
        kinds = [KINDS[Path(n).suffix.lower()] for n in names]
        for label, cap in (("Picture", 9), ("Audio", 3), ("Video", 3)):
            nums = set(map(int, re.findall(fr"<{label} (\d+)>", prompt)))
            require(kinds.count(label) <= cap and nums == set(range(1, kinds.count(label) + 1)),
                    f"unit {i}: {label} bindings differ from prompt")
        windows = re.findall(r"(?m)^\[([\d.]+[–-][\d.]+)\]", prompt)
        end = 0
        for window in windows:
            begin, stop = map(float, re.split("[–-]", window))
            require(begin == end and stop > begin, f"unit {i}: gap or overlap at {window}")
            end = stop
        require(end == plan["seconds"][i-1], f"unit {i}: prompt duration mismatch")
        for j, window in enumerate(windows):
            order[(i, window)] = (i, j)
        pictures = [n for n, k in zip(names, kinds) if k == "Picture"]
        cues = check_unit(acting, i, prompt, pictures)
        records.append(dict(unit=i, seconds=end, prompt=prompt, media=names, cues=cues))
    sequence = [order[(s["unit"], s["window"])] for s in acting["shots"]]
    require(sequence == sorted(sequence), "performance rows must follow screen order")
    if plan["ending"] == "spoken":
        check_closing(data, records[-1]["prompt"])
    return plan, data, records


def report(job):
    plan, data, records = check(job)
    return dict(status="plan_valid", media_checked=False, fps=plan["fps"], frames=sum(plan["frames"]),
                duration=sum(plan["frames"]) / plan["fps"], shots=(0 if data.get("input") == "script" else len(read(job / "breakdown.json")["shots"])),
                beats=len(data["key_beats"]), units=len(records), requested_seconds=sum(plan["seconds"]),
                acting_cues=sum(r["cues"] for r in records), plan_sha256=fingerprint(plan))


def probe(path):
    return json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                                               "-show_format", "-of", "json", str(path)]))
