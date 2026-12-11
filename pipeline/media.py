"""FFmpeg stages. Only numeric, validated geometry enters the filter graph."""
import math
import os
import re
import subprocess as sp
from fractions import Fraction
from pathlib import Path

from .core import check, digest, probe, read, require, save
from .h3 import package, receipt


def analyze(job, source, no_ocr):
    require(source.is_file(), "missing local video")
    output = job / "rea"
    require(not output.exists() and not (job / "breakdown.json").exists(), "use a fresh job")
    job.mkdir(parents=True, exist_ok=True)
    args = ["rea-video", "decompose", str(source.resolve()), "-o", str(output),
            "--no-vlm", "--no-stems", "--no-speakers", "--no-asr"]
    with (job / "analysis.log").open("wb") as log:
        sp.run(args + (["--no-ocr"] if no_ocr else []), stdout=log, stderr=log, check=True)
    data = read(output / "breakdown.json")
    save(job / "breakdown.json", data)
    return {"shots": len(data["shots"]), "fps": data["source"]["fps"],
            "end": max(s["end_frame"] for s in data["shots"])}


def inspect_video(path, out, model=None):
    out.mkdir(parents=True, exist_ok=True)
    info = probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    duration = float(v.get("duration") or info["format"]["duration"])
    step = max(.4, duration / 60)
    rows = math.ceil(duration / step / 6) + 1
    # One sheet and the decoded exit frame. FFmpeg never receives text from captions here.
    sp.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vf",
            f"fps=1/{step},scale=176:-2,tile=6x{rows}", "-frames:v", "1", "-q:v", "2",
            str(out / "sheet.jpg")], check=True)
    sp.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-1", "-i", str(path),
            "-update", "1", "-q:v", "2", str(out / "exit.jpg")], check=True)
    result = {"duration": duration, "sample_step": step, "fps": v["avg_frame_rate"]}
    if model:
        from faster_whisper import WhisperModel
        engine = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=4)
        segments, _ = engine.transcribe(str(path), language="zh", beam_size=4,
                                        word_timestamps=True, condition_on_previous_text=False)
        result["asr"] = [{"start": float(s.start), "end": float(s.end), "text": s.text,
                          "words": [[float(w.start), float(w.end), w.word] for w in s.words]}
                         for s in segments]
    save(out / "review.json", result)
    return {"duration": duration, "transcribed": bool(model)}


def stamp(t):
    n = round(t * 100)
    return f"{n//360000}:{n//6000%60:02}:{n//100%60:02}.{n%100:02}"


def loudness(path):
    stats = sp.run(["ffmpeg", "-hide_banner", "-xerror", "-nostdin", "-i", str(path),
                    "-af", "ebur128=peak=true", "-f", "null", "-"], check=True,
                   capture_output=True).stderr
    level = float(re.findall(rb"I:\s+(-?\d+\.\d+) LUFS", stats)[-1])
    peak = float(re.findall(rb"Peak:\s+(-?\d+\.\d+) dBFS", stats)[-1])
    return level, peak


