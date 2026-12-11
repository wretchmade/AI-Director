"""AI Director v1. No default paid action. JSON results on stdout."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.error
from pathlib import Path

from pipeline import core, h3, media


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    for name in ("analyze", "handoff", "check", "preflight", "submit", "poll", "assemble"):
        cmd = sub.add_parser(name)
        cmd.add_argument("job", type=Path)
        if name == "analyze":
            cmd.add_argument("source", type=Path)
            cmd.add_argument("--no-ocr", action="store_true")
        if name in ("preflight", "submit", "poll"):
            cmd.add_argument("unit", type=int)
        if name == "submit":
            cmd.add_argument("--approve", required=True, help="exact preflight fingerprint after authorization")
        if name == "poll":
            cmd.add_argument("--wait", type=int, default=0, help="bounded polling in seconds")
        if name == "assemble":
            cmd.add_argument("--external", action="store_true", help="explicitly use local takes without H3 receipts")
    cmd = sub.add_parser("inspect")
    cmd.add_argument("source", type=Path)
    cmd.add_argument("output", type=Path)
    cmd.add_argument("--asr", help="local faster-whisper model directory or model name")
    args = ap.parse_args()
    action = args.command
    if action == "doctor":
        return {"python": sys.version.split()[0], "tools": {k: bool(shutil.which(k))
                for k in ("ffmpeg", "ffprobe", "rea-video", "codex")}}
    if action == "inspect":
        return media.inspect_video(args.source, args.output, args.asr)
    job = args.job.resolve()
    if action == "analyze":
        return media.analyze(job, args.source, args.no_ocr)
    if action == "handoff":
        data = core.handoff(job, core.validate_plan(core.read(job / "plan.json")))
        core.save(job / "handoff.json", data)
        return {"status": "handoff_ready", "beats": len(data["key_beats"])}
    if action == "check":
        return core.report(job)
    if action == "assemble":
        return media.assemble(job, args.external)
    core.require(args.unit > 0, "unit starts at 1")
    if action == "preflight":
        return h3.package(job, args.unit)[0]
    if action == "submit":
        return h3.submit(job, args.unit, args.approve)
    return h3.poll(job, args.unit, args.wait)


if __name__ == "__main__":
    try:
        result = main()
    except Exception as exc:
        # Never echo a signed URL, body or bearer token.
        if isinstance(exc, urllib.error.HTTPError):
            msg = f"provider HTTP {exc.code}"
        elif isinstance(exc, (ValueError, KeyError, FileNotFoundError, FileExistsError)):
            msg = str(exc)[:450]
        else:
            msg = "check job files and local tools; reconcile reserved slots before any further action"
        print(json.dumps(dict(status="error", error=type(exc).__name__, message=msg),
                         ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))

