"""Auto-enroll crawler tests (2026-11-29).

An unenrolled course shows NO assignments at all, so an empty
plan is the trigger: the crawler enrolls (free route only) and
re-reads the plan. It must never pay, and it must not enroll when
the plan already has items.
"""
import asyncio

from quiz_pilot.syllabus_crawler import SyllabusCrawler


class FakeCrawlerPage:
    """Mimics the Playwright page the crawler drives: evaluate()
    answers by script marker, wait_for_selector is a no-op."""

    def __init__(self, url, extract_outcomes, enroll_outcomes):
        self.url = url
        self._extract = list(extract_outcomes)
        self._enroll = list(enroll_outcomes)
        self.enroll_calls = 0
        self.extract_calls = 0

    async def evaluate(self, script, arg=None):
        if "window.location.href" in script:
            self.url = arg
            return None
        if "AGENTIC_ENROLL_FLOW" in script:
            self.enroll_calls += 1
            return self._enroll.pop(0)
        self.extract_calls += 1
        return self._extract.pop(0)

    async def wait_for_selector(self, selector, timeout=None):
        return True


def _item(n):
    return {"title": f"Quiz {n}", "type": "quiz", "status": "not_attempted",
            "locked": False, "weight": "10%", "url": f"https://www.coursera.org/learn/course-a/quiz/{n}",
            "raw_text": f"Quiz {n} 10% Due"}


def test_unenrolled_course_enrolls_and_plan_reappears():
    page = FakeCrawlerPage(
        "https://www.coursera.org/learn/course-a/home/assignments",
        extract_outcomes=[[], [_item(1), _item(2)]],
        enroll_outcomes=[{"enrolled": True, "via": "audit"}],
    )
    crawler = SyllabusCrawler(page=page)
    plan = asyncio.run(crawler.crawl_course_assignments("course-a"))
    assert plan["enrolled"] is True
    assert plan["enrollment_blocked"] is None
    assert len(plan["execution_plan"]) == 2
    assert page.enroll_calls == 1


def test_enrollment_blocked_by_payment_is_reported_not_paid():
    page = FakeCrawlerPage(
        "https://www.coursera.org/learn/course-a/home/assignments",
        extract_outcomes=[[]],
        enroll_outcomes=[{"enrolled": False, "reason": "payment-or-choice-needed"}],
    )
    crawler = SyllabusCrawler(page=page)
    plan = asyncio.run(crawler.crawl_course_assignments("course-a"))
    assert plan["enrolled"] is False
    assert plan["enrollment_blocked"] == "payment-or-choice-needed"
    assert plan["execution_plan"] == []


def test_already_enrolled_empty_plan_does_not_enroll():
    page = FakeCrawlerPage(
        "https://www.coursera.org/learn/course-a/home/assignments",
        extract_outcomes=[[]],
        enroll_outcomes=[{"enrolled": False, "reason": "no-enroll-button"}],
    )
    crawler = SyllabusCrawler(page=page)
    plan = asyncio.run(crawler.crawl_course_assignments("course-a"))
    assert plan["enrolled"] is False
    assert plan["enrollment_blocked"] is None
    assert page.enroll_calls == 1


def test_plan_with_items_never_touches_enroll():
    page = FakeCrawlerPage(
        "https://www.coursera.org/learn/course-a/home/assignments",
        extract_outcomes=[[_item(1)]],
        enroll_outcomes=[],
    )
    crawler = SyllabusCrawler(page=page)
    plan = asyncio.run(crawler.crawl_course_assignments("course-a"))
    assert plan["enrolled"] is False
    assert len(plan["execution_plan"]) == 1
    assert page.enroll_calls == 0
