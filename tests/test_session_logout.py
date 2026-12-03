"""Account Switch / logout fix (2026-12-03).

User: "Add log out asking when it completes feature and if user give
multiple account add login and log out". The agent never handles
passwords - the user logs in themselves. This adds the logout half:
session_manager.logout_coursera (UI logout, verified, cookie-clear
fallback) behind a new `logout` MCP tool (25th tool, course profile),
plus an Account Switch Rule in all 7 instruction files.
"""
import asyncio
import json
from pathlib import Path

from quiz_pilot import mcp_server, session_manager

ROOT = Path(__file__).resolve().parents[1]
INSTRUCTION_FILES = [
    "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules",
    ".github/copilot-instructions.md",
    ".agents/skills/agentic-helper/SKILL.md",
    ".gemini/skills/agentic-helper/SKILL.md",
]


# ---------- logout helper behaviour ----------

class _FakeContext:
    def __init__(self):
        self.cleared_domains = []

    async def clear_cookies(self, domain=None):
        self.cleared_domains.append(domain)


class _FakePage:
    """Scripted page: logout outcome + logged-out check answers."""

    def __init__(self, logout_outcome, check_results):
        self.logout_outcome = logout_outcome
        self.check_results = list(check_results)
        self.context = _FakeContext()
        self.reloaded = 0
        self.url = "https://www.coursera.org/my-learning"

    async def evaluate(self, script):
        if "profile-avatar" in script and "sleep" in script:
            return self.logout_outcome
        # logged-out check
        return self.check_results.pop(0) if self.check_results else False

    async def wait_for_timeout(self, ms):
        return None

    async def reload(self):
        self.reloaded += 1


def test_logout_ui_path_verified():
    page = _FakePage("clicked", [True])
    res = asyncio.run(session_manager.logout_coursera(page))
    assert res["logged_out"] is True
    assert res["via"] == "ui"
    assert page.context.cleared_domains == []  # cookies untouched on the UI path


def test_logout_cookie_fallback_when_ui_fails():
    page = _FakePage("menu-opened-no-logout", [False, True])
    res = asyncio.run(session_manager.logout_coursera(page))
    assert res["logged_out"] is True
    assert res["via"] == "cookies"
    assert page.context.cleared_domains == ["coursera.org"]
    assert page.reloaded == 1


def test_logout_honest_failure_when_unconfirmed():
    page = _FakePage("no-avatar", [False, False])
    res = asyncio.run(session_manager.logout_coursera(page))
    assert res["logged_out"] is False
    assert res["via"] is None
    assert "log out in the browser window" in res["error"]


def test_logout_already_logged_out():
    page = _FakePage("no-avatar", [True])
    res = asyncio.run(session_manager.logout_coursera(page))
    assert res["logged_out"] is True


# ---------- tool wiring ----------

def test_logout_tool_schema_and_profile():
    names = [t["name"] for t in mcp_server.TOOLS]
    assert "logout" in names
    assert len(names) == 26
    assert "logout" in mcp_server.TOOL_PROFILES["course"]


def test_logout_tool_routes_to_helper(monkeypatch):
    monkeypatch.delenv("AGENTIC_TOOL_PROFILE", raising=False)
    monkeypatch.setenv("AGENTIC_TELEMETRY", "0")
    calls = {}

    class FakeBrowser:
        contexts = []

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

    async def fake_silence(browser):
        calls["silence"] = True

    async def fake_find(browser, keyword=None):
        return object()  # a page stand-in

    async def fake_logout(page):
        calls["logout"] = True
        return {"logged_out": True, "via": "ui", "detail": "ui:clicked"}

    monkeypatch.setattr(mcp_server, "async_playwright", lambda: FakePlaywright())
    monkeypatch.setattr(mcp_server, "silence_media_on_browser", fake_silence)
    monkeypatch.setattr(mcp_server, "find_assessment_page", fake_find)
    monkeypatch.setattr(mcp_server, "logout_coursera", fake_logout)
    res = asyncio.run(mcp_server.handle_call_tool("logout", {}))
    assert calls.get("logout") is True, "logout handler never called the helper"
    payload = json.loads(res["content"][0]["text"])
    assert payload["logged_out"] is True
    assert payload["via"] == "ui"


# ---------- instruction rule ----------

def test_account_switch_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        assert "Account Switch Rule" in text, f"{rel} missing Account Switch Rule"
        assert text.count("Account Switch Rule") == 1, f"{rel}: rule {text.count('Account Switch Rule')}x"
        assert "never ask for, store, or type a password" in text, f"{rel} missing no-password line"
        assert "ASK the user whether to log out" in text, f"{rel} missing logout-ask line"
        assert "multiple accounts, process them one at a time" in text, f"{rel} missing multi-account flow"
