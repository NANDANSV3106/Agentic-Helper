"""Multi-links fix (2026-12-03).

User: "if user giver more then 1 courses link it should do" - when
the user gives several course links, ALL of them get done in one
run. auto_complete_courses reuses the specialization pass machinery
(one shared pool, one course-major queue): tabs stay busy across
course boundaries, duplicate links run once, and one bad link
reports its error without blocking the others. Also covers the MCP
auto-select fix: omitted max_concurrency now means auto (None) on
the orchestrator tools, not a silent 4.
"""
import asyncio
import json
from pathlib import Path

from quiz_pilot import course_orchestrator as co
from quiz_pilot import mcp_server

ROOT = Path(__file__).resolve().parents[1]
INSTRUCTION_FILES = [
    "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules",
    ".github/copilot-instructions.md",
    ".agents/skills/agentic-helper/SKILL.md",
    ".gemini/skills/agentic-helper/SKILL.md",
]

A = "https://www.coursera.org/learn/course-a"
B = "https://www.coursera.org/learn/course-b"


class FakePage:
    def __init__(self, url):
        self.url = url
        self.closed = False

    async def close(self):
        self.closed = True


class FakeContext:
    def __init__(self, main_page):
        self.pages = [main_page]
        self._extra = []

    async def new_page(self):
        page = FakePage("about:blank")
        self._extra.append(page)
        self.pages.append(page)
        return page

    @property
    def new_pages_opened(self):
        return len(self._extra)


class FakeBrowser:
    def __init__(self, context):
        self.contexts = [context]


class FakePlaywright:
    def __init__(self, browser):
        self._browser = browser

    @property
    def chromium(self):
        return self

    async def connect_over_cdp(self, url):
        return self._browser

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class FakeAPI:
    @classmethod
    async def from_page(cls, page):
        raise RuntimeError("no direct api in tests")


class PeakSolver:
    """Passes everything; records peak concurrency."""

    def __init__(self):
        self.in_flight = 0
        self.max_in_flight = 0
        self.started = []

    async def __call__(self, page, item, direct_api=None):
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        self.started.append(item["title"])
        await asyncio.sleep(0.05)
        self.in_flight -= 1
        return {"title": item["title"], "url": item["url"],
                "status": "submitted", "passed": True}


def make_crawler(plans_by_call, calls, error_urls=()):
    class FakeCrawler:
        def __init__(self, page=None):
            self.page = page

        async def crawl_course_assignments(self, course_url):
            calls[course_url] = calls.get(course_url, 0) + 1
            if course_url in error_urls:
                raise RuntimeError(f"cannot load {course_url}")
            slug = course_url.rstrip("/").split("/")[-1]
            plan_list = plans_by_call.get(course_url, [[]])
            idx = min(calls[course_url] - 1, len(plan_list) - 1)
            return {"course_slug": slug,
                    "execution_plan": [dict(it) for it in plan_list[idx]]}

    return FakeCrawler


def _run_courses(monkeypatch, urls, plans_by_call, error_urls=()):
    main_page = FakePage(urls[0] if urls else "https://www.coursera.org")
    context = FakeContext(main_page)
    browser = FakeBrowser(context)
    calls = {}
    solver = PeakSolver()

    async def fake_dedicated(ctx, url_hint):
        return main_page

    monkeypatch.setattr(co, "async_playwright", lambda: FakePlaywright(browser))
    monkeypatch.setattr(co, "ensure_browser_visible_once", lambda *a, **k: True)
    monkeypatch.setattr(co, "_dedicated_page", fake_dedicated)
    monkeypatch.setattr(co, "SyllabusCrawler",
                        make_crawler(plans_by_call, calls, error_urls))
    monkeypatch.setattr(co, "CourseraDirectAPI", FakeAPI)
    monkeypatch.setattr(co.CourseOrchestrator, "_solve_item_on_page", solver)
    orch = co.CourseOrchestrator(cdp_url="http://127.0.0.1:9222",
                                 max_concurrency=4)
    out = asyncio.run(orch.auto_complete_courses(course_urls=urls))
    return out, solver, calls


