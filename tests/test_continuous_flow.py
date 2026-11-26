"""Continuous flow (2026-11-26, user report).

User runs a full specialization: 4 tabs open, but items were done
one by one, not continuously - a later item (like a final) waited
for earlier ones although no order was needed. Two server-side
causes: (1) failed-quiz retries ran one at a time on the main page
after the pool drained; (2) the crawl never reported locked items,
so a locked item could take a pool slot ahead of free work.

Fix: retries run through the same pool (a retry is just another
batch), and locked items are held out of the queue for a later pass
- order applies ONLY when Coursera locks an item behind a
prerequisite. These tests drive the real orchestrator with fake
browser/crawler/solver objects and prove it by observation.
"""
import asyncio
from pathlib import Path

from quiz_pilot import course_orchestrator as co
from quiz_pilot.attempt_protector import FastAttemptManager

ROOT = Path(__file__).resolve().parents[1]
INSTRUCTION_FILES = [
    "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules",
    ".github/copilot-instructions.md",
    ".agents/skills/agentic-helper/SKILL.md",
    ".gemini/skills/agentic-helper/SKILL.md",
]


class FakePage:
    def __init__(self, url="https://www.coursera.org/"):
        self.url = url
        self.closed = False

    async def close(self):
        self.closed = True


class FakeContext:
    def __init__(self, main_page):
        self.pages = [main_page]
        self._extra = []

    async def new_page(self):
        p = FakePage()
        self._extra.append(p)
        self.pages.append(p)
        return p

    @property
    def new_pages_opened(self):
        return len(self._extra)


class FakeBrowser:
    def __init__(self, context):
        self.contexts = [context]


class FakePlaywright:
    def __init__(self, browser):
        self._browser = browser

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    @property
    def chromium(self):
        return self

    async def connect_over_cdp(self, url):
        return self._browser


class FakeAPI:
    @classmethod
    async def from_page(cls, page):
        raise RuntimeError("no direct api in test")


class RetryTrackingSolver:
    """Fails every item once, then passes it; records peak
    concurrency during the RETRY phase only."""

    def __init__(self):
        self.seen = {}
        self.in_flight = 0
        self.retry_max_in_flight = 0

    async def __call__(self, page, item, direct_api=None):
        title = item["title"]
        self.seen[title] = self.seen.get(title, 0) + 1
        attempt = self.seen[title]
        self.in_flight += 1
        if attempt == 2:
            self.retry_max_in_flight = max(
                self.retry_max_in_flight, self.in_flight
            )
        await asyncio.sleep(0.01)
        self.in_flight -= 1
        return {"title": title, "url": item["url"],
                "status": "submitted", "passed": attempt >= 2}


class FakeSolver:
    """Passes everything; records start order."""

    def __init__(self):
        self.start_order = []

    async def __call__(self, page, item, direct_api=None):
        self.start_order.append(item["title"])
        await asyncio.sleep(0.01)
        return {"title": item["title"], "url": item["url"],
                "status": "submitted", "passed": True}


def test_retries_run_through_the_pool_not_one_by_one(monkeypatch):
    main_page = FakePage("https://www.coursera.org/learn/course-a")
    context = FakeContext(main_page)
    solver = RetryTrackingSolver()
    monkeypatch.setattr(co.CourseOrchestrator, "_solve_item_on_page", solver)
    orch = co.CourseOrchestrator(cdp_url="http://127.0.0.1:9222",
                                 max_concurrency=4)
    items = [{"title": f"Quiz {i}", "type": "quiz",
              "url": f"https://example.com/q{i}"} for i in range(1, 5)]
    out = asyncio.run(orch._solve_items_with_pool(context, main_page, items))

    assert len(out) == 4
    assert all(r.get("passed") for r in out)
    assert all(r.get("retry_after_fail") for r in out)
    # Retries overlapped on 4 tabs at once; the old sequential retry
    # loop on the main page could never exceed 1.
    assert solver.retry_max_in_flight == 4
    assert context.new_pages_opened == 3
    assert all(p.closed for p in context._extra)


def make_locking_crawler(courses, plans_by_call, calls):
    class FakeCrawler:
        def __init__(self, page=None):
            self.page = page

        async def crawl_specialization_courses(self, spec_url):
            return courses

        async def crawl_course_assignments(self, course_url):
            calls[course_url] = calls.get(course_url, 0) + 1
            slug = course_url.rstrip("/").split("/")[-1]
            plan_list = plans_by_call.get(course_url, [])
            idx = min(calls[course_url] - 1, len(plan_list) - 1)
            return {"course_slug": slug,
                    "execution_plan": [dict(it) for it in plan_list[idx]]}

    return FakeCrawler


