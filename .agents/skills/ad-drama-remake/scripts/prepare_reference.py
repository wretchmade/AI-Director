"""Join a source reader's observations to REA shots and write the creative handoff."""

import argparse
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def prepare(breakdown, notes, start, end):
    selection = notes["selection"]
    require(notes["schema_version"] == 1, "unsupported creative_reference schema")
    require(selection["start_frame"] == start and selection["end_frame_exclusive"] == end,
            "reader selection differs from requested interval")
    fps = float(selection["fps"])
    require(fps > 0 and math.isclose(fps, float(breakdown["source"]["fps"]), abs_tol=0.00051),
            "reader fps differs from REA")
    shots = breakdown["shots"]
    require(0 <= start < end and shots and end <= max(s["end_frame"] for s in shots),
            "selection is outside REA footage")
    require(isinstance(notes["overview"], str) and notes["overview"].strip(), "missing overview")
    ids = set()
    frames = set()
    groups = {
        "characters": ("observable", "performance", "function"),
        "motifs": ("observable", "identity_basis", "popularity_status", "function"),
    }
    if "key_beats" in notes:
        groups["key_beats"] = ("trigger", "observable", "viewer_effect")
    for group, fields in groups.items():
        require(isinstance(notes[group], list), f"{group} must be a list")
        for item in notes[group]:
            key = item["id"]
            require(isinstance(key, str) and key.strip() and key not in ids, f"invalid or duplicate id {key}")
            ids.add(key)
            for field in fields:
                require(item.get(field), f"{key} lacks {field}")
            if group == "motifs":
                require("candidate_name" in item, f"{key} lacks candidate_name (null is valid)")
            evidence = item["evidence_frames"]
            require(isinstance(evidence, list) and evidence, f"{key} lacks evidence")
            if group == "key_beats":
                for field in fields:
                    require(isinstance(item[field], str) and item[field].strip(),
                            f"{key} needs text for {field}")
                require(len(evidence) >= 2 and all(type(f) is int for f in evidence)
                        and evidence == sorted(set(evidence)),
                        f"{key}: give distinct ordered frames for the trigger and response")
            for frame in evidence:
                require(type(frame) is int and start <= frame < end, f"{key}: frame {frame} outside selection")
                frames.add(frame)
    index = {}
    for frame in sorted(frames):
        matches = [s["id"] for s in shots if s["start_frame"] <= frame < s["end_frame"]]
        require(len(matches) == 1, f"frame {frame} maps to {len(matches)} shots")
        index[str(frame)] = {"shot_id": matches[0], "seconds": round(frame / fps, 3)}
    return {**notes, "evidence_index": index}


def check_visual_choices(motifs, choices):
    remaining = {item["id"] for item in motifs}
    require(isinstance(choices, list), "visual_choices must be a list")
    for item in choices:
        key = item["motif_id"]
        require(key in remaining, f"unknown or duplicate motif {key}")
        remaining.remove(key)
        require(item["mode"] in ("identity", "invention", "function", "locked", "omit"),
                f"{key}: unknown visual mode")
        for field in ("preserve", "chosen", "payoff"):
            require(isinstance(item.get(field), str) and item[field].strip(), f"{key}: missing {field}")
        if item["mode"] == "invention":
            options = item.get("candidates")
            require(isinstance(options, list) and all(isinstance(o, str) and o.strip() for o in options)
                    and len({o.strip() for o in options}) >= 3 and item["chosen"] in options,
                    f"{key}: choose one of at least three distinct options")
    require(not remaining, f"missing visual decisions for {sorted(remaining)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("breakdown", type=Path)
    parser.add_argument("observations", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--adaptation", type=Path, help="optional director decisions for the writer")
    parser.add_argument("--require-visual-choices", action="store_true")
    parser.add_argument("--frames", nargs=2, required=True, type=int, metavar=("START", "END_EXCLUSIVE"))
    args = parser.parse_args()
    if args.require_visual_choices and not args.adaptation:
        parser.error("--require-visual-choices requires --adaptation")
    try:
        inputs = [args.breakdown, args.observations]
        if args.adaptation:
            inputs.append(args.adaptation)
        if args.output.resolve() in {path.resolve() for path in inputs}:
            raise ValueError("write to a separate handoff path")
        raw = args.breakdown.read_bytes()
        observations = args.observations.read_bytes()
        result = prepare(json.loads(raw), json.loads(observations), *args.frames)
        result["input_hashes"] = {
            "breakdown_sha256": hashlib.sha256(raw).hexdigest(),
            "observations_sha256": hashlib.sha256(observations).hexdigest(),
        }
        if args.adaptation:
            raw_brief = args.adaptation.read_bytes()
            brief = json.loads(raw_brief)
            if args.require_visual_choices or "visual_choices" in brief:
                check_visual_choices(result["motifs"], brief["visual_choices"])
            beats = {item["id"] for item in result.get("key_beats", [])}
            known = beats | {item["id"] for group in ("characters", "motifs") for item in result[group]}
            uncovered = beats.copy()
            for decision in brief["decisions"]:
                refs = decision["source_ids"]
                require(isinstance(refs, list) and refs and all(ref in known for ref in refs),
                        "adaptation refers to an unknown or missing source id")
                uncovered.difference_update(refs)
                for field in ("preserve", "translation", "acceptance"):
                    require(isinstance(decision.get(field), str) and decision[field].strip(),
                            f"adaptation decision lacks {field}")
            require(isinstance(brief["decisions"], list) and brief["decisions"], "empty adaptation decisions")
            require(not uncovered, f"missing adaptation decisions for beats: {sorted(uncovered)}")
            if "closing_line" in brief:
                line = brief["closing_line"]
                require(isinstance(line, str) and line.strip(), "empty closing_line")
            result["adaptation"] = brief
            result["input_hashes"]["adaptation_sha256"] = hashlib.sha256(raw_brief).hexdigest()
        output = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as f:
            tmp = Path(f.name)
        try:
            tmp.write_text(output + "\n", encoding="utf-8")
            os.replace(tmp, args.output)
        finally:
            tmp.unlink(missing_ok=True)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Cannot prepare reference: {exc}\n")


if __name__ == "__main__":
    main()
