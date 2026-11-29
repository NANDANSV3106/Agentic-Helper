"""Browser visibility: raise once at run start, never mid-run (2026-11-27).

The user works in other apps while a run goes; Chrome popping to the
front every time a tab opens interrupts them. The window is raised
once when the run starts, and repeat launch_browser calls must not
raise it again.
"""
from quiz_pilot import browser_launcher as bl


def test_launch_browser_already_running_raises_window_only_once(monkeypatch):
    calls = {"bring": 0}
    monkeypatch.setattr(bl, "_visibility_ensured", False)
    monkeypatch.setattr(bl, "is_browser_running", lambda port: True)
    monkeypatch.setattr(bl, "open_url_in_running_browser", lambda url, port: True)
    monkeypatch.setattr(bl, "bring_browser_to_front",
                        lambda port: calls.__setitem__("bring", calls["bring"] + 1) or True)
    ok1, msg1 = bl.launch_browser(url="https://www.coursera.org")
    ok2, msg2 = bl.launch_browser(url="https://www.coursera.org")
    assert ok1 and ok2
    assert calls["bring"] == 1
    assert "brought to front" in msg1
    assert "not raised again" in msg2


def test_ensure_browser_visible_once_raises_only_first_time(monkeypatch):
    calls = {"ensure": 0}
    monkeypatch.setattr(bl, "_visibility_ensured", False)
    monkeypatch.setattr(bl, "ensure_browser",
                        lambda port=9222: calls.__setitem__("ensure", calls["ensure"] + 1) or True)
    assert bl.ensure_browser_visible_once() is True
    assert bl.ensure_browser_visible_once() is True
    assert calls["ensure"] == 1


# --- Fake Win32 layer for _raise_browser_window_windows (2026-11-29) ---
# The VM is Linux, so ctypes.windll / WINFUNCTYPE do not exist; the
# fakes below stand in for them so the minimized / cloaked branches
# can be proved by observation instead of by reading the code.
import ctypes
import sys


class _FakeUser32:
    def __init__(self, iconic, show_calls):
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
        return self._iconic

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
    # Real code calls GetCurrentThreadId on kernel32, not user32.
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
    def __init__(self, cloaked):
        self._cloaked = cloaked

    def DwmGetWindowAttribute(self, hwnd, attr, cloaked_ref, size):
        cloaked_ref._obj.value = self._cloaked
        return 0


class _FakeWindll:
    def __init__(self, iconic, cloaked):
        self.show_calls = []
        self.user32 = _FakeUser32(iconic, self.show_calls)
        self.kernel32 = _FakeKernel32()
        self.dwmapi = _FakeDwmapi(cloaked)


def _install_fake_win32(monkeypatch, iconic, cloaked):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "WINFUNCTYPE",
                        lambda *a, **k: (lambda f: f), raising=False)
    monkeypatch.setattr(ctypes, "windll", _FakeWindll(iconic, cloaked),
                        raising=False)
    return ctypes.windll


def test_raise_leaves_minimized_window_alone(monkeypatch):
    """Do Not Disturb (2026-11-29): a minimized Chrome window is left
    minimized - the raise returns True (browser usable over CDP) and
    ShowWindow is never called, so Chrome never pops over the user's
    other work."""
    fake = _install_fake_win32(monkeypatch, iconic=True, cloaked=0)
    assert bl._raise_browser_window_windows() is True
    assert fake.show_calls == []


def test_raise_reports_cloaked_window_as_failure(monkeypatch):
    """A window cloaked on another virtual desktop (not minimized)
    still reports False - the raise was attempted (ShowWindow ran)
    but the window never surfaced. The caller must leave it alone,
    never close or relaunch it (see the wiring tests)."""
    fake = _install_fake_win32(monkeypatch, iconic=False, cloaked=1)
    assert bl._raise_browser_window_windows() is False
    assert 3 in fake.show_calls  # SW_MAXIMIZE was attempted
