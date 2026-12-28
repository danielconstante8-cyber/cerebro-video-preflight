import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "video_preflight.py"
sys.path.insert(0, str(SCRIPT.parent))
from video_preflight import parse_audio_log, video_fields, choose_stream, finite, fraction


class UnitTests(unittest.TestCase):
    def test_aspect_rotation_sar(self):
        info = video_fields({"width": 1920, "height": 1080, "sample_aspect_ratio": "1:1", "avg_frame_rate": "30000/1001",
                             "side_data_list": [{"rotation": -90}]})
        self.assertEqual((info["display_width"], info["display_height"]), (1080.0, 1920.0))
        self.assertAlmostEqual(info["average_fps"], 29.97002997)
        anamorphic = video_fields({"width": 720, "height": 576, "sample_aspect_ratio": "64:45"})
        self.assertAlmostEqual(anamorphic["display_aspect_ratio"], 16 / 9, places=5)
        arbitrary = video_fields({"width": 640, "height": 480, "tags": {"rotate": "15"}})
        self.assertIsNone(arbitrary["display_aspect_ratio"])

    def test_stream_selection(self):
        streams = [{"codec_type": "video", "index": 0, "disposition": {"attached_pic": 1}},
                   {"codec_type": "video", "index": 1}, {"codec_type": "video", "index": 2, "disposition": {"default": 1}},
                   {"codec_type": "audio", "index": 3}]
        self.assertEqual(choose_stream(streams, "video")["index"], 2)
        self.assertEqual(choose_stream(streams, "audio")["index"], 3)
        self.assertIsNone(choose_stream(streams, "video", 0))

    def test_audio_parser(self):
        log = """silence_end: 1.2 | silence_duration: 0.8
Summary:
  I: -17.4 LUFS
  Peak: -0.9 dBFS
[astats] Channel: 1
[astats] Peak level dB: -2.5
[astats] Overall
[astats] Peak level dB: -1.1
[astats] Number of samples: 48000
"""
        m = parse_audio_log(log)
        self.assertEqual(m["integrated_lufs"], -17.4)
        self.assertEqual(m["true_peak_dbtp"], -0.9)
        self.assertEqual(m["sample_peak_dbfs"], -1.1)
        self.assertEqual(m["silence_segments"], [{"start_seconds": 0.4, "end_seconds": 1.2, "duration_seconds": 0.8}])
        self.assertIsNone(finite("-inf"))
        self.assertIsNone(fraction("0/0"))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe required for integration tests")
class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        cls.vertical = cls.folder / "vertical with spaces.mp4"
        cls.silent = cls.folder / "horizontal-no-audio.mp4"
        cls.peaky = cls.folder / "peak.mov"
        cls.make(["-f", "lavfi", "-i", "testsrc2=size=180x320:rate=25:duration=3", "-f", "lavfi", "-i",
                  "sine=frequency=1000:sample_rate=48000:duration=3,volume=0:enable='between(t,1,2)'", "-c:v", "mpeg4", "-q:v", "5", "-c:a", "aac", "-shortest", str(cls.vertical)])
        cls.make(["-f", "lavfi", "-i", "color=c=blue:size=320x180:rate=25:duration=1", "-c:v", "mpeg4", "-an", str(cls.silent)])
        cls.make(["-f", "lavfi", "-i", "color=c=black:size=180x320:rate=25:duration=1", "-f", "lavfi", "-i",
                  "aevalsrc=0.999*sin(2*PI*1000*t):s=48000:d=1", "-c:v", "mpeg4", "-c:a", "pcm_s16le", "-shortest", str(cls.peaky)])

    @classmethod
    def make(cls, args):
        # All video test patterns and tones are synthetic, generated on this machine.
        subprocess.run([shutil.which("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args], check=True, timeout=45)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def invoke(self, file, *args):
        return subprocess.run([sys.executable, str(SCRIPT), str(file), "--json", *args], cwd=ROOT,
                              capture_output=True, text=True, timeout=45)

    def read(self, file, *args):
        p = self.invoke(file, *args)
        self.assertIn(p.returncode, (0, 1, 2), p.stderr)
        return p, json.loads(p.stdout)["reports"][0]

    def test_vertical_audio_decode_and_immutability(self):
        digest = hashlib.sha256(self.vertical.read_bytes()).hexdigest()
        p, r = self.read(self.vertical, "--decode-video", "--compatibility", "--max-duration-sec", "2")
        self.assertEqual(p.returncode, 0, r)
        self.assertEqual(r["video_decode"], "passed")
        self.assertEqual(r["audio_analysis"]["status"], "complete")
        self.assertIsNotNone(r["audio_analysis"]["integrated_lufs"])
        self.assertIsNotNone(r["audio_analysis"]["true_peak_dbtp"])
        self.assertGreater(r["audio_analysis"]["silence_total_seconds"], 0.7)
        self.assertEqual(r["video"]["display_width"], 180.0)
        codes = {i["code"] for i in r["issues"]}
        self.assertIn("SILENCE_DETECTED", codes)
        self.assertIn("RESOLUTION_BELOW_REFERENCE", codes)
        self.assertIn("DURATION_OVER_TARGET", codes)
        self.assertNotIn("ASPECT_MISMATCH", codes)
        self.assertEqual(hashlib.sha256(self.vertical.read_bytes()).hexdigest(), digest)

    def test_horizontal_without_audio(self):
        p, r = self.read(self.silent, "--profile", "vertical", "--strict-warnings")
        self.assertEqual(p.returncode, 2)
        self.assertEqual(r["audio_analysis"]["status"], "no_audio")
        self.assertIn("ASPECT_MISMATCH", {i["code"] for i in r["issues"]})
        self.assertIn("NO_AUDIO_STREAM", {i["code"] for i in r["issues"]})

    def test_near_full_scale_warns_not_proof(self):
        p, r = self.read(self.peaky, "--profile", "any")
        self.assertEqual(p.returncode, 0, r)
        self.assertGreater(r["audio_analysis"]["sample_peak_dbfs"], -0.1)
        issue = next(i for i in r["issues"] if i["code"] == "POSSIBLE_CLIPPING")
        self.assertEqual(issue["severity"], "warning")
        self.assertIn("not proof", issue["message"])

    def test_metadata_only_and_input_error(self):
        p, r = self.read(self.vertical, "--profile", "any", "--no-audio-scan")
        self.assertEqual(p.returncode, 0)
        self.assertEqual(r["audio_analysis"]["status"], "skipped")
        p, r = self.read(self.folder / "does-not-exist.mp4")
        self.assertEqual(p.returncode, 1)
        self.assertEqual(r["issues"][0]["code"], "INPUT_ERROR")


if __name__ == "__main__":
    unittest.main()
