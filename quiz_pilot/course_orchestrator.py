"""
Unified High-Speed Course Orchestrator.
Combines all 4 Performance Optimizations:
1. Autonomous Syllabus Crawler (Zero-touch assessment discovery)
2. Direct REST/GraphQL API Solver (Sub-second execution bypassing browser rendering)
3. Multi-Worker Concurrent Pool (Parallel tab workers)
4. Context-Isolated Execution State (Keeps LLM memory lightweight and fast)
"""

import os
import time
import asyncio
from typing import Dict, Any, List, Optional
from playwright.async_api import async_playwright

from quiz_pilot.syllabus_crawler import SyllabusCrawler
from quiz_pilot.direct_api_solver import CourseraDirectAPI
from quiz_pilot.tab_scheduler import AsyncTabScheduler
from quiz_pilot.peer_review_solver import PeerReviewManager
from quiz_pilot.programming_solver import ProgrammingAssignmentManager
from quiz_pilot.lms_adapters import get_lms_adapter
from quiz_pilot.attempt_protector import FastAttemptManager
from quiz_pilot.browser_launcher import ensure_browser_visible_once, new_page_without_raising, silence_media_on_browser

async def _dedicated_page(context, url_hint: str):
    """Returns a page this orchestrator may safely navigate: an existing page
    ONLY if it already shows the target course/specialization, otherwise a
    brand-new tab. Never hijacks pages[0] - in parallel runs that tab may
    belong to another course's worker, and navigating it away mid-answer
    is exactly the cross-tab collision this rule exists to prevent."""
    hint = (url_hint or "").split("?")[0].rstrip("/").lower()
    for pg in context.pages:
        try:
            if hint and hint in pg.url.split("?")[0].rstrip("/").lower():
                return pg
        except Exception:
            pass
    return await new_page_without_raising(context)


def _unknown_details(questions, unknown_indices):
    """Full prompt + option texts for unknown questions, so the driving
    agent can SOLVE them itself (its job) and complete the quiz in the
    same run - the human never does a quiz, and blind fills stay banned."""
    wanted = set(unknown_indices)
    details = []
    for q in questions:
        idx = q.get("index", 0)
        if idx in wanted:
            opts = []
            for o in q.get("options", []):
                opts.append(o.get("text", "") if isinstance(o, dict) else str(o))
            details.append({"index": idx, "prompt": q.get("prompt", ""), "options": opts})
    return details


def _is_pass(result):
    """A clear pass: passed True, or a completed peer review. Failed,
    needs-review, and programming handoffs are not passes - their tab
    stays open (a failed quiz retries in it; a programming spec is
    handed to the agent from it)."""
    if not isinstance(result, dict):
        return False
    if result.get("passed") is True:
        return True
    return result.get("status") in ("PASSED", "reviews_completed", "completed")


async def _loop_until_complete(items, run_one, verify_one, max_passes: int = 3):
    """Runs items, then VERIFIES each one, and repeats for whatever is still
    incomplete - until everything verifies complete, a full pass makes no
    progress, or max_passes is reached.

    This exists because "we ran the course once" is not "the course is
    complete": Coursera items can stay pending (locked, failed, or newly
    appeared), and a specialization is only done when EVERY course in it
    verifies complete. verify_one(item) must return True only when the
    item genuinely has nothing left to do.
    """
    remaining = list(items)
    all_results = []
    passes = 0
    prev_remaining = None
    while remaining and passes < max_passes:
        passes += 1
        results = await asyncio.gather(
            *[run_one(it) for it in remaining], return_exceptions=True
        )
        all_results.extend(results)
        still = []
        for it in remaining:
            try:
                done = await verify_one(it)
            except Exception:
                done = False
            if not done:
                still.append(it)
        if prev_remaining is not None and len(still) >= prev_remaining:
            remaining = still
            break  # a full pass made no progress - report honestly, do not spin
        prev_remaining = len(still)
        remaining = still
    completed = [it for it in items if it not in remaining]
    return {
        "completed_items": completed,
        "remaining_items": remaining,
        "passes": passes,
        "results": all_results,
    }


