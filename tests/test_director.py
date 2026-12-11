import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from pipeline import core, h3, media
from tools.codex_stage import verify
from tools.compare import build


class DirectorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.job = Path(temp.name).resolve() / "job with spaces"
        shutil.copytree(core.ROOT / "examples/cloud-inn", self.job)

    def change(self, name, edit):
        path = self.job / (name+".json")
        value = core.read(path)
        edit(value)
        core.save(path, value)

    def reject(self):
        with self.assertRaises((ValueError, KeyError)):
            core.check(self.job)

    def test_replay(self):
        r = core.report(self.job)
        self.assertEqual([r[k] for k in ("shots","beats","units","requested_seconds","frames","acting_cues")],
                         [17,8,4,54,1286,22])
        self.assertFalse(r["media_checked"])

    def test_script_entry_without_footage(self):
        self.change("plan", lambda v:v.update(input="script"))
        for item in ("observations.json","breakdown.json"):
            (self.job/item).unlink()
        self.assertEqual(core.report(self.job)["shots"],0)

    def test_frame_outside(self):
        self.change("observations", lambda v:v["key_beats"][0]["evidence_frames"].append(1286))
        self.reject()

    def test_missing_beat(self):
        self.change("adaptation",lambda v:v["decisions"].pop())
        self.reject()

    def test_same_prop_three_times(self):
        self.change("adaptation",lambda v:v["visual_choices"][1].update(candidates=["X"]*3))
        self.reject()

    def test_closing_lost(self):
        path = self.job/"prompts/4.txt"
        path.write_text(path.read_text("utf-8").replace("开阵！","出发！"),"utf-8")
        self.reject()

    def test_bad_reference(self):
        self.change("media",lambda v:v[0].reverse())
        self.reject()

    def test_expression_reset(self):
        self.change("performance",lambda v:v["shots"][-1].update(entry="迎宾"))
        self.reject()

    def test_missing_trigger(self):
        self.change("performance",lambda v:v["shots"][0].update(trigger=""))
        self.reject()

    def test_blocked_picture(self):
        self.change("performance",lambda v:v["exclude"]["1"].append("托钟.jpg"))
        self.reject()

    def test_budget(self):
        self.change("plan",lambda v:v.update(max_seconds=53))
        self.reject()

    def test_duration(self):
        self.change("plan",lambda v:v.update(frames=[332,285,358,312]))
        self.reject()

    def test_path(self):
        self.change("media",lambda v:v[0].__setitem__(0,"../托钟.jpg"))
        self.reject()

    def test_bridge(self):
        result = dict(status="ready", stage="read", issues=[], summary="ok", next_action="adapt",
                      artifacts=["observations.json"])
        self.assertEqual(result, verify(result,"read",self.job))
        for path in ["../secret.json",str(self.job/"observations.json"),"missing.json"]:
            with self.assertRaises(ValueError):
                verify(dict(result, artifacts=[path]),"read",self.job)

    @patch.dict(os.environ, TOKENHUB_API_KEY="dummy")
    @patch("pipeline.h3.request")
    @patch("pipeline.h3.package")
    def test_post_timeout_never_resubmits(self, package, request):
        request.side_effect = TimeoutError()
        package.return_value = ({"approval":"ok","plan_sha256":core.fingerprint(
            core.read(self.job/"plan.json"))},b"test")
        with self.assertRaises(ValueError):
            h3.submit(self.job,1,"wrong")
        with self.assertRaises(TimeoutError):
            h3.submit(self.job,1,"ok")
        with self.assertRaises(FileExistsError):
            h3.submit(self.job,1,"ok")
        self.assertEqual(request.call_count,1)
        self.assertEqual(core.read(h3.receipt(self.job,1))["status"],"unknown")

    @patch.dict(os.environ, TOKENHUB_API_KEY="dummy")
    @patch("pipeline.h3.request")
    def test_terminal_failure(self, request):
        core.save(h3.receipt(self.job,1),dict(id="job_1",status="running"))
        request.return_value = {"task":{"status":"failed"}}
        self.assertEqual(h3.poll(self.job,1)["status"], "failed")
        self.assertEqual(h3.poll(self.job,1)["status"], "failed")
        request.assert_called_once()

    @unittest.skipUnless(os.environ.get("DIRECTOR_MEDIA_TEST") == "1", "optional FFmpeg test")
    def test_local_film(self):
        job = self.job
        for folder in ("assets","takes"):
            (job/folder).mkdir()
        def generate(*args):
            subprocess.run(["ffmpeg","-v","error","-nostdin",*args],check=True,cwd=job)
        generate("-f","lavfi","-i","color=c=teal:s=288x512:r=24:d=2",
                 "-f","lavfi","-i","sine=frequency=400:duration=2",
                 "-c:v","libx264","-c:a","aac","source.mp4")
        generate("-i","source.mp4","-frames:v","1","assets/托钟.jpg")
        shutil.copy(job/"assets/托钟.jpg", job/"assets/贴耳.jpg")
        shutil.copy(job/"source.mp4", job/"assets/托住.mp4")
        meta, payload = h3.package(job,1)
        self.assertEqual(json.loads(payload)["duration"],14)
        self.assertEqual(len(meta["refs"]),3)
        for i in range(1,5):
            shutil.copy(job/"source.mp4",job/f"takes/{i}.mp4")
            core.save(job/f"subtitles/{i}.json",[[0.1,1.5,"Test","Talk"]])
        core.save(job/"crop.json",{"3":[5,22,72,128,144,256]})
        self.change("plan",lambda v:v.update(end=192,frames=[48]*4))
        self.change("observations",lambda v:v["selection"].update(end_frame_exclusive=192))
        def reindex(v):
            for group in ["key_beats","motifs","characters"]:
                for entry in v[group]:
                    entry["evidence_frames"]=[0,1]
        self.change("observations",reindex)
        self.assertEqual(media.assemble(job,external=True)["frames"],192)
        core.save(job/"beats.json",[["</script>","test",0,1,0,2]])
        build(job)
        self.assertEqual((job/"compare.html").read_text("utf8").count("</script>"),1)
        media.inspect_video(job/"out/film.mp4",job/"review")
        self.assertTrue((job/"review/sheet.jpg").is_file())