def assemble(job, external=False):
    job = job.resolve()
    plan, _, records = check(job)
    output = job / "out"
    output.mkdir(exist_ok=True)
    fps = plan["fps"]
    total = sum(plan["frames"])
    captions = Path(__file__).with_name("styles.ass").read_text("utf-8")
    if os.name != "nt":
        captions = captions.replace("Microsoft YaHei", "Noto Sans CJK SC")
    args, graph, mapping = [], [], []
    crops = read(job / "crop.json") if (job / "crop.json").exists() else {}
    require(set(crops) <= {str(row["unit"]) for row in records}, "unknown crop unit")
    for idx, count in enumerate(plan["frames"]):
        i = idx + 1
        raw = job / "takes" / f"{i}.mp4"
        sha = digest(raw.read_bytes())
        if not external:
            rec = read(receipt(job, i))
            require(rec["status"] == "succeeded" and rec["video_sha256"] == sha
                    and package(job, i)[0]["approval"] == rec["approval"],
                    f"unit {i}: snapshot or media mismatch")
        streams = probe(raw)["streams"]
        video = next(s for s in streams if s["codec_type"] == "video")
        audio = next(s for s in streams if s["codec_type"] == "audio")
        seconds = float(video["duration"])
        rate = seconds * fps / count
        tempo = float(audio["duration"]) * fps / count
        require(.5 <= tempo <= 2 and .5 <= rate <= 2, "take duration outside safe fitting range")
        level, _ = loudness(raw)
        gain = min(8, max(-8, -16 - level))
        mapping.append(dict(unit=i, seconds=seconds, frames=count, sha256=sha,
                            speed=rate, original_lufs=level, gain_db=gain))
        args.extend(["-i", str(raw)])
        src = f"[{idx}:v]"
        if str(i) in crops:
            values = crops[str(i)]
            require(len(values) == 6 and all(type(x) is int for x in values), "bad crop")
            start, end, x, y, w, h = values
            vw, vh = video["width"], video["height"]
            require(0 <= start < end <= int(video["nb_frames"]) and min(x,y) >= 0
                    and min(w,h) > 0 and x+w <= vw and y+h <= vh and w*vh == h*vw
                    and not any(k % 2 for k in (x,y,w,h)), "crop exceeds take or changes aspect")
            graph += [f"{src}split=2[bg{i}][fg{i}]",
                      f"[fg{i}]trim=start_frame={start}:end_frame={end},crop={w}:{h}:{x}:{y},"
                      f"scale={vw}:{vh}:flags=lanczos,setsar=1[cut{i}]",
                      f"[bg{i}][cut{i}]overlay=0:0:enable='between(n,{start},{end-1})':"
                      f"eof_action=pass:repeatlast=0[edit{i}]"]
            src = f"[edit{i}]"
        first = sum(plan["frames"][:idx])
        samples = round((first + count)*48000/fps) - round(first*48000/fps)
        graph += [f"{src}setpts=(PTS-STARTPTS)/{rate:.10f},fps={fps},"
                  f"tpad=stop_mode=clone:stop_duration=0.15,scale=768:1366:force_original_aspect_ratio=increase,"
                  f"crop=768:1366,setsar=1,format=yuv420p,trim=end_frame={count},setpts=PTS-STARTPTS[v{i}]",
                  f"[{idx}:a]asetpts=PTS-STARTPTS,atempo={tempo:.9f},aresample=48000,"
                  f"aformat=channel_layouts=stereo,volume={gain:.2f}dB,alimiter=limit=.94:level=0:latency=1,"
                  f"apad,atrim=end_sample={samples},asetpts=PTS-STARTPTS[a{i}]"]
        last = 0
        for start, end, text, style in read(job / "subtitles" / f"{i}.json"):
            require(0 <= last <= start < end <= seconds+.01 and style in ("Talk", "Hook")
                    and text.strip() and not re.search(r"[{}\\\r\n]", text), f"bad subtitle {i}")
            last = end
            a, b = [stamp(first/fps + t/rate) for t in (start,end)]
            captions += f"Dialogue: 0,{a},{b},{style},,0,0,0,,{text}\n"
    (output/"edit.ass").write_text(captions, "utf-8-sig")
    joined = "".join(f"[v{i}][a{i}]" for i in range(1,len(records)+1))
    graph += [f"{joined}concat=n={len(records)}:v=1:a=1[scenes][sound]",
              "[scenes]ass=edit.ass[video]", f"[sound]afade=t=out:st={total/fps-.04:.6f}:d=0.038[audio]"]
    target = output / "film.tmp.mp4"
    sp.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *args, "-filter_complex", ";".join(graph),
            "-map", "[video]", "-map", "[audio]", "-c:v", "libx264", "-crf", "16", "-preset", "fast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(target)],
           check=True, cwd=output)
    v, a = probe(target)["streams"][:2]
    require(int(v["nb_frames"]) == total and Fraction(v["avg_frame_rate"]) == fps
            and (v["width"], v["height"]) == (768,1366)
            and all(abs(float(s["duration"])-total/fps) < .003 for s in (v,a)), "delivery AV mismatch")
    lufs, peak = loudness(target)
    stats = dict(origin="external" if external else "verified_h3", frames=total, fps=fps,
                 seconds=total/fps, lufs=lufs, true_peak=peak, sha256=digest(target.read_bytes()), mapping=mapping)
    os.replace(target, output / "film.mp4")
    save(output / "delivery.json", stats)
    return stats