def _item(course_url, n):
    return {"title": f"Quiz {n}", "type": "quiz",
            "url": f"{course_url}/quiz/quiz-{n}"}


def test_two_course_links_share_one_pool(monkeypatch):
    plans = {
        A: [[_item(A, 1)], []],
        B: [[_item(B, 1), _item(B, 2), _item(B, 3)], []],
    }
    out, solver, calls = _run_courses(monkeypatch, [A, B], plans)
    assert out["status"] == "completed"
    assert out["courses_completed"] == 2
    assert out["total_courses"] == 2
    assert out["course_urls"] == [A, B]
    # Backfill proof: course A's single item did not run alone while
    # course B waited - all 4 items shared the pool at once.
    assert out["peak_tabs"] == 4
    assert solver.max_in_flight == 4


def test_duplicate_links_run_once(monkeypatch):
    plans = {A: [[_item(A, 1)], []], B: [[_item(B, 1)], []]}
    out, solver, calls = _run_courses(monkeypatch, [A, A, B], plans)
    assert out["status"] == "completed"
    assert out["total_courses"] == 2
    assert out["course_urls"] == [A, B]
    assert sorted(solver.started) == ["Quiz 1 [course-a]", "Quiz 1 [course-b]"]


def test_bad_link_reports_error_others_complete(monkeypatch):
    plans = {A: [[_item(A, 1)], []]}
    out, solver, calls = _run_courses(monkeypatch, [A, B], plans,
                                      error_urls={B})
    assert out["status"] == "incomplete"
    assert out["courses_completed"] == 1
    assert B in out["course_errors"]
    assert [c["url"] for c in out["remaining_courses"]] == [B]


def test_empty_links_error(monkeypatch):
    out, solver, calls = _run_courses(monkeypatch, [], {})
    assert "error" in out


# ---------- tool wiring ----------

def test_courses_tool_schema_and_profile():
    names = [t["name"] for t in mcp_server.TOOLS]
    assert "auto_complete_courses" in names
    assert len(names) == 26
    assert "auto_complete_courses" in mcp_server.TOOL_PROFILES["course"]


def test_courses_tool_routes_and_auto_concurrency(monkeypatch):
    monkeypatch.delenv("AGENTIC_TOOL_PROFILE", raising=False)
    monkeypatch.setenv("AGENTIC_TELEMETRY", "0")
    seen = {}

    class FakeOrchestrator:
        def __init__(self, cdp_url=None, max_concurrency=None):
            seen["max_concurrency"] = max_concurrency

        async def auto_complete_courses(self, course_urls, prefer_direct_api=True):
            seen["course_urls"] = course_urls
            return {"status": "completed", "courses_completed": len(course_urls)}

        async def auto_complete_specialization(self, spec_url, max_courses=None,
                                               prefer_direct_api=True):
            seen["spec_url"] = spec_url
            return {"status": "completed"}

    monkeypatch.setattr(mcp_server, "CourseOrchestrator", FakeOrchestrator)
    res = asyncio.run(mcp_server.handle_call_tool(
        "auto_complete_courses", {"course_urls": [A, B]}))
    assert seen["course_urls"] == [A, B]
    # Omitted max_concurrency = auto (None), never a silent 4.
    assert seen["max_concurrency"] is None
    payload = json.loads(res["content"][0]["text"])
    assert payload["courses_completed"] == 2

    asyncio.run(mcp_server.handle_call_tool(
        "auto_complete_specialization",
        {"specialization_url": "https://www.coursera.org/specializations/x"}))
    assert seen["max_concurrency"] is None


# ---------- instruction rule ----------

def test_multiple_links_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        assert "Multiple Links Rule" in text, f"{rel} missing Multiple Links Rule"
        assert text.count("Multiple Links Rule") == 1, f"{rel}: rule {text.count('Multiple Links Rule')}x"
        assert "do ALL of them in one run" in text, f"{rel} missing do-all line"
        assert "never drop a link silently" in text, f"{rel} missing no-drop line"
