"""Media silence fix (2026-12-01).

User: the agent STILL plays audio/video while doing an assessment
where listening is not mandatory, and wastes time trying multiple
sites for a video URL. The rule alone was not enough - course pages
auto-play before the agent acts. So the silence is now enforced in
code: Chrome launches muted (--mute-audio + autoplay-policy) and a
no-play script is installed on every browser context at connect time.
A video URL now comes only from the agent's own recording uploaded
A video URL now comes only from the agent's own recording uploaded
at catbox.moe - never site-hopping. Sendvid is out (not working) and
Drive is dropped (many users log in to Coursera directly, so no
Google session exists for a Drive upload).
"""
import asyncio
import sys
from pathlib import Path

import quiz_pilot.browser_launcher as bl

ROOT = Path(__file__).resolve().parents[1]
INSTRUCTION_FILES = [
    "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules",
    ".github/copilot-instructions.md",
    ".agents/skills/agentic-helper/SKILL.md",
    ".gemini/skills/agentic-helper/SKILL.md",
]


def _run_launch_capture_cmd(monkeypatch):
    """Drive launch_browser's Windows spawn path with fakes, capturing the cmd."""
    monkeypatch.setattr(sys, "platform", "win32")
    calls = {"cmd": None, "running": 0}

    def fake_running(port=9222):
        calls["running"] += 1
        return calls["running"] > 1  # False on entry check, True in wait loop

    monkeypatch.setattr(bl, "is_browser_running", fake_running)
    monkeypatch.setattr(bl, "get_browser_candidates", lambda: ["C:\\fake\\chrome.exe"])
    monkeypatch.setattr(bl, "open_url_in_running_browser", lambda url, port=9222: True)
    monkeypatch.setattr(bl, "bring_browser_to_front", lambda port=9222: True)
    monkeypatch.setattr(bl.time, "sleep", lambda s: None)
    monkeypatch.setattr(bl.os, "makedirs", lambda *a, **k: None)

    def fake_popen(cmd, **kwargs):
        calls["cmd"] = list(cmd)
        return object()

    monkeypatch.setattr(bl.subprocess, "Popen", fake_popen)
    ok, msg = bl.launch_browser(url="https://www.coursera.org", port=9222)
    return ok, msg, calls


def test_launch_cmd_mutes_audio_and_blocks_autoplay(monkeypatch):
    ok, msg, calls = _run_launch_capture_cmd(monkeypatch)
    assert ok, msg
    cmd = calls["cmd"]
    assert cmd is not None, "chrome was never spawned"
    assert "--mute-audio" in cmd, "audio is not muted at launch"
    assert "--autoplay-policy=user-gesture-required" in cmd, "autoplay not blocked at launch"


def test_bat_file_mutes_audio_and_blocks_autoplay():
    bat = (ROOT / "launch_browser_windows.bat").read_text(encoding="utf-8")
    assert "--mute-audio" in bat, "the .bat launch is not muted"
    assert "--autoplay-policy=user-gesture-required" in bat, "the .bat launch does not block autoplay"


def test_silence_script_pauses_mutes_and_blocks_play():
    js = bl.MEDIA_SILENCE_JS
    assert "pause()" in js
    assert "muted = true" in js
    assert "removeAttribute('autoplay')" in js
    assert "addEventListener('play'" in js
    assert "MutationObserver" in js
    assert "video, audio" in js


class _FakePage:
    def __init__(self):
        self.evaluated = []

    async def evaluate(self, script):
        self.evaluated.append(script)


class _FakeContext:
    def __init__(self, pages):
        self.pages = pages
        self.init_scripts = []

    async def add_init_script(self, script):
        self.init_scripts.append(script)


class _FakeBrowser:
    def __init__(self, contexts):
        self.contexts = contexts


def test_silence_installs_on_all_contexts_and_sweeps_pages():
    pages_a = [_FakePage(), _FakePage()]
    pages_b = [_FakePage()]
    ctx_a = _FakeContext(pages_a)
    ctx_b = _FakeContext(pages_b)
    asyncio.run(bl.silence_media_on_browser(_FakeBrowser([ctx_a, ctx_b])))
    for ctx in (ctx_a, ctx_b):
        assert ctx.init_scripts == [bl.MEDIA_SILENCE_JS]
    for page in pages_a + pages_b:
        assert page.evaluated == [bl.MEDIA_SILENCE_JS]


def test_silence_failures_never_break_the_run():
    class BadContext(_FakeContext):
        async def add_init_script(self, script):
            raise RuntimeError("init script rejected")

    class BadPage(_FakePage):
        async def evaluate(self, script):
            raise RuntimeError("evaluate failed")

    asyncio.run(bl.silence_media_on_browser(_FakeBrowser([BadContext([BadPage()])])))
    # Returns normally - silence is best-effort, never a run failure.


def test_orchestrator_installs_silence_on_connect(monkeypatch):
    from quiz_pilot import course_orchestrator as co

    installed = {"scripts": []}

    class FakeContext:
        pages = []

        async def add_init_script(self, script):
            installed["scripts"].append(script)

    class FakeBrowser:
        def __init__(self):
            self.contexts = [FakeContext()]

    class FakeChromium:
        async def connect_over_cdp(self, url):
            return FakeBrowser()

    class FakePlaywright:
        def __init__(self):
            self.chromium = FakeChromium()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class FakePage:
        url = "https://www.coursera.org/learn/x"

    class FakeCrawler:
        def __init__(self, page=None):
            pass

        async def crawl_course_assignments(self, url):
            return {"execution_plan": []}

    async def fake_dedicated_page(context, url):
        return FakePage()

    monkeypatch.setattr(co, "ensure_browser_visible_once", lambda port=9222: True)
    monkeypatch.setattr(co, "async_playwright", lambda: FakePlaywright())
    monkeypatch.setattr(co, "_dedicated_page", fake_dedicated_page)
    monkeypatch.setattr(co, "SyllabusCrawler", FakeCrawler)
    orch = co.CourseOrchestrator(max_concurrency=4)
    asyncio.run(orch.auto_complete_course(course_url="https://www.coursera.org/learn/x"))
    assert installed["scripts"], "silence script was never installed on connect"
    assert "pause()" in installed["scripts"][0]


def test_video_url_route_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        assert "catbox.moe" in text, f"{rel} missing catbox route"
        assert "sendvid.com" not in text, f"{rel} still routes to sendvid"
        assert "Google Drive with the same Gmail account" not in text, f"{rel} still has Drive fallback"
        assert "Never try other hosting sites" in text, f"{rel} missing host-only rule"
        assert text.count("Never try other hosting sites") == 1, f"{rel}: host-only rule {text.count('Never try other hosting sites')}x"
        assert "If Catbox fails, try it once more" in text, f"{rel} missing catbox retry"
        assert "streamable.com" in text, f"{rel} missing streamable fallback"
        assert "the assignment is not passed until a real video URL is submitted" in text, f"{rel} missing no-give-up line"
        assert "Never search for other video hosting sites" in text, f"{rel} missing no-search line"


def test_media_silenced_by_code_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        assert "The engine now silences media itself" in text, f"{rel} missing code-silence note"
        assert text.count("The engine now silences media itself") == 1, f"{rel}: code-silence note {text.count('The engine now silences media itself')}x"
