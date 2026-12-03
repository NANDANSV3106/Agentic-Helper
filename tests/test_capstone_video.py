"""Auto demo video (2026-11-29): the agent records the capstone demo
itself - silent screen capture, no audio anywhere - and ffmpeg is
fetched the pinned gyan.dev build, like the compiler pin.

- find_ffmpeg prefers PATH, else the project-local .tools/ffmpeg copy.
- ensure_ffmpeg downloads the pinned zip, verifies size + SHA-256,
  extracts with a zip-slip guard, verifies ffmpeg.exe landed.
- start/stop recording: ffmpeg gdigrab, video only (-an). The argv
  must never name an audio device and never play anything.
- record_demo runs the demo command while recording, then stops and
  reports the .mp4 (size + duration via ffprobe).
No real network here: the download path is exercised against a
local file:// URL with a crafted zip.
"""
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from quiz_pilot import capstone_video as cv

ROOT = Path(__file__).resolve().parents[1]
INSTRUCTION_FILES = ["AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules",
                     ".github/copilot-instructions.md",
                     ".agents/skills/agentic-helper/SKILL.md",
                     ".gemini/skills/agentic-helper/SKILL.md"]


def _craft_zip(path, members):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return path


def _pin_to_local(monkeypatch, zip_path):
    data = zip_path.read_bytes()
    monkeypatch.setattr(cv, "FFMPEG_URL", zip_path.as_uri())
    monkeypatch.setattr(cv, "FFMPEG_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(cv, "FFMPEG_SIZE", len(data))


def _ffmpeg_members():
    return {f"{cv.FFMPEG_DIR_NAME}/bin/ffmpeg.exe": b"fake-ffmpeg",
            f"{cv.FFMPEG_DIR_NAME}/bin/ffprobe.exe": b"fake-ffprobe"}


# ---------- discovery ----------

def test_find_ffmpeg_prefers_path(tmp_path):
    assert cv.find_ffmpeg(_which=lambda n: r"C:\ffmpeg\bin\ffmpeg.exe",
                          tools_dir=tmp_path) == r"C:\ffmpeg\bin\ffmpeg.exe"


def test_find_ffmpeg_falls_back_to_local(tmp_path):
    exe = tmp_path / cv.FFMPEG_SUBDIR / cv.FFMPEG_DIR_NAME / "bin" / "ffmpeg.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"fake")
    assert cv.find_ffmpeg(_which=lambda n: None, tools_dir=tmp_path) == str(exe)


def test_find_ffmpeg_none_when_nothing_exists(tmp_path):
    assert cv.find_ffmpeg(_which=lambda n: None, tools_dir=tmp_path) is None


# ---------- ensure_ffmpeg ----------

def test_ensure_ffmpeg_already_present_no_download(tmp_path):
    def no_download(*a, **k):
        raise AssertionError("must not download")
    exe = tmp_path / cv.FFMPEG_SUBDIR / cv.FFMPEG_DIR_NAME / "bin" / "ffmpeg.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"fake")
    res = cv.ensure_ffmpeg(tools_dir=tmp_path, _download=no_download,
                           _which=lambda n: None)
    assert res == {"ok": True, "ffmpeg": str(exe), "already_present": True}


def test_ensure_ffmpeg_download_extract_verify_end_to_end(tmp_path, monkeypatch):
    zip_path = _craft_zip(tmp_path / "ff.zip", _ffmpeg_members())
    _pin_to_local(monkeypatch, zip_path)
    res = cv.ensure_ffmpeg(tools_dir=tmp_path, _which=lambda n: None)
    assert res["ok"] is True
    assert Path(res["ffmpeg"]).is_file()
    assert res["ffmpeg"].endswith("ffmpeg.exe")


def test_ensure_ffmpeg_rejects_hash_mismatch(tmp_path, monkeypatch):
    zip_path = _craft_zip(tmp_path / "ff.zip", _ffmpeg_members())
    _pin_to_local(monkeypatch, zip_path)
    monkeypatch.setattr(cv, "FFMPEG_SHA256", "0" * 64)
    res = cv.ensure_ffmpeg(tools_dir=tmp_path, _which=lambda n: None)
    assert res["ok"] is False


def test_ensure_ffmpeg_cleans_partial_tree(tmp_path, monkeypatch):
    stale = tmp_path / cv.FFMPEG_SUBDIR
    stale.mkdir(parents=True)
    (stale / "junk.bin").write_bytes(b"x" * 100)
    zip_path = _craft_zip(tmp_path / "ff.zip", _ffmpeg_members())
    _pin_to_local(monkeypatch, zip_path)
    res = cv.ensure_ffmpeg(tools_dir=tmp_path, _which=lambda n: None)
    assert res["ok"] is True
    assert res.get("cleaned_partial") is True
    assert not (stale / "junk.bin").exists()


# ---------- recording: video only, never audio ----------

class _FakeStdin:
    def __init__(self):
        self.written = []

    def write(self, data):
        self.written.append(data)

    def flush(self):
        pass


class _FakeProc:
    def __init__(self, argv):
        self.argv = argv
        self.stdin = _FakeStdin()
        self.wait_calls = 0

    def wait(self, timeout=None):
        self.wait_calls += 1
        return 0

    def terminate(self):
        pass


def test_start_recording_is_video_only(tmp_path):
    seen = {}

    def fake_popen(argv, **kw):
        proc = _FakeProc(argv)
        seen["proc"] = proc
        seen["stdin"] = kw.get("stdin")
        return proc

    import subprocess
    proc = cv.start_screen_recording("ffmpeg.exe", str(tmp_path / "demo.mp4"),
                                     _platform="win32", _popen=fake_popen)
    argv = seen["proc"].argv
    assert "gdigrab" in argv
    assert "-an" in argv
    assert not any("audio" in str(a).lower() for a in argv)
    assert not any("dshow" in str(a).lower() for a in argv)
    assert seen["stdin"] is subprocess.PIPE


def test_start_recording_refuses_non_windows(tmp_path):
    with pytest.raises(RuntimeError):
        cv.start_screen_recording("ffmpeg", str(tmp_path / "demo.mp4"),
                                  _platform="linux", _popen=lambda *a, **k: None)


def test_stop_recording_sends_q_and_waits():
    proc = _FakeProc(["ffmpeg"])
    res = cv.stop_screen_recording(proc)
    assert res == {"stopped": True, "returncode": 0}
    assert proc.stdin.written == [b"q"]
    assert proc.wait_calls == 1


# ---------- record_demo ----------

def _fake_run_factory(out_mp4):
    calls = {"demo": 0}

    class _Res:
        stdout = json.dumps({"format": {"duration": "7.5", "size": "1234"}})

    def fake_run(cmd, **kw):
        if isinstance(cmd, list):
            return _Res()  # ffprobe
        calls["demo"] += 1
        Path(out_mp4).write_bytes(b"fake-mp4-bytes")
        return None

    fake_run.calls = calls
    return fake_run


def test_record_demo_runs_command_then_stops(tmp_path):
    out = tmp_path / "task1_demo.mp4"
    seen = {}

    def fake_popen(argv, **kw):
        proc = _FakeProc(argv)
        seen["proc"] = proc
        return proc

    fake_run = _fake_run_factory(str(out))
    res = cv.record_demo("ffmpeg.exe", str(out), "python demo_query.py",
                         workdir=str(tmp_path), _platform="win32",
                         _popen=fake_popen, _run=fake_run)
    assert res["ok"] is True
    assert res["video"] == str(out)
    assert res["size_bytes"] == 1234
    assert res["duration_sec"] == 7.5
    assert fake_run.calls["demo"] == 1
    assert seen["proc"].stdin.written == [b"q"]


def test_record_demo_reports_missing_video(tmp_path):
    out = tmp_path / "task1_demo.mp4"

    def fake_popen(argv, **kw):
        return _FakeProc(argv)

    def fake_run(cmd, **kw):
        return None  # demo ran but wrote no video

    res = cv.record_demo("ffmpeg.exe", str(out), "python demo_query.py",
                         _platform="win32", _popen=fake_popen, _run=fake_run)
    assert res["ok"] is False
    assert "no video file" in res["error"]


# ---------- instruction rule ----------

def test_auto_video_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Auto Video Rule" in text, rel
        assert "never play audio" in text, rel
        assert "catbox.moe" in text, rel
        assert "sendvid.com" not in text, rel


def test_no_video_watching_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "No Video Watching Rule" in text, rel
        assert "Never play a video" in text, rel
        assert "pause it immediately" in text, rel
