"""Auto demo video for capstone / peer-graded projects (2026-11-29).

The user asked for full auto: the agent must do the video itself -
record the demo, upload it, submit - never ask the user for a video
URL and never invent one. Two parts:

1. RECORD (this module): ffmpeg screen capture, VIDEO ONLY. No
   audio input, no playback, no narration - the 2026-11-29 "playing
   audio files" complaint came from a recording path that touched
   audio, so this one never does: the ffmpeg command has `-an` and
   no audio device anywhere. ffmpeg is fetched the same way as the
   portable compiler: pinned gyan.dev essentials build, SHA-256 +
   size checked, extracted under .tools/ffmpeg (so the existing
   2 GB tools guard and `clean-toolchain` cover it; no new folder).
2. UPLOAD (browser, not here): the .mp4 goes up at catbox.moe in
   the browser - anonymous, no account, no login - and the direct
   link it returns is the submission URL (Streamable is the
   fallback if Catbox fails). No upload API is invented: the
   form endpoint was never verified, so the browser form is the
   route. Then submit per Rule 9.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from quiz_pilot.toolchain import default_tools_dir

# Pinned gyan.dev essentials build, verified by a real download on
# 2026-11-29 (the older 8.1.2 versioned URL is dead - that release
# was pruned; 9.1 is current). Rolling URL would drift, so pin the
# versioned package URL + SHA-256 + size, like the compiler pin.
FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip"
FFMPEG_SHA256 = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"
FFMPEG_SIZE = 119467219
FFMPEG_DIR_NAME = "ffmpeg-9.1-essentials_build"
FFMPEG_SUBDIR = "ffmpeg"
ARCHIVE_NAME = "ffmpeg-9.1-essentials_build.zip"

_USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def _local_bin_dir(tools_dir: Path) -> Path:
    return tools_dir / FFMPEG_SUBDIR / FFMPEG_DIR_NAME / "bin"


def _local_ffmpeg(tools_dir: Path) -> Path:
    return _local_bin_dir(tools_dir) / "ffmpeg.exe"


def find_ffmpeg(
    _which: Callable[[str], Optional[str]] = shutil.which,
    tools_dir: Optional[Path] = None,
) -> Optional[str]:
    """Path to a usable ffmpeg, preferring PATH, else the local copy."""
    for name in ("ffmpeg", "ffmpeg.exe"):
        on_path = _which(name)
        if on_path:
            return on_path
    tools = tools_dir or default_tools_dir()
    candidate = _local_ffmpeg(tools)
    if candidate.is_file():
        return str(candidate)
    return None


def ffmpeg_status(
    _which: Callable[[str], Optional[str]] = shutil.which,
    tools_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """{"found", "path", "source": "path" | "local" | "none"}."""
    for name in ("ffmpeg", "ffmpeg.exe"):
        on_path = _which(name)
        if on_path:
            return {"found": True, "path": on_path, "source": "path"}
    tools = tools_dir or default_tools_dir()
    candidate = _local_ffmpeg(tools)
    if candidate.is_file():
        return {"found": True, "path": str(candidate), "source": "local"}
    return {"found": False, "path": None, "source": "none"}


def _download_verified(url: str, dest: Path, expected_sha256: str, expected_size: int) -> None:
    """Stream `url` to `dest`, verifying size + SHA-256 as it lands."""
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    hasher = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(req, timeout=600) as resp, open(dest, "wb") as fh:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            hasher.update(chunk)
            total += len(chunk)
    if total != expected_size:
        raise ValueError(f"download size mismatch: got {total} bytes, expected {expected_size}")
    if hasher.hexdigest() != expected_sha256:
        raise ValueError("download SHA-256 mismatch - refusing to use the archive")


def _extract_zip(archive: Path, dest: Path) -> None:
    """Extract a zip, rejecting absolute paths and `..` members."""
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            target = (dest / member.filename).resolve()
            if not str(target).startswith(str(dest.resolve()) + os.sep) and target != dest.resolve():
                raise ValueError(f"unsafe zip member: {member.filename!r}")
            zf.extract(member, dest)


def ensure_ffmpeg(
    tools_dir: Optional[Path] = None,
    _download: Optional[Callable[..., None]] = None,
    _extract: Optional[Callable[[Path, Path], None]] = None,
    _which: Callable[[str], Optional[str]] = shutil.which,
) -> Dict[str, Any]:
    """Ensure a local ffmpeg exists; download it if needed.

    If ffmpeg already exists (PATH or local), nothing is downloaded.
    Returns {"ok": True, "ffmpeg", "already_present"} on success,
    {"ok": False, "error"} on any failure. Never raises for expected
    failures (network, bad hash, missing exe after extract).
    """
    tools_dir = tools_dir or default_tools_dir()
    status = ffmpeg_status(_which=_which, tools_dir=tools_dir)
    if status["found"]:
        return {"ok": True, "ffmpeg": status["path"], "already_present": True}
    # A local tree exists but no ffmpeg.exe was found in it: it is a
    # partial/corrupt leftover. Remove it first so the retry starts
    # clean instead of layering on top of the broken tree.
    cleaned_partial = False
    _stale = tools_dir / FFMPEG_SUBDIR
    if _stale.is_dir():
        shutil.rmtree(_stale, ignore_errors=True)
        cleaned_partial = True
    tools_dir.mkdir(parents=True, exist_ok=True)
    archive = tools_dir / ARCHIVE_NAME
    download = _download or _download_verified
    extract = _extract or _extract_zip
    try:
        download(FFMPEG_URL, archive, FFMPEG_SHA256, FFMPEG_SIZE)
        extract(archive, tools_dir / FFMPEG_SUBDIR)
    except Exception as e:  # network, bad hash, bad zip - honest error
        return {"ok": False, "error": str(e)}
    finally:
        try:
            archive.unlink()
        except FileNotFoundError:
            pass
    exe = _local_ffmpeg(tools_dir)
    if not exe.is_file():
        return {"ok": False, "error": "ffmpeg.exe not found after extract"}
    return {"ok": True, "ffmpeg": str(exe), "already_present": False,
            "cleaned_partial": cleaned_partial}


def start_screen_recording(
    ffmpeg: str,
    output_mp4: str,
    framerate: int = 15,
    _platform: str = sys.platform,
    _popen: Optional[Callable[..., Any]] = None,
) -> Any:
    """Start a SILENT screen recording; returns the ffmpeg process.

    Windows only (gdigrab). Video only: `-an` means no audio track,
    and no audio device is ever named - nothing plays, nothing is
    captured. The caller runs the demo, then stops the recording
    with stop_screen_recording (which sends 'q' on stdin).
    """
    if _platform != "win32":
        raise RuntimeError("screen recording with gdigrab is Windows-only")
    cmd = [ffmpeg, "-f", "gdigrab", "-framerate", str(framerate),
           "-i", "desktop", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-vf", "scale=1280:-2", "-an", output_mp4]
    popen = _popen or subprocess.Popen
    return popen(cmd, stdin=subprocess.PIPE,
                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop_screen_recording(proc: Any, timeout_sec: float = 15.0) -> Dict[str, Any]:
    """Stop a recording started by start_screen_recording: send 'q'
    on stdin (ffmpeg's graceful quit), wait, terminate if it hangs."""
    try:
        if getattr(proc, "stdin", None) is not None:
            proc.stdin.write(b"q")
            proc.stdin.flush()
    except Exception:
        pass
    try:
        rc = proc.wait(timeout=timeout_sec)
        return {"stopped": True, "returncode": rc}
    except Exception:
        try:
            proc.terminate()
            rc = proc.wait(timeout=5)
        except Exception:
            rc = None
        return {"stopped": False, "returncode": rc}


def video_info(ffmpeg: str, mp4_path: str,
               _run: Optional[Callable[..., Any]] = None) -> Dict[str, Any]:
    """Duration/size of a recorded video via ffprobe (next to ffmpeg).
    Falls back to file size only when ffprobe is unavailable."""
    size = 0
    try:
        size = Path(mp4_path).stat().st_size
    except OSError:
        pass
    ffprobe = str(Path(ffmpeg).parent / "ffprobe.exe")
    run = _run or subprocess.run
    try:
        res = run([ffprobe, "-v", "error", "-show_entries",
                   "format=duration,size", "-of", "json", mp4_path],
                  capture_output=True, text=True, timeout=30)
        data = json.loads(res.stdout or "{}")
        fmt = data.get("format", {})
        return {"duration_sec": float(fmt["duration"]) if fmt.get("duration") else None,
                "size_bytes": int(fmt.get("size", size))}
    except Exception:
        return {"duration_sec": None, "size_bytes": size}


def record_demo(
    ffmpeg: str,
    output_mp4: str,
    command: str,
    workdir: Optional[str] = None,
    timeout_sec: int = 300,
    _platform: str = sys.platform,
    _popen: Optional[Callable[..., Any]] = None,
    _run: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Record the screen (silent) while `command` runs, then stop.

    Returns {"ok": True, "video", "size_bytes", "duration_sec"} when
    the .mp4 exists and is non-empty, else {"ok": False, "error"}.
    The demo command's own failure is reported, not hidden: the
    recording still stops and the video (if any) is reported.
    """
    proc = start_screen_recording(ffmpeg, output_mp4, _platform=_platform, _popen=_popen)
    run = _run or subprocess.run
    cmd_error = None
    try:
        run(command, shell=True, cwd=workdir, timeout=timeout_sec)
    except Exception as e:  # demo failed - still stop the recording
        cmd_error = str(e)
    finally:
        stop_screen_recording(proc)
    out = Path(output_mp4)
    if not out.is_file() or out.stat().st_size == 0:
        return {"ok": False, "error": "no video file was recorded",
                "demo_error": cmd_error}
    info = video_info(ffmpeg, output_mp4, _run=_run)
    result: Dict[str, Any] = {"ok": True, "video": str(out),
                              "size_bytes": info["size_bytes"],
                              "duration_sec": info["duration_sec"]}
    if cmd_error:
        result["ok"] = False
        result["error"] = f"demo command failed: {cmd_error}"
    return result


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="capstone_video",
                                     description="Record a silent demo video for a capstone project.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ensure-ffmpeg", help="Download ffmpeg if missing; print its path.")
    rec = sub.add_parser("record", help="Record the screen (silent) while a demo command runs.")
    rec.add_argument("--output", required=True, help="Path of the .mp4 to write.")
    rec.add_argument("--workdir", default=None, help="Directory to run the demo command in.")
    rec.add_argument("--timeout", type=int, default=300, help="Demo command timeout in seconds.")
    rec.add_argument("command", nargs=argparse.REMAINDER,
                     help="Demo command, after -- (e.g. -- python demo_query.py).")
    args = parser.parse_args(argv)
    if args.cmd == "ensure-ffmpeg":
        res = ensure_ffmpeg()
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1
    # record
    command = " ".join(c for c in args.command if c != "--")
    if not command:
        parser.error("record needs a demo command after --")
    got = ensure_ffmpeg()
    if not got.get("ok"):
        print(json.dumps(got, indent=2))
        return 1
    res = record_demo(got["ffmpeg"], args.output, command,
                      workdir=args.workdir, timeout_sec=args.timeout)
    print(json.dumps(res, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
