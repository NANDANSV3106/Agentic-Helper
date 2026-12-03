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
                         seed_memory=None, crawler_factory=None):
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
    if crawler_factory is None:
        crawler_factory = make_locking_crawler(courses, plans_by_call, calls)
    monkeypatch.setattr(co, "SyllabusCrawler", crawler_factory)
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


class MixedKindSolver:
    """Records kinds in flight; passes everything."""

    def __init__(self):
        self.start_order = []
        self.in_flight = 0
        self.peak = 0
        self.peak_kinds = set()
        self._active_kinds = {}

    async def __call__(self, page, item, direct_api=None):
        title = item["title"]
        self.start_order.append(title)
        self._active_kinds[title] = item.get("type", "?")
        self.in_flight += 1
        if self.in_flight > self.peak:
            self.peak = self.in_flight
            self.peak_kinds = set(self._active_kinds.values())
        await asyncio.sleep(0.01)
        self.in_flight -= 1
        del self._active_kinds[title]
        return {"title": title, "url": item["url"],
                "status": "submitted", "passed": True}


def test_pool_mixes_kinds_across_four_tabs(monkeypatch):
    """Four Tabs Always (2026-11-27): a mixed queue - quizzes,
    programming, peer review, across two courses - runs 4 tabs at
    once, with mixed kinds in flight at the peak, in course-major
    start order. No same-course / same-kind condition."""
    main_page = FakePage("https://www.coursera.org/specializations/test-spec")
    context = FakeContext(main_page)
    items = [
        {"title": "Quiz 1 [course-a]", "type": "quiz", "url": "https://www.coursera.org/learn/course-a/quiz/1"},
        {"title": "Prog 1 [course-a]", "type": "programming", "url": "https://www.coursera.org/learn/course-a/programming/1"},
        {"title": "Quiz 1 [course-b]", "type": "quiz", "url": "https://www.coursera.org/learn/course-b/quiz/1"},
        {"title": "Peer 1 [course-b]", "type": "peer_review", "url": "https://www.coursera.org/learn/course-b/peer/1"},
        {"title": "Prog 2 [course-b]", "type": "programming", "url": "https://www.coursera.org/learn/course-b/programming/2"},
        {"title": "Quiz 2 [course-a]", "type": "quiz", "url": "https://www.coursera.org/learn/course-a/quiz/2"},
    ]
    solver = MixedKindSolver()
    monkeypatch.setattr(co.CourseOrchestrator, "_solve_item_on_page", solver)
    orch = co.CourseOrchestrator(cdp_url="http://127.0.0.1:9222", max_concurrency=4)
    results = asyncio.run(orch._solve_items_with_pool(context, main_page, items))
    assert len(results) == 6
    assert solver.peak == 4
    assert len(solver.peak_kinds) >= 2
    # The first 4 pulls are the queue's first 4 items (course-major);
    # as a set, since gather scheduling can interleave the 5th pull.
    assert set(solver.start_order[:4]) == {it["title"] for it in items[:4]}
    assert orch._last_pool_peak == 4
    # Helper tabs are closed when the pool owns them.
    assert all(p.closed for p in context._extra)


class PageTrackingSolver:
    """Passes everything; records which page handled each item."""

    def __init__(self):
        self.pages_seen = []

    async def __call__(self, page, item, direct_api=None):
        self.pages_seen.append(id(page))
        await asyncio.sleep(0.01)
        return {"title": item["title"], "url": item["url"],
                "status": "submitted", "passed": True}


def test_spec_reuses_worker_tabs_across_passes(monkeypatch, tmp_path):
    """Four Tabs Always (2026-11-27): worker tabs live for the whole
    specialization run - pass 1 opens 1 helper tab (2 items), pass 2
    reuses it and adds 2 more (4 items): 3 helper tabs total, not 4,
    and the same 4 pages do all the work."""
    a = {"title": "Course A", "slug": "course-a",
         "url": "https://www.coursera.org/learn/course-a"}
    q = lambda n: {"title": f"Quiz {n}", "type": "quiz",
                   "url": a["url"] + f"/quiz/quiz-{n}", "locked": False}
    plans_by_call = {a["url"]: [[q(1), q(2)], [q(3), q(4), q(5), q(6)],
                                [q(3), q(4), q(5), q(6)], []]}
    cache = tmp_path / "cache"
    solver = PageTrackingSolver()
    out, context, orch = _run_spec_with_cache(
        monkeypatch, [a], plans_by_call, cache, solver)
    assert out["status"] == "completed"
    assert context.new_pages_opened == 3
    assert len(set(solver.pages_seen)) == 4  # main page + 3 helpers
    assert out["details"][0]["peak_tabs"] == 2
    assert out["details"][1]["peak_tabs"] == 4


def test_tabs_always_busy_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Tabs Always Busy" in text, rel
        assert "mixed kinds across tabs is expected" in text, rel
        assert "never raise the window" in text, rel


