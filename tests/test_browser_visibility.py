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
