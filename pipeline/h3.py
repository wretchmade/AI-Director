"""One shot per slot. Only submit() can issue a paid POST."""
import base64
import ipaddress
import json
import os
import re
import socket
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .core import KINDS, check, digest, fingerprint, probe, read, require, save, validate_plan

API = "https://tokenhub.tencentmaas.com/v1/wand/minimax-video-v2/"
MB = 1024 * 1024
MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
        ".mp4": "video/mp4", ".wav": "audio/wav"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(endpoint, key, body=None):
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(API + endpoint, data=body, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with opener.open(req, timeout=120) as response:
        return json.load(response)


def package(job, unit):
    plan, data, records = check(job)
    require(1 <= unit <= len(records), "invalid unit")
    record = records[unit - 1]
    content = [{"type": "text", "text": record["prompt"]}]
    duration = {"Audio": 0.0, "Video": 0.0}
    refs = []
    total = 0
    base = job / "assets"
    require(base.resolve() == job.resolve() / "assets", "asset directory symlink")
    for name in record["media"]:
        path = base / name
        require(path.resolve().parent == base.resolve() and not path.is_symlink(), "asset symlink")
        ext = path.suffix.lower()
        label = KINDS[ext]
        size = path.stat().st_size
        total += size
        require(0 < size < (30 if label == "Picture" else 15) * MB and total < 48 * MB,
                f"unit {unit}: invalid asset size")
        info = probe(path)
        streams = info["streams"]
        stream = next((s for s in streams if s["codec_type"] ==
                       ("audio" if label == "Audio" else "video")), None)
        require(stream is not None, f"wrong media type for {name}")
        if label == "Picture":
            w, h = stream["width"], stream["height"]
            require(stream["codec_name"] == ("png" if ext == ".png" else "mjpeg")
                    and min(w, h) >= 256 and max(w, h) <= 5760 and .4 <= w/h <= 2.5, "bad image")
        else:
            seconds = float(info["format"]["duration"])
            require(2 <= seconds <= 15, f"{name}: reference must be 2–15 seconds")
            duration[label] += seconds
        raw = path.read_bytes()
        refs.append({"name": name, "sha256": digest(raw)})
        kind = MIME[ext].split("/")[0]
        field = kind + "_url"
        url = "data:" + MIME[ext] + ";base64," + base64.b64encode(raw).decode("ascii")
        content.append({"type": field, field: {"url": url}, "role": "reference_" + kind})
    require(max(duration.values()) <= 15, "audio or video total exceeds 15 seconds")
    body = {name: plan[name] for name in ("model", "resolution", "ratio")}
    body.update(duration=plan["seconds"][unit - 1], content=content)
    payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
    require(len(payload) < 64 * MB, "request over 64 MiB")
    signature = {"unit": unit, "plan_sha256": fingerprint(plan), "inputs": data["input_hashes"],
                 "request_sha256": digest(payload), "refs": refs, "seconds": body["duration"],
                 "resolution": plan["resolution"], "model": plan["model"]}
    return {**signature, "approval": fingerprint(signature)}, payload


def receipt(job, unit):
    return job / ".state" / f"{unit}.json"


def submit(job, unit, approval):
    meta, payload = package(job, unit)
    require(meta["approval"] == approval, "approval does not match exact plan, prompt and assets")
    plan = validate_plan(read(job / "plan.json"))
    require(fingerprint(plan) == meta["plan_sha256"], "plan changed")
    key = os.environ.get("TOKENHUB_API_KEY")
    require(key, "missing TOKENHUB_API_KEY")
    path = receipt(job, unit)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.parent / "plan.sha256"
    try:
        with lock.open("x", encoding="ascii") as f:
            f.write(meta["plan_sha256"])
    except FileExistsError:
        require(lock.read_text("ascii") == meta["plan_sha256"], "plan locked, use a new approved job")
    for dep in plan["dependencies"][unit-1]:
        earlier = read(receipt(job, dep))
        require(earlier["status"] == "succeeded" and (job / "takes" / f"{dep}.mp4").is_file(),
                f"missing successful dependency {dep}")
    require(not (job / "takes" / f"{unit}.mp4").exists(), "take already exists")
    # Exclusive creation precedes the network call. A timeout remains reserved.
    with path.open("x", encoding="utf-8") as f:
        json.dump({**meta, "status": "unknown"}, f)
        f.flush()
        os.fsync(f.fileno())
    reply = request("generation", key, payload)
    task_id = reply.get("task_id") or (reply.get("task") or {}).get("id") or reply.get("id")
    require(task_id, "POST uncertain, reconcile with provider, never resubmit")
    save(path, {**meta, "id": str(task_id), "status": "submitted"})
    return {"status": "submitted", "unit": unit}


def download(url, target):
    parts = urllib.parse.urlsplit(url)
    require(parts.scheme == "https" and parts.hostname and not parts.username
            and not parts.password and parts.port in (None, 443), "invalid media URL")
    hosts = {h.strip().lower() for h in os.getenv("DIRECTOR_MEDIA_HOSTS", "").split(",") if h.strip()}
    require(parts.hostname in hosts, "verify and allow CDN host via DIRECTOR_MEDIA_HOSTS: " + parts.hostname)
    for row in socket.getaddrinfo(parts.hostname, 443):
        require(ipaddress.ip_address(row[4][0]).is_global, "nonpublic media address")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".part")
    opener = urllib.request.build_opener(NoRedirect)
    with opener.open(url, timeout=120) as response, temp.open("wb") as f:
        while chunk := response.read(MB):
            require(f.tell() + len(chunk) <= 256 * MB, "download over 256 MiB")
            f.write(chunk)
    require(any(s["codec_type"] == "video" for s in probe(temp)["streams"]), "invalid take")
    os.replace(temp, target)


def poll(job, unit, wait=0):
    path = receipt(job, unit)
    state = read(path)
    require(state.get("id") and re.fullmatch(r"[A-Za-z0-9_-]+", state["id"]),
            "uncertain task: reconcile in provider console, never resubmit")
    target = job / "takes" / f"{unit}.mp4"
    deadline = time.monotonic() + wait
    while True:
        if state["status"] == "succeeded" and target.exists():
            require(digest(target.read_bytes()) == state["video_sha256"], "take has changed")
            break
        if state["status"] in {"failed", "error", "expired", "cancelled", "canceled"}:
            break
        task = request("tasks/" + state["id"], os.environ["TOKENHUB_API_KEY"])["task"]
        status = task["status"]
        if status == "succeeded":
            download(task["content"]["url"], target)
            state["video_sha256"] = digest(target.read_bytes())
        state["status"] = status
        save(path, state)
        if status not in {"running", "submitted", "processing", "pending", "queued"}:
            break
        if time.monotonic() + 15 > deadline:
            break
        time.sleep(15)
    return {"unit": unit, "status": state["status"]}