class FailingOnceSolver:
    """Fails each listed title once, then passes everything."""

    def __init__(self, fail_once):
        self.fail_once = set(fail_once)
        self.failed = set()

    async def __call__(self, page, item, direct_api=None):
        title = item["title"]
        # The failing item is deliberately slower, so a passing worker
        # grabs the next queued item first (a fresh tab); the failed
        # tab then finds the queue empty and keeps its tab.
        await asyncio.sleep(0.05 if title in self.fail_once and title not in self.failed else 0.01)
        if title in self.fail_once and title not in self.failed:
            self.failed.add(title)
            return {"title": title, "url": item["url"],
                    "status": "submitted", "passed": False}
        return {"title": title, "url": item["url"],
                "status": "submitted", "passed": True}


def _pool_items(n, prefix="Quiz"):
    return [{"title": f"{prefix} {i} [course-a]", "type": "quiz",
             "url": f"https://www.coursera.org/learn/course-a/quiz/{i}"}
            for i in range(1, n + 1)]


def test_pool_closes_tab_on_pass_and_opens_fresh_one(monkeypatch):
    """Tab lifecycle (2026-11-29): after an assignment passes, its
    tab closes and a fresh tab opens for the next item. 6 items on
    4 tabs: 3 helper tabs at start + 1 fresh one - the main tab
    takes one of the 2 remaining items itself (it never closes),
    so only 1 helper pass finds work queued = 4 pages opened; the
    pool closes them all at the end."""
    main_page = FakePage("https://www.coursera.org/specializations/test-spec")
    context = FakeContext(main_page)
    solver = FakeSolver()
    monkeypatch.setattr(co.CourseOrchestrator, "_solve_item_on_page", solver)
    orch = co.CourseOrchestrator(cdp_url="http://127.0.0.1:9222", max_concurrency=4)
    results = asyncio.run(orch._solve_items_with_pool(context, main_page, _pool_items(6)))
    assert len(results) == 6
    assert context.new_pages_opened == 4
    assert all(p.closed for p in context._extra)


def test_pool_keeps_tab_on_fail(monkeypatch):
    """Tab lifecycle (2026-11-29): a failed item keeps its tab for
    the retry - only a pass closes a tab. 5 items, 1 fails once:
    the first pass opens 3 helpers + 1 fresh tab (the first pass
    that finishes pulls the 5th item); the retry pass runs on the
    same pages and opens none."""
    main_page = FakePage("https://www.coursera.org/specializations/test-spec")
    context = FakeContext(main_page)
    solver = FailingOnceSolver(["Quiz 1 [course-a]"])
    monkeypatch.setattr(co.CourseOrchestrator, "_solve_item_on_page", solver)
    orch = co.CourseOrchestrator(cdp_url="http://127.0.0.1:9222", max_concurrency=4)
    results = asyncio.run(orch._solve_items_with_pool(context, main_page, _pool_items(5)))
    assert len(results) == 5
    assert context.new_pages_opened == 4


def test_spec_reports_auto_enrolled_courses(monkeypatch, tmp_path):
    """Auto-enroll (2026-11-29): a course whose crawl reports
    enrolled=True lands in the run result's auto_enrolled list."""
    a = {"title": "Course A", "slug": "course-a",
         "url": "https://www.coursera.org/learn/course-a"}
    q1 = {"title": "Quiz 1", "type": "quiz",
          "url": a["url"] + "/quiz/quiz-1", "locked": False}

    class EnrollingCrawler:
        def __init__(self, page=None):
            self.calls = 0

        async def crawl_specialization_courses(self, spec_url):
            return [a]

        async def crawl_course_assignments(self, course_slug_or_url, _allow_enroll=True):
            self.calls += 1
            if self.calls == 1:
                return {"course_slug": "course-a", "execution_plan": [dict(q1)],
                        "enrolled": True, "enrollment_blocked": None}
            return {"course_slug": "course-a", "execution_plan": [],
                    "enrolled": False, "enrollment_blocked": None}

    cache = tmp_path / "cache"
    out, context, orch = _run_spec_with_cache(
        monkeypatch, [a], {}, cache, FakeSolver(),
        crawler_factory=EnrollingCrawler)
    assert out["status"] == "completed"
    assert out["auto_enrolled"] == ["course-a"]


def test_auto_enroll_rule_and_close_tab_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Auto-Enroll Rule" in text, rel
        assert "Never pay, never enter card details" in text, rel
        assert "close its tab and open a fresh tab" in text, rel


def test_do_not_disturb_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Do Not Disturb Rule" in text, rel
        assert "it stays minimized" in text, rel
        assert "the user never opens a link" in text, rel


def test_capstone_project_rule_in_all_instruction_files():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Capstone Project Rule" in text, rel
        assert "never invent a video URL" in text, rel
        assert "real results" in text, rel