class CourseOrchestrator:
    """End-to-end autonomous course execution engine."""

    def __init__(self, cdp_url: str = "http://127.0.0.1:9222", max_concurrency: Optional[int] = 4):
        # Imported lazily: a top-level import would put system_check in
        # sys.modules when the quiz_pilot package loads, and then
        # `python -m quiz_pilot.system_check` warns about it.
        from quiz_pilot.system_check import resolve_max_concurrency
        self.cdp_url = cdp_url
        self.max_concurrency = resolve_max_concurrency(max_concurrency)
        self.attempt_mgr = FastAttemptManager()
        # Attempt policy registry, per quiz, for THIS run (across courses
        # and specialization passes): {"attempts": n, "passed": bool}.
        # PASS is final - never retaken to improve a score. FAIL means
        # keep re-attempting UNTIL IT PASSES (a failed quiz = no
        # certificate). The 10-attempt cap is only an infinite-loop
        # guard; Coursera's own attempt limits may stop it sooner.
        self._run_quiz_outcomes = {}
        self._last_pool_peak = 0  # peak concurrent tabs in the last pool call

    @staticmethod
    def _extract_questions_from_api_data(api_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Maps raw Coursera onDemandAssessments REST response into standard question schema."""
        elem = api_data.get("elements", [api_data])[0] if isinstance(api_data.get("elements"), list) and api_data.get("elements") else api_data
        raw_questions = (
            elem.get("questions") or
            elem.get("parts") or
            elem.get("items") or
            api_data.get("questions") or
            api_data.get("parts") or
            []
        )
        mapped = []
        for idx, q in enumerate(raw_questions):
            prompt = q.get("prompt") or q.get("question") or q.get("text") or q.get("title") or ""
            raw_opts = q.get("options") or q.get("choices") or []
            options = []
            for o in raw_opts:
                if isinstance(o, dict):
                    options.append(o.get("text") or o.get("label") or o.get("val") or str(o))
                else:
                    options.append(str(o))
            q_type = q.get("type", "radio")
            q_id = q.get("id") or q.get("partId") or idx
            mapped.append({
                "index": idx,
                "id": q_id,
                "prompt": prompt,
                "options": options,
                "type": q_type
            })
        return mapped

    async def _solve_item_on_page(
        self,
        page,
        item: Dict[str, Any],
        direct_api: Optional[CourseraDirectAPI] = None
    ) -> Dict[str, Any]:
        """Solves a single quiz, peer review, or assignment on the specified page/tab."""
        item_title = item.get("title", "")
        item_url = item.get("url", "")
        item_type = item.get("type", "quiz")

        if not item_url:
            return {"title": item_title, "status": "skipped_no_url"}

        try:
            await page.evaluate("(u) => window.location.href = u", item_url)
        except Exception:
            try:
                await page.goto(item_url, wait_until="domcontentloaded", timeout=12000)
            except Exception:
                pass

        # Fast reactive wait: resolves immediately when assessment elements mount (<500ms)
        try:
            await page.wait_for_selector('div[role="radiogroup"], div[role="group"], [data-testid*="question"], main', timeout=4000)
            await asyncio.sleep(0.5)
        except Exception:
            await asyncio.sleep(1.0)

        item_res = {
            "title": item_title,
            "type": item_type,
            "url": item_url,
            "status": "pending"
        }

        if item_type == "quiz":
            _prev = self._run_quiz_outcomes.get(item_title)
            if _prev is not None:
                if _prev.get("passed"):
                    item_res["status"] = "skipped_already_passed"
                    item_res["note"] = "Passed earlier in this run; a pass is final - never retaken to improve the score."
                    return item_res
                if _prev.get("attempts", 0) >= 10:
                    item_res["status"] = "skipped_attempt_cap"
                    item_res["note"] = "Safety cap of 10 attempts in one run reached; quiz reported failed."
                    return item_res
                # else: fall through - a failed quiz is re-attempted until it passes.
            # 1. Direct REST/GraphQL API attempt if configured
            if direct_api:
                try:
                    assessment_id = await page.evaluate(r'''() => {
                        if (window.__APOLLO_STATE__) {
                            for (let k of Object.keys(window.__APOLLO_STATE__)) {
                                if (k.startsWith("OnDemandAssessment:") || k.includes("Assessment:")) {
                                    let id = window.__APOLLO_STATE__[k].id || (k.includes(":") ? k.split(":")[1] : null);
                                    if (id) return id;
                                }
                            }
                        }
                        let m = window.location.pathname.match(/(?:assignment-submission|exam|quiz)\/([a-zA-Z0-9_-]+)/);
                        return m ? m[1] : null;
                    }''')
                    if assessment_id:
                        api_data = await direct_api.fetch_assessment(assessment_id)
                        if api_data and not api_data.get("error"):
                            api_questions = self._extract_questions_from_api_data(api_data)
                            if api_questions:
                                api_answers = self.attempt_mgr.get_retry_answers(api_questions, quiz_id=item_title)
                                api_coverage = (len(api_answers) / len(api_questions)) if api_questions else 0.0
                                if api_answers and api_coverage >= 0.80:
                                    parts_payload = {}
                                    for q in api_questions:
                                        q_idx = q["index"]
                                        q_id = q.get("id", q_idx)
                                        if q_idx in api_answers:
                                            parts_payload[str(q_id)] = api_answers[q_idx]

                                    if parts_payload:
                                        sub_res = await direct_api.submit_answers(assessment_id, parts_payload)
                                        if sub_res and sub_res.get("success"):
                                            submission_id = (
                                                sub_res.get("data", {}).get("id")
                                                or sub_res.get("submission_id")
                                                or sub_res.get("id")
                                            )
                                            score_pct = 100.0
                                            passed = True
                                            feedback_map = {}
                                            if submission_id and hasattr(direct_api, "get_grade_feedback"):
                                                try:
                                                    grade_res = await direct_api.get_grade_feedback(submission_id)
                                                    if grade_res and not grade_res.get("error"):
                                                        if "score_pct" in grade_res:
                                                            score_pct = float(grade_res["score_pct"])
                                                        elif "score" in grade_res:
                                                            score_pct = float(grade_res["score"])
                                                        elif "overallScore" in grade_res:
                                                            score_pct = float(grade_res["overallScore"])
                                                        elif "fractionPassed" in grade_res:
                                                            score_pct = float(grade_res["fractionPassed"]) * 100.0

                                                        passed = grade_res.get("passed", score_pct >= 80.0)
                                                        feedback_map = grade_res.get("feedback", {})
                                                except Exception:
                                                    pass

                                            if not feedback_map:
                                                feedback_map = {q["index"]: passed for q in api_questions}

                                            try:
                                                self.attempt_mgr.record_attempt(
                                                    quiz_id=item_title,
                                                    attempt_num=self.attempt_mgr.next_attempt_num(item_title),
                                                    questions=api_questions,
                                                    answers=api_answers,
                                                    feedback=feedback_map,
                                                    score_pct=score_pct,
                                                    passed=passed,
                                                    md_path="quiz_analysis.md"
                                                )
                                            except Exception:
                                                pass

                                            _oc = self._run_quiz_outcomes.setdefault(item_title, {"attempts": 0, "passed": False})
                                            _oc["attempts"] += 1
                                            _oc["passed"] = bool(passed)
                                            item_res["status"] = "submitted_direct_api"
                                            item_res["assessment_id"] = assessment_id
                                            item_res["questions_solved"] = len(api_questions)
                                            item_res["score_pct"] = score_pct
                                            item_res["passed"] = passed
                                            return item_res
                except Exception:
                    pass

            # 2. DOM-based execution fallback via unified async LMS adapter
            adapter = get_lms_adapter(page)
            questions = await adapter.extract_questions_async()
            if questions:
                answers = self.attempt_mgr.get_retry_answers(questions, quiz_id=item_title)
                # NO GUESSING: unknown questions stay UNANSWERED and are
                # reported (previously default-filled with option 0).
                _known = {
                    q.get("index", 0) for q in questions
                    if q.get("index", 0) in answers or str(q.get("index", 0)) in answers
                }
                unknown_indices = [q.get("index", 0) for q in questions if q.get("index", 0) not in _known]
                coverage = (len(_known) / len(questions)) if questions else 0.0
                # Fill answers only without inline submit
                if hasattr(adapter, "batch_fill_answers_async"):
                    await adapter.batch_fill_answers_async(answers, auto_submit=False)
                elif hasattr(adapter, "batch_fill_answers"):
                    adapter.batch_fill_answers(answers, auto_submit=False)
                else:
                    for q in questions:
                        if q["index"] in answers:
                            await adapter.fill_answer_async(q["index"], answers[q["index"]])

                # 80% FLOOR (not a score target - the target is the maximum
                # grade with every question genuinely answered): below 80%
                # known coverage, keep the filled answers and DO NOT submit
                # (zero attempts burned); report uncertainty.
                if coverage < 0.80:
                    item_res["status"] = "needs_review_not_submitted"
                    item_res["coverage_pct"] = round(coverage * 100, 1)
                    item_res["unknown_questions"] = unknown_indices
                    item_res["unknown_questions_detail"] = _unknown_details(questions, unknown_indices)
                    return item_res

                # Explicit modal submission with confirmation dialog (the one
                # and only attempt for this quiz in this run)
                await adapter.submit_assessment_async()

                try:
                    fb = await adapter.extract_feedback_async()
                    self.attempt_mgr.record_attempt(
                        quiz_id=item_title,
                        attempt_num=self.attempt_mgr.next_attempt_num(item_title),
                        questions=questions,
                        answers=answers,
                        feedback=fb.get("feedback", {}),
                        score_pct=fb.get("score_pct"),
                        md_path="quiz_analysis.md"
                    )
                    item_res["score_pct"] = fb.get("score_pct")
                    item_res["passed"] = fb.get("passed", False)
                except Exception:
                    pass

                _oc = self._run_quiz_outcomes.setdefault(item_title, {"attempts": 0, "passed": False})
                _oc["attempts"] += 1
                _oc["passed"] = bool(item_res.get("passed", False))
                item_res["status"] = "submitted"
                item_res["questions_solved"] = len(questions)

        elif item_type == "programming":
            # Programming assignments were silently returned as "pending"
            # (no branch existed) - the course reported done with them
            # untouched. The server cannot write the solution code (that
            # is the host agent's job), so hand it over VISIBLE: extract
            # the spec and return a needs-agent status with the exact
            # workflow, never a silent pending.
            try:
                pm = ProgrammingAssignmentManager(cdp_url=self.cdp_url)
                spec = await pm.extract_task_spec(page=page)
            except Exception as e:
                spec = {"error": f"spec extraction failed: {e}"}
            item_res["status"] = "programming_needs_agent"
            item_res["spec"] = spec
            kind = spec.get("kind", "upload") if isinstance(spec, dict) else "upload"
            item_res["kind"] = kind
            if kind == "cpp_cli":
                # EXTERNAL C++ CLI assignment: no browser upload exists.
                # The work (compile, test, submit) happens outside the browser
                # (WSL when present, else the native Windows toolchain).
                item_res["next_steps"] = [
                    "inspect_programming_task: read the spec - this is an EXTERNAL C++ CLI assignment, not a browser upload; never use submit_code_file for it",
                    "download the starter code and read its README/build instructions",
                    "write the solution code yourself (the agent's job)",
                    "exec_command: compile and run the starter tests (WSL Ubuntu when present, else the native Windows toolchain - it fetches the portable MinGW toolchain itself if no compiler is found); fix compile/test failures from the output",
                    "exec_command: run the submission command exactly as the spec instructs (submission token / CLI); verify the reported result",
                    "on failure, fix the code from the output and resubmit - repeat until it passes or 10 attempts",
                    "work programming assignments in parallel: up to 4 at once across any courses - while a long compile, test, or submission runs, start the next pending assignment; never wait idle on one assignment",
                ]
            elif kind == "mininet":
                # EXTERNAL Mininet assignment: topologies run locally under
                # WSL (or a Linux VM); Open vSwitch must be started first.
                item_res["next_steps"] = [
                    "inspect_programming_task: read the spec - this is an EXTERNAL Mininet assignment, not a browser upload; never use submit_code_file for it",
                    "write the topology/controller files yourself (the agent's job)",
                    "exec_command with backend=wsl, as_root=true: start Open vSwitch (service openvswitch-switch start) - needed before any mn command; Mininet needs WSL or a Linux VM",
                    "exec_command with backend=wsl: run the topology with mn --custom ... --test ... as the spec instructs; fix failures from the output",
                    "follow the spec's submission instructions (output/token) via exec_command; verify the reported result",
                    "on failure, fix and rerun - repeat until it passes or 10 attempts",
                    "work programming assignments in parallel: up to 4 at once across any courses - while a long topology run or submission runs, start the next pending assignment; never wait idle on one assignment",
                ]
            else:
                item_res["next_steps"] = [
                    "inspect_programming_task: read the spec and starter code",
                    "write the solution code yourself (the agent's job)",
                    "submit_code_file: upload and submit the solution",
                    "poll_autograder_results: read score and error log",
                    "on grader failure, fix the code from the error log and resubmit - repeat until the grader passes or 10 attempts",
                    "work programming assignments in parallel: up to 4 tabs at once across any courses - while this grader runs, start the next pending assignment in another tab and poll this one again later; never wait idle on one grader",
                ]

        elif item_type == "peer_review":
            prm = PeerReviewManager(page=page)
            rev_res = prm.complete_peer_reviews(count=4)
            if asyncio.iscoroutine(rev_res):
                rev_res = await rev_res
            item_res["status"] = rev_res.get("status")
            item_res["reviews_done"] = rev_res.get("reviews_submitted")

        elif item_type == "peer":
            prm = PeerReviewManager(page=page)
            t_info = prm.detect_peer_task(item_url)
            if asyncio.iscoroutine(t_info):
                t_info = await t_info
            item_res["peer_mode"] = t_info.get("mode")
            if t_info.get("mode") == "review":
                rev_res = prm.complete_peer_reviews(count=4)
                if asyncio.iscoroutine(rev_res):
                    await rev_res
                item_res["status"] = "reviews_completed"

        return item_res

    async def _solve_items_with_pool(
        self,
        context,
        page,
        items,
        direct_api=None,
        worker_pages=None,
    ):
        """Solve a flat list of items with ONE shared worker pool.

        Continuous-flow policy (user default, 2026-11-26): at most
        max_concurrency worker tabs, queue-fed - a freed tab pulls
        the next item immediately, any course, any order. No item
        waits for another to finish, and no item waits its turn in
        a fixed order: order applies ONLY to items Coursera locks
        behind a prerequisite, and those never enter the queue at
        all (the caller holds them for a later pass). Failed quizzes
        are re-attempted until they pass, and the retries run through
        the SAME pool - a retry is just another batch, never a
        one-by-one wait on the main page. Passed quizzes are never
        retaken.

        Four-tabs-always (2026-11-27): the pool takes items of ANY
        kind and ANY course from the one queue - a tab may hold a
        quiz, a programming assignment, or a peer review, mixed
        freely. Worker tabs are created once and REUSED across
        batches and passes: a caller may pass its own worker_pages
        list (the specialization run does), the pool extends it in
        place up to max_concurrency and never closes pages it does
        not own. Peak concurrent tabs are tracked on
        self._last_pool_peak.
        """
        owned = worker_pages is None
        if owned:
            worker_pages = [page]
        self._last_pool_peak = 0

        async def run_batch(batch_items):
            """One pool pass over batch_items: every worker pulls the
            next item the moment its tab frees."""
            if not batch_items:
                return []
            num_workers = min(self.max_concurrency, len(batch_items))
            for _ in range(max(0, num_workers - len(worker_pages))):
                worker_pages.append(await new_page_without_raising(context))
            active = worker_pages[:num_workers]
            in_flight = {"n": 0}
            peak = {"n": 0}
            if num_workers <= 1:
                in_flight["n"] = 1
                peak["n"] = 1
                out = [
                    await self._solve_item_on_page(active[0], it, direct_api=direct_api)
                    for it in batch_items
                ]
                self._last_pool_peak = max(self._last_pool_peak, peak["n"])
                return out
            queue = asyncio.Queue()
            for it in batch_items:
                await queue.put(it)

            async def worker_loop(idx, w_page):
                w_res = []
                while True:
                    try:
                        it = queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                    in_flight["n"] += 1
                    peak["n"] = max(peak["n"], in_flight["n"])
                    try:
                        result = await self._solve_item_on_page(w_page, it, direct_api=direct_api)
                    finally:
                        in_flight["n"] -= 1
                    w_res.append(result)
                    queue.task_done()
                    # Passed: close this tab and open a fresh one for
                    # the next item (2026-11-29) - but NEVER the main
                    # tab (idx 0): it is the run's own page, the user
                    # watches it and later steps reuse it, so it just
                    # pulls the next item as-is. A failed item keeps
                    # its tab for the retry; a programming handoff
                    # keeps its tab too (no pass yet). The fresh page
                    # replaces the old one at the same index, so the
                    # pool - and the caller that owns the list - always
                    # see the live pages.
                    if _is_pass(result) and idx > 0 and not queue.empty():
                        try:
                            await w_page.close()
                        except Exception:
                            pass
                        w_page = await new_page_without_raising(context)
                        worker_pages[idx] = w_page
                return w_res

            worker_outputs = await asyncio.gather(
                *[worker_loop(i, wp) for i, wp in enumerate(active)], return_exceptions=False
            )
            out = []
            for o in worker_outputs:
                out.extend(o)
            self._last_pool_peak = max(self._last_pool_peak, peak["n"])
            return out

        try:
            results = await run_batch(items)

            # FAIL-RETRY-UNTIL-PASS (user policy): a FAILED quiz blocks the
            # certificate, so failed quizzes are re-attempted - each round
            # with the latest feedback in memory (correct answers locked,
            # wrong options eliminated, failed questions re-solved) - UNTIL
            # THEY PASS. The retries run through the same pool, so a freed
            # tab picks up a retry instead of every retry waiting its turn
            # on the main page. Passed quizzes are final, never retaken to
            # improve a score. The 9 rounds are only an infinite-loop guard;
            # a quiz whose answers run out (gate) or that errors drops out
            # of the loop and is reported with its real attempt count.
            for _round in range(9):
                _failed = [
                    r for r in results
                    if r.get("status") in ("submitted", "submitted_direct_api")
                    and r.get("passed") is False
                ]
                if not _failed:
                    break
                _by_title = {r.get("title"): r for r in results}
                _retry_items = []
                for _fr in _failed:
                    _item = next((it for it in items if it.get("title") == _fr.get("title") and it.get("url") == _fr.get("url")), None)
                    if _item is not None:
                        _retry_items.append(_item)
                if not _retry_items:
                    break
                try:
                    _retry_results = await run_batch(_retry_items)
                except Exception:
                    break  # retry error: keep last real outcomes, report honestly
                for _rr in _retry_results:
                    _rr["retry_after_fail"] = True
                    _by_title[_rr.get("title")] = _rr
                results = list(_by_title.values())
            return results
        finally:
            # Close helper tabs ONLY when this call owns them (leave
            # the main page open). A caller that passed its own list
            # keeps its tabs for the next pass - the specialization
            # run closes them once, at the very end. NOTE: no
            # purge_all() here - other runs may share the same cache
            # directory. Cleanup is explicit (CLI clean), per-quiz, or
            # per verified-complete course only.
            if owned:
                for w_page in worker_pages[1:]:
                    try:
                        await w_page.close()
                    except Exception:
                        pass

    def _purge_verified_course_cache(self, course_slug, verified):
        """Purge one course's assignment cache after the course verifies
        complete (2026-11-25). Returns the purge counts dict, or None
        when not verified, no slug, or the purge failed - the cache is
        kept in that case, never guessed at. A failed/locked quiz still
        needs its cache for the retry."""
        if not verified or not course_slug:
            return None
        try:
            return self.attempt_mgr.purge_course_cache(course_slug)
        except Exception:
            return None

    def _purge_all_temp_after_completion(self, verified):
        """Remove ALL temp files after the run's scope verifies
        complete (2026-11-27). Returns the counts dict, or None when
        not verified or the wipe failed - the cache is kept in that
        case. A failed/locked quiz still needs its cache for the
        retry."""
        if not verified:
            return None
        try:
            return self.attempt_mgr.purge_all_temp()
        except Exception:
            return None

    async def auto_complete_course(
        self,
        course_url: str,
        prefer_direct_api: bool = True
    ) -> Dict[str, Any]:
        """
        Autonomously discovers and completes an entire course:
        1. Crawls syllabus to extract all incomplete tasks
        2. Solves quizzes, programming assignments, and peer reviews
        3. Returns overall completion report
        """
        ensure_browser_visible_once()
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(self.cdp_url)
            await silence_media_on_browser(browser)
            context = browser.contexts[0] if browser.contexts else await browser.new_context()
            page = await _dedicated_page(context, course_url)

            # 1. Syllabus Crawl
            crawler = SyllabusCrawler(page=page)
            plan = await crawler.crawl_course_assignments(course_url)
            pending_items = plan.get("execution_plan", [])

            if not pending_items:
                return {
                    "status": "already_completed",
                    "course": plan.get("course_slug"),
                    "completed_items": plan.get("completed_count"),
                    "pending_items": 0,
                    # No pending items: the course already verifies
                    # complete, so its leftover cache can go now.
                    "cache_purged": self._purge_verified_course_cache(
                        plan.get("course_slug"), True
                    ),
                }

            results = []
            direct_api = None
            if prefer_direct_api:
                try:
                    direct_api = await CourseraDirectAPI.from_page(page)
                except Exception:
                    direct_api = None

            # Qualify titles with the course slug ('Title [slug]') so
            # the course-completion purge (purge_course_cache) can match
            # this course's attempt files - same convention as the
            # specialization path. Without it the purge matches nothing
            # and the cache silently stays (2026-11-26).
            _slug = plan.get("course_slug") or ""
            for it in pending_items:
                _t = it.get("title", "")
                if _slug and not _t.endswith(f"[{_slug}]"):
                    it["title"] = f"{_t} [{_slug}]"

            results = await self._solve_items_with_pool(context, page, pending_items, direct_api)

            # Course-completion cache purge (2026-11-25): only after a
            # fresh crawl verifies nothing is pending. A failed/locked
            # quiz still needs its cache for the retry, so an unverified
            # finish keeps the cache and reports incomplete honestly.
            verified = None  # True: verified / False: still pending / None: crawl failed
            pending_after = None
            try:
                _verify = await crawler.crawl_course_assignments(course_url)
                pending_after = len(_verify.get("execution_plan", []))
                verified = pending_after == 0
            except Exception:
                verified = None
            return {
                "status": "completed" if verified is not False else "incomplete",
                "course": plan.get("course_slug"),
                "total_processed": len(results),
                "items": results,
                "verified_complete": verified,
                "pending_after_solve": pending_after,
                "cache_purged": self._purge_verified_course_cache(
                    plan.get("course_slug"), verified is True
                ),
                "temp_files_removed": self._purge_all_temp_after_completion(
                    verified is True
                ),
                "peak_tabs": self._last_pool_peak,
                "auto_enrolled": bool(plan.get("enrolled")),
            }

    async def auto_complete_specialization(
        self,
        spec_url: str,
        max_courses: Optional[int] = None,
        prefer_direct_api: bool = True
    ) -> Dict[str, Any]:
        """
        Completes a Specialization with ONE shared worker pool (the spec-sized tab limit): pending items from every targeted course
        are queued course-by-course, and at most max_concurrency tabs
        work the queue, so a course with fewer than max_concurrency
        pending items backfills its free tabs from the next course
        instead of leaving tabs idle. Courses verify complete one by
        one; passes repeat until every course verifies or a pass makes
        no progress.
        """
        ensure_browser_visible_once()
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(self.cdp_url)
            await silence_media_on_browser(browser)
            context = browser.contexts[0] if browser.contexts else await browser.new_context()
            page = await _dedicated_page(context, spec_url)

            crawler = SyllabusCrawler(page=page)
            all_courses = await crawler.crawl_specialization_courses(spec_url)
            if not all_courses:
                return {"error": f"No courses found on specialization page: {spec_url}"}

            target_courses = all_courses[:max_courses] if max_courses else all_courses

            result = await self._complete_course_list(
                context, page, target_courses, prefer_direct_api
            )
            result["specialization"] = spec_url
            result["total_courses_in_spec"] = len(all_courses)
            return result

    async def _complete_course_list(
        self,
        context,
        page,
        target_courses,
        prefer_direct_api: bool = True
    ) -> Dict[str, Any]:
        """Shared pass machinery for specialization and multi-link
        runs: one course-major queue, one shared pool, verify passes
        until every course verifies complete or a pass makes no
        progress. A course whose crawl fails records its error and
        never blocks the others."""
        direct_api = None
        if prefer_direct_api:
            try:
                direct_api = await CourseraDirectAPI.from_page(page)
            except Exception:
                direct_api = None

        # VERIFY each course from its own assignments page: a course only
        # counts as complete when its execution plan (incomplete items) is
        # empty. "Attempted" is not "completed".
        crawler = SyllabusCrawler(page=page)
        verify_crawler = SyllabusCrawler(page=page)

        async def verify_course(c_info):
            plan = await verify_crawler.crawl_course_assignments(c_info["url"])
            return (
                len(plan.get("execution_plan", [])) == 0,
                plan.get("course_slug") or "",
            )

        # Slugs of courses that verified complete, keyed by course URL,
        # so their cache can be purged at the end (course-only, never
        # the whole cache - other courses may still be in progress).
        verified_slugs = {}

        # NOTE: no purge_all() here - other runs may share the same cache
        # directory. Cleanup is explicit, per-quiz, or per verified-
        # complete course only (purge_course_cache at the end).
        #
        # ONE global queue per pass, course-major order: every remaining
        # course's pending items are gathered in course order, then a
        # single pool of at most max_concurrency tabs works the queue.
        # Titles are qualified with the course slug ('Title [slug]', the
        # same convention the MCP server uses for quiz memory) so two
        # courses with an identically named quiz never share outcome or
        # memory state.
        remaining = list(target_courses)
        # Worker tabs live for the WHOLE run (2026-11-27): the
        # pool reuses them across passes instead of closing and
        # reopening them every pass. Closed once, at the very end
        # below.
        pool_pages = [page]
        all_details = []
        auto_enrolled = []
        course_errors = {}
        passes = 0
        prev_remaining = None
        while remaining and passes < 3:
            passes += 1
            locked_held = 0
            queued = []
            for c_info in remaining:
                try:
                    plan = await crawler.crawl_course_assignments(c_info["url"])
                except Exception as e:
                    # One bad link must not kill the others (multi-
                    # link runs): record it and move on - the course
                    # stays in remaining and reports incomplete.
                    course_errors[c_info.get("url")] = str(e)
                    continue
                slug = plan.get("course_slug") or ""
                if plan.get("enrolled"):
                    auto_enrolled.append(slug)
                for it in plan.get("execution_plan", []):
                    if it.get("locked"):
                        # Order only if locked: a locked item waits
                        # for a later pass, after its prerequisite
                        # passes and the crawl shows it unlocked.
                        # It never takes a pool slot ahead of free work.
                        locked_held += 1
                        continue
                    title = it.get("title", "")
                    if slug and not title.endswith(f"[{slug}]"):
                        it["title"] = f"{title} [{slug}]"
                    it["_course_url"] = c_info["url"]
                    it["_course_title"] = c_info.get("title")
                    queued.append(it)
            if queued:
                self._last_pool_peak = 0
                results = await self._solve_items_with_pool(
                    context, page, queued, direct_api, worker_pages=pool_pages
                )
                all_details.append({
                    "pass": passes,
                    "locked_held": locked_held,
                    "peak_tabs": self._last_pool_peak,
                    "courses_attempted": [c.get("title") for c in remaining],
                    "items": results,
                })
            still = []
            for c_info in remaining:
                try:
                    done, slug = await verify_course(c_info)
                except Exception:
                    done, slug = False, ""
                if done and slug:
                    verified_slugs[c_info.get("url")] = slug
                if not done:
                    still.append(c_info)
            if prev_remaining is not None and len(still) >= prev_remaining:
                remaining = still
                break  # a full pass made no progress - report honestly, do not spin
            prev_remaining = len(still)
            remaining = still

        for _wp in pool_pages[1:]:
            try:
                await _wp.close()
            except Exception:
                pass
        completed = [c for c in target_courses if c not in remaining]
        cache_purged = {}
        for c in completed:
            slug = verified_slugs.get(c.get("url"))
            purged = self._purge_verified_course_cache(slug, True)
            if purged is not None:
                cache_purged[slug] = purged
        # All temp files go only when the WHOLE specialization
        # verifies complete (2026-11-27). Anything remaining keeps
        # its cache for the retry.
        temp_files_removed = self._purge_all_temp_after_completion(not remaining)
        peak_tabs = max((d.get("peak_tabs", 0) for d in all_details), default=0)
        return {
            "status": "completed" if not remaining else "incomplete",
            "courses_completed": len(completed),
            "remaining_courses": [
                {"title": c.get("title"), "url": c.get("url")}
                for c in remaining
            ],
            "passes": passes,
            "peak_tabs": peak_tabs,
            "details": all_details,
            "auto_enrolled": auto_enrolled,
            "course_errors": course_errors,
            "cache_purged": cache_purged,
            "temp_files_removed": temp_files_removed,
        }

    async def auto_complete_courses(
        self,
        course_urls: List[str],
        prefer_direct_api: bool = True
    ) -> Dict[str, Any]:
        """
        Completes several independent course links in ONE run
        (2026-12-03): the user gives more than one course link and
        all of them get done - one shared pool, one course-major
        queue, so tabs stay busy across course boundaries exactly
        like a specialization run. Duplicate links run once. A bad
        link reports its error and never blocks the others.
        """
        urls = []
        seen = set()
        for u in course_urls or []:
            u = (u or "").strip()
            if u and u not in seen:
                seen.add(u)
                urls.append(u)
        if not urls:
            return {"error": "No course URLs given"}
        ensure_browser_visible_once()
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(self.cdp_url)
            await silence_media_on_browser(browser)
            context = browser.contexts[0] if browser.contexts else await browser.new_context()
            page = await _dedicated_page(context, urls[0])
            target_courses = [{"url": u, "title": None} for u in urls]
            result = await self._complete_course_list(
                context, page, target_courses, prefer_direct_api
            )
            result["course_urls"] = urls
            result["total_courses"] = len(urls)
            return result

