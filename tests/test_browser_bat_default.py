"""launch_browser_windows.bat default page (2026-11-29).

A friend from another college double-clicked the .bat and got
Nandan's VVCE Coursera page, because the file forced
https://www.coursera.org. The .bat must open just the browser
(Google, so Gmail sign-in is one click away) and open a given
link only when one is passed to it.
"""
from pathlib import Path

BAT = Path(__file__).resolve().parents[1] / "launch_browser_windows.bat"


def test_bat_opens_google_not_coursera_by_default():
    text = BAT.read_text(encoding="utf-8")
    assert "set TARGET_URL=https://www.google.com" in text
    assert "set TARGET_URL=https://www.coursera.org" not in text
    # Passing a link still opens that link.
    assert 'if not "%~1"=="" set TARGET_URL=%~1' in text
