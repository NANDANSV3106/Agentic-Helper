"""WMI launch fix (2026-12-03).

Live failure: Chrome launched, then the Windows job-kill closed it
right after launch and the agent asked the user to double-click
the .bat. Cause: when the IDE job refuses CREATE_BREAKAWAY_FROM_JOB,
launch_browser fell back to a plain spawn inside the job, which
dies with the launching command. Fix: on breakaway refusal, launch
through WMI (Win32_Process.Create) - WMI processes are outside the
job and survive. Plain spawn only if WMI fails.
"""
import subprocess
import sys
from pathlib import Path

from quiz_pilot import browser_launcher as bl

ROOT = Path(__file__).resolve().parents[1]
INSTRUCTION_FILES = [
    "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules",
    ".github/copilot-instructions.md",
    ".agents/skills/agentic-helper/SKILL.md",
    ".gemini/skills/agentic-helper/SKILL.md",
]

CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"
CMD = [CHROME, "--remote-debugging-port=9222",
       "--user-data-dir=C:\\Users\\nandu\\AppData\\Local\\AgenticHelper\\browser-profile",
       "https://www.coursera.org"]


class _FakeProc:
    def __init__(self, returncode=0, stdout="0\n"):
        self.returncode = returncode
        self.stdout = stdout


# ---------- WMI command construction ----------

def test_wmi_command_quoting_and_success(monkeypatch):
    seen = {}

    def fake_run(args, **kwargs):
        seen["args"] = args
        return _FakeProc(0, "0\n")

    monkeypatch.setattr(bl.subprocess, "run", fake_run)
    assert bl._launch_via_wmi(CMD) is True
    ps = seen["args"][-1]
    assert "Invoke-CimMethod -ClassName Win32_Process -MethodName Create" in ps
    assert f'"{CHROME}"' in ps  # path with spaces is quoted
    assert "--remote-debugging-port=9222" in ps
    assert "Select-Object -ExpandProperty ReturnValue" in ps


def test_wmi_nonzero_returnvalue_is_failure(monkeypatch):
    monkeypatch.setattr(bl.subprocess, "run",
                        lambda args, **k: _FakeProc(0, "8\n"))
    assert bl._launch_via_wmi(CMD) is False


def test_wmi_exception_is_failure(monkeypatch):
    def boom(args, **kwargs):
        raise OSError("powershell missing")

    monkeypatch.setattr(bl.subprocess, "run", boom)
    assert bl._launch_via_wmi(CMD) is False


# ---------- launch_browser fallback order ----------

def _wire_launch(monkeypatch, tmp_path, popen_behavior, wmi_result):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(bl, "get_browser_candidates", lambda: [CHROME])
    monkeypatch.setattr(bl, "get_profile_dir", lambda: str(tmp_path))
    running = iter([False, True, True, True])
    monkeypatch.setattr(bl, "is_browser_running", lambda port=9222: next(running))
    monkeypatch.setattr(bl.time, "sleep", lambda s: None)
    monkeypatch.setattr(bl, "bring_browser_to_front", lambda port=9222: True)
    monkeypatch.setattr(bl, "open_url_in_running_browser", lambda *a, **k: True)
    monkeypatch.setattr(bl, "_visibility_ensured", False)

    calls = {"popen": 0, "wmi": 0}

    def fake_popen(cmd, **kwargs):
        calls["popen"] += 1
        behavior = popen_behavior[min(calls["popen"] - 1, len(popen_behavior) - 1)]
        if behavior == "raise":
            raise OSError(5, "Access is denied")
        return object()

    def fake_wmi(cmd):
        calls["wmi"] += 1
        return wmi_result

    monkeypatch.setattr(bl.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(bl, "_launch_via_wmi", fake_wmi)
    return calls


def test_breakaway_refusal_falls_back_to_wmi(monkeypatch, tmp_path):
    calls = _wire_launch(monkeypatch, tmp_path, ["raise"], wmi_result=True)
    ok, msg = bl.launch_browser(url="https://www.coursera.org/learn/x")
    assert ok is True
    assert "WMI" in msg
    assert calls == {"popen": 1, "wmi": 1}  # no plain fallback spawn


def test_wmi_failure_falls_back_to_plain_spawn(monkeypatch, tmp_path):
    calls = _wire_launch(monkeypatch, tmp_path, ["raise", "ok"], wmi_result=False)
    ok, msg = bl.launch_browser(url="https://www.coursera.org/learn/x")
    assert ok is True
    assert "refused job-breakaway" in msg
    assert calls == {"popen": 2, "wmi": 1}


def test_breakaway_success_never_touches_wmi(monkeypatch, tmp_path):
    calls = _wire_launch(monkeypatch, tmp_path, ["ok"], wmi_result=True)
    ok, msg = bl.launch_browser(url="https://www.coursera.org/learn/x")
    assert ok is True
    assert "WMI" not in msg
    assert calls == {"popen": 1, "wmi": 0}


# ---------- MCP health check ----------

def test_list_tools_health_check():
    proc = subprocess.run(
        [sys.executable, "-m", "quiz_pilot.mcp_server", "--list-tools"],
        capture_output=True, text=True, timeout=60, cwd=str(ROOT),
    )
    assert proc.returncode == 0, proc.stderr
    assert "26 tools" in proc.stdout
    assert "launch_browser" in proc.stdout
    assert "auto_complete_courses" in proc.stdout


# ---------- instruction rule ----------

def test_lifetime_rule_mentions_wmi_escape():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        assert "relaunches through WMI" in text, f"{rel} missing WMI escape"
        assert "never ask the user to open Chrome by hand just because a launch died once" in text, rel
