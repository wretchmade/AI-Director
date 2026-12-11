"""Build a local, dependency-free side-by-side viewer for a finished job."""
import html
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.core import probe, read, require


def build(job):
    plan = read(job / "plan.json")
    beats = read(job / "beats.json")
    require(isinstance(beats, list) and beats, "no beats")
    durations = [float(probe(p)["format"]["duration"]) for p in
                 (job / "source.mp4", job / "out/film.mp4")]
    for row in beats:
        require(len(row) == 6 and all(isinstance(s, str) for s in row[:2]), "bad beat")
        for n, i in enumerate((2, 4)):
            a, b = row[i:i+2]
            require(math.isfinite(a) and 0 <= a < b <= durations[n]+.01, "invalid beat range")
    payload = json.dumps(beats, ensure_ascii=True, allow_nan=False).replace("<", r"\u003c")
    template = (ROOT / "pipeline/compare.html").read_text("utf-8")
    page = template.replace("@@META@@", f"{durations[1]:.2f} 秒").replace(
        "@@TITLE@@", html.escape(plan["title"])).replace("@@BEATS@@", payload)
    (job / "compare.html").write_text(page, "utf-8")


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve())
