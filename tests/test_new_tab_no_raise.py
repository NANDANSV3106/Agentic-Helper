"""New tabs never raise a minimized Chrome window (2026-11-30).

Do Not Disturb fixed the run-start raise, but every launch_browser
call with a new link still opened the tab via CDP /json/activate or
/json/new, which pops Chrome to the front on Windows. Opening a tab
must put a minimized window straight back minimized.
"""
import asyncio
import ctypes
import json
import sys
from pathlib import Path

from quiz_pilot import browser_launcher as bl

ROOT = Path(__file__).resolve().parents[1]
INSTRUCTION_FILES = ["AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules",
                     ".github/copilot-instructions.md",
                     ".agents/skills/agentic-helper/SKILL.md",
                     ".gemini/skills/agentic-helper/SKILL.md"]


class _FakeResp:
    def __init__(self, body=b"", status=200):
        self._body = body
        self.status = status

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FakeUser32:
    def __init__(self, iconic, show_calls):
        # iconic is a one-item list so a test can flip it mid-call,
        # the way Chrome popping up flips the real window state.
        self._iconic = iconic
        self.show_calls = show_calls

    def EnumWindows(self, cb, lparam):
        cb(1234, 0)
        return True

    def IsWindowVisible(self, hwnd):
        return True

    def GetWindowTextLengthW(self, hwnd):
        return 8

    def GetWindowTextW(self, hwnd, buf, n):
        buf.value = "Coursera"
        return 8

    def GetWindowThreadProcessId(self, hwnd, pid_ref):
        return 111

    def IsIconic(self, hwnd):
        return self._iconic[0]

    def ShowWindow(self, hwnd, cmd):
        self.show_calls.append(cmd)
        return True

    def keybd_event(self, *a):
        return None

    def GetForegroundWindow(self):
        return 0

    def AttachThreadInput(self, *a):
        return True

    def BringWindowToTop(self, hwnd):
        return True

    def SetForegroundWindow(self, hwnd):
        return True


class _FakeKernel32:
    def GetCurrentThreadId(self):
        return 111

    def OpenProcess(self, desired, inherit, pid):
        return 777

    def QueryFullProcessImageNameW(self, handle, flags, buf, size_ref):
        buf.value = "C:/Program Files/Google/Chrome/Application/chrome.exe"
        return True

    def CloseHandle(self, handle):
        return True


class _FakeDwmapi:
    def DwmGetWindowAttribute(self, hwnd, attr, cloaked_ref, size):
        cloaked_ref._obj.value = 0
        return 0


class _FakeWindll:
    def __init__(self, iconic):
        self.show_calls = []
        self.user32 = _FakeUser32(iconic, self.show_calls)
        self.kernel32 = _FakeKernel32()
        self.dwmapi = _FakeDwmapi()


def _install_fake_win32(monkeypatch, iconic):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "WINFUNCTYPE",
                        lambda *a, **k: (lambda f: f), raising=False)
    monkeypatch.setattr(ctypes, "windll", _FakeWindll(iconic), raising=False)
    return ctypes.windll


def _fake_urlopen_factory(monkeypatch, tabs):
    """urlopen fake: /json/list returns `tabs`; activate and /json/new
    answer 200. Returns the per-endpoint call counts."""
    calls = {"activate": 0, "new": 0}

    def _urlopen(req, timeout=None, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if url.endswith("/json/list"):
            return _FakeResp(json.dumps(tabs).encode())
        if "/json/activate/" in url:
            calls["activate"] += 1
            return _FakeResp(b"Target activated")
        if "/json/new?" in url:
            calls["new"] += 1
            return _FakeResp(b"{}", status=200)
        raise AssertionError(f"unexpected CDP url {url}")

    monkeypatch.setattr("urllib.request.urlopen", _urlopen)
    return calls


def test_open_url_activate_puts_minimized_window_back(monkeypatch):
    """Matching tab: /json/activate pops the window, so the call must
    put it straight back minimized (SW_MINIMIZE = 6, once)."""
    fake = _install_fake_win32(monkeypatch, iconic=[True])
    tabs = [{"id": "abc", "type": "page",
             "url": "https://www.coursera.org/learn/cloud-computing"}]
    calls = _fake_urlopen_factory(monkeypatch, tabs)
    assert bl.open_url_in_running_browser(
        "https://www.coursera.org/learn/cloud-computing", port=9222) is True
    assert calls["activate"] == 1
    assert fake.show_calls == [6]


def test_open_url_new_tab_puts_minimized_window_back(monkeypatch):
    """No matching tab: /json/new opens a fresh tab, which pops the
    window - it must go straight back minimized."""
    fake = _install_fake_win32(monkeypatch, iconic=[True])
    calls = _fake_urlopen_factory(monkeypatch, tabs=[])
    assert bl.open_url_in_running_browser(
        "https://www.coursera.org/learn/other-course", port=9222) is True
    assert calls["new"] == 1
    assert fake.show_calls == [6]


def test_open_url_leaves_normal_window_alone(monkeypatch):
    """A window that was not minimized is never minimized by opening
    a tab - the fix only restores the state it found."""
    fake = _install_fake_win32(monkeypatch, iconic=[False])
    _fake_urlopen_factory(monkeypatch, tabs=[])
    assert bl.open_url_in_running_browser(
        "https://www.coursera.org/learn/other-course", port=9222) is True
    assert fake.show_calls == []


def test_new_page_without_raising_puts_window_back(monkeypatch):
    """new_page() flips the window out of minimized (Chrome popping up
    when the tab opens); the helper puts it back minimized and still
    returns the new page."""
    fake = _install_fake_win32(monkeypatch, iconic=[True])

    class FakeContext:
        async def new_page(self):
            fake.user32._iconic[0] = False
            return object()

    page = asyncio.run(bl.new_page_without_raising(FakeContext()))
    assert page is not None
    assert fake.show_calls == [6]


def test_new_page_without_raising_noop_when_window_normal(monkeypatch):
    fake = _install_fake_win32(monkeypatch, iconic=[False])

    class FakeContext:
        async def new_page(self):
            return object()

    assert asyncio.run(bl.new_page_without_raising(FakeContext())) is not None
    assert fake.show_calls == []


def test_playwright_fallback_never_brings_tab_to_front(monkeypatch):
    """When the CDP HTTP path is down, the Playwright fallback must not
    call bring_to_front on the matching tab - it pops the window, and
    the agent works over CDP on the page object either way."""
    fake = _install_fake_win32(monkeypatch, iconic=[True])

    def _boom(req, timeout=None, **kwargs):
        raise ConnectionError("CDP HTTP down")

    monkeypatch.setattr("urllib.request.urlopen", _boom)
    brought = {"n": 0}

    class FakePage:
        url = "https://www.coursera.org/learn/cloud-computing"

        def bring_to_front(self):
            brought["n"] += 1

        def goto(self, url):
            return None

    class FakeCtx:
        pages = [FakePage()]

        def new_page(self):
            return FakePage()

    class FakeBrowser:
        contexts = [FakeCtx()]

    class FakePlaywright:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        @property
        def chromium(self):
            return self

        def connect_over_cdp(self, url):
            return FakeBrowser()

    import playwright.sync_api as sync_api
    monkeypatch.setattr(sync_api, "sync_playwright", lambda: FakePlaywright())
    assert bl.open_url_in_running_browser(
        "https://www.coursera.org/learn/cloud-computing", port=9222) is True
    assert brought["n"] == 0
    assert fake.show_calls == [6]


def test_no_raise_on_new_tab_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Opening a new tab or a new link never raises the window" in text, rel
        assert "put straight back minimized" in text, rel