def test_locked_item_held_for_later_pass_free_items_first(monkeypatch):
    a = {"title": "Course A", "slug": "course-a",
         "url": "https://www.coursera.org/learn/course-a"}
    q1 = {"title": "Quiz 1", "type": "quiz",
          "url": a["url"] + "/quiz/quiz-1", "locked": False}
    fin = {"title": "Final", "type": "quiz",
           "url": a["url"] + "/quiz/final", "locked": True}
    fin_unlocked = dict(fin, locked=False)
    plans_by_call = {
        a["url"]: [
            [q1, fin],        # pass 1 gather: Final locked, held out
            [fin],            # pass 1 verify: still pending
            [fin_unlocked],   # pass 2 gather: prerequisite passed, unlocked
            [],               # pass 2 verify: complete
        ]
    }
    main_page = FakePage("https://www.coursera.org/specializations/test-spec")
    context = FakeContext(main_page)
    browser = FakeBrowser(context)
    calls = {}
    solver = FakeSolver()

    async def fake_dedicated(ctx, url_hint):
        return main_page

    monkeypatch.setattr(co, "async_playwright", lambda: FakePlaywright(browser))
    monkeypatch.setattr(co, "ensure_browser_visible_once", lambda *a, **k: True)
    monkeypatch.setattr(co, "_dedicated_page", fake_dedicated)
    monkeypatch.setattr(co, "SyllabusCrawler",
                        make_locking_crawler([a], plans_by_call, calls))
    monkeypatch.setattr(co, "CourseraDirectAPI", FakeAPI)
    monkeypatch.setattr(co.CourseOrchestrator, "_solve_item_on_page", solver)
    orch = co.CourseOrchestrator(cdp_url="http://127.0.0.1:9222",
                                 max_concurrency=4)
    out = asyncio.run(orch.auto_complete_specialization(
        spec_url="https://www.coursera.org/specializations/test-spec"))

    assert out["status"] == "completed"
    assert out["passes"] == 2
    assert out["details"][0]["locked_held"] == 1
    assert [r["title"] for r in out["details"][0]["items"]] == [
        "Quiz 1 [course-a]"]
    assert [r["title"] for r in out["details"][1]["items"]] == [
        "Final [course-a]"]
    assert solver.start_order == ["Quiz 1 [course-a]", "Final [course-a]"]


def test_continuous_flow_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Continuous Flow Rule" in text, rel
        assert ("When a tab finishes an assignment, it immediately takes "
                "the next pending one" in text), rel


def _run_spec_with_cache(monkeypatch, courses, plans_by_call, cache, solver,
                         seed_memory=None):
    """Full specialization run against a tmp cache dir; returns
    (result, context, orchestrator)."""
    main_page = FakePage("https://www.coursera.org/specializations/test-spec")
    context = FakeContext(main_page)
    browser = FakeBrowser(context)
    calls = {}

    async def fake_dedicated(ctx, url_hint):
        return main_page

    monkeypatch.setattr(co, "async_playwright", lambda: FakePlaywright(browser))
    monkeypatch.setattr(co, "ensure_browser_visible_once", lambda *a, **k: True)
    monkeypatch.setattr(co, "_dedicated_page", fake_dedicated)
    monkeypatch.setattr(co, "SyllabusCrawler",
                        make_locking_crawler(courses, plans_by_call, calls))
    monkeypatch.setattr(co, "CourseraDirectAPI", FakeAPI)
    monkeypatch.setattr(co.CourseOrchestrator, "_solve_item_on_page", solver)
    orch = co.CourseOrchestrator(cdp_url="http://127.0.0.1:9222",
                                 max_concurrency=4)
    orch.attempt_mgr = FastAttemptManager(base_cache_dir=str(cache))
    if seed_memory:
        orch.attempt_mgr.quiz_memory.update(seed_memory)
    out = asyncio.run(orch.auto_complete_specialization(
        spec_url="https://www.coursera.org/specializations/test-spec"))
    return out, context, orch


def test_spec_completed_wipes_all_temp_files(monkeypatch, tmp_path):
    a = {"title": "Course A", "slug": "course-a",
         "url": "https://www.coursera.org/learn/course-a"}
    q1 = {"title": "Quiz 1", "type": "quiz",
          "url": a["url"] + "/quiz/quiz-1", "locked": False}
    plans_by_call = {a["url"]: [[q1], []]}
    cache = tmp_path / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "Quiz 1 [course-a]_attempt_1.json").write_text("{}", encoding="utf-8")
    (cache / "Quiz 9 [course-b]_attempt_1.json").write_text("{}", encoding="utf-8")
    packets = cache / "packets"
    packets.mkdir(parents=True, exist_ok=True)
    (packets / "pkt-old.json").write_text("{}", encoding="utf-8")
    (cache / "quiz_analysis.md").write_text("# record", encoding="utf-8")

    out, _, orch = _run_spec_with_cache(
        monkeypatch, [a], plans_by_call, cache, FakeSolver(),
        seed_memory={"Quiz 1 [course-a]": {"q": "a"},
                     "Quiz 9 [course-b]": {"q": "b"}})

    assert out["status"] == "completed"
    # Per-course purge took the course-a file; the whole wipe took
    # the rest (course-b file, packet, quiz_analysis.md).
    assert out["temp_files_removed"] == {"temp_files_removed": 3}
    assert not (cache / "Quiz 9 [course-b]_attempt_1.json").exists()
    assert not (packets / "pkt-old.json").exists()
    assert not (cache / "quiz_analysis.md").exists()
    assert orch.attempt_mgr.quiz_memory == {}


def test_spec_incomplete_keeps_all_temp_files(monkeypatch, tmp_path):
    a = {"title": "Course A", "slug": "course-a",
         "url": "https://www.coursera.org/learn/course-a"}
    q1 = {"title": "Quiz 1", "type": "quiz",
          "url": a["url"] + "/quiz/quiz-1", "locked": False}
    # Crawler always returns the quiz pending: verify never empties.
    plans_by_call = {a["url"]: [[q1]]}
    cache = tmp_path / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    seeded = cache / "Quiz 1 [course-a]_attempt_1.json"
    seeded.write_text("{}", encoding="utf-8")

    out, _, _ = _run_spec_with_cache(
        monkeypatch, [a], plans_by_call, cache, FakeSolver())

    assert out["status"] == "incomplete"
    assert out["temp_files_removed"] is None
    assert seeded.exists()


def test_temp_cleanup_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Temp Cleanup Rule" in text, rel
        assert "remove ALL temp files" in text, rel
        assert "clean-toolchain" in text, rel
