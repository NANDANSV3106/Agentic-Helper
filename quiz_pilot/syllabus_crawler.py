"""
Autonomous Course Syllabus Crawler & Assessment Pipeline Planner.
Automatically discovers every quiz, programming assignment, and peer review in a course,
extracting status, grade weights, and URLs to generate a zero-touch execution plan.
"""

import re
import asyncio
from typing import List, Dict, Any, Optional

class SyllabusCrawler:
    """Crawls Coursera and LMS syllabi to extract complete assessment queues."""

    def __init__(self, page=None):
        self.page = page

    def set_page(self, page):
        self.page = page

    async def crawl_course_assignments(self, course_slug_or_url: str, _allow_enroll: bool = True) -> Dict[str, Any]:
        """
        Navigates to the course assignments table and extracts all items with status.
        """
        if not self.page:
            raise ValueError("No active browser page attached.")

        # Normalize URL to assignments view
        if "coursera.org" in course_slug_or_url:
            match = re.search(r"/learn/([^/?#]+)", course_slug_or_url)
            course_slug = match.group(1) if match else "course"
        else:
            course_slug = course_slug_or_url.strip("/ ")

        target_url = f"https://www.coursera.org/learn/{course_slug}/home/assignments"
        current_url = getattr(self.page, "url", "")

        if target_url not in current_url:
            await self.page.evaluate("(u) => window.location.href = u", target_url)

        # Wait reactively for assignments table to render without blind sleeps
        try:
            await self.page.wait_for_selector("[class*='css-1qd65r'], div[role='row'], table, div[role='table'], [data-testid='grade-item']", timeout=6000)
        except Exception:
            await asyncio.sleep(1.0)

        items = await self.page.evaluate('''() => {
            const results = [];
            const rows = Array.from(document.querySelectorAll('tr, div[role="row"], div[data-testid*="assignment"]'));
            
            rows.forEach(r => {
                const text = r.innerText || '';
                const linkEl = r.querySelector('a[href*="/learn/"]');
                if (!linkEl && !text.includes("Quiz") && !text.includes("Assignment") && !text.includes("Submission") && !text.includes("Review")) {
                    return;
                }
                
                const titleEl = r.querySelector('h3, h4, strong, a') || r;
                const title = titleEl ? titleEl.innerText.split('\\n')[0].trim() : '';
                const href = linkEl ? linkEl.href : '';
                
                let itemType = 'quiz';
                if (/programming/i.test(text) || /programming/i.test(href)) {
                    itemType = 'programming';
                } else if (/peer/i.test(text) || /peer/i.test(href) || /feedback/i.test(href)) {
                    itemType = 'peer';
                } else if (/review/i.test(text)) {
                    itemType = 'peer_review';
                }
                
                let status = 'not_attempted';
                if (/passed/i.test(text) || /success/i.test(text) || /100%/i.test(text)) {
                    status = 'passed';
                } else if (/submitted/i.test(text)) {
                    status = 'submitted';
                }
                // Locked items (Coursera gates them behind a prerequisite)
                // wait for a later pass; they never take a pool slot.
                let locked = /locked/i.test(text);
                const lockEl = r.querySelector('[aria-label*="lock" i], [data-testid*="lock" i]');
                if (lockEl) locked = true;
                
                let weight = '';
                const weightMatch = text.match(/(\\d+)%/);
                if (weightMatch) {
                    weight = weightMatch[1] + '%';
                }

                if (title && (href || text.includes("%") || text.includes("Due"))) {
                    results.push({
                        title: title,
                        type: itemType,
                        status: status,
                        locked: locked,
                        weight: weight,
                        url: href,
                        raw_text: text.replace(/\\s+/g, ' ').trim()
                    });
                }
            });
            return results;
        }''')

        # Deduplicate items by title
        deduped = []
        seen_titles = set()
        for it in items:
            t = it.get("title", "").strip()
            if t and t not in seen_titles:
                seen_titles.add(t)
                deduped.append(it)

        incomplete = [it for it in deduped if it["status"] not in ("passed", "submitted")]

        # Empty plan can mean "already done" - or "not enrolled": an
        # unenrolled course shows no assignments at all. Enroll (free
        # route only) and re-read the plan (2026-11-29). The re-crawl
        # runs with _allow_enroll=False, so this can recurse once.
        enrollment_blocked = None
        if not incomplete and _allow_enroll:
            res = await self.ensure_enrolled()
            if res.get("enrolled"):
                result = await self.crawl_course_assignments(course_slug_or_url, _allow_enroll=False)
                result["enrolled"] = True
                return result
            if res.get("reason") not in (None, "no-enroll-button"):
                enrollment_blocked = res.get("reason")

        return {
            "course_slug": course_slug,
            "total_items": len(deduped),
            "completed_count": len(deduped) - len(incomplete),
            "pending_count": len(incomplete),
            "all_items": deduped,
            "execution_plan": incomplete,
            "enrolled": False,
            "enrollment_blocked": enrollment_blocked
        }

    async def ensure_enrolled(self) -> Dict[str, Any]:
        """Enroll in this course if the page shows an Enroll button
        (2026-11-29, user request: a specialization run enrolls
        unenrolled courses itself, without the user enrolling by hand).

        Free route only: clicks Enroll, then Audit / Full Course, No
        Certificate when a choice dialog appears. NEVER pays: if
        enrollment asks for payment, it stops and reports
        payment-or-choice-needed. Returns {"enrolled": bool, ...}.
        """
        if not self.page:
            return {"enrolled": False, "reason": "no-page"}
        try:
            return await self.page.evaluate('''async () => {
                /* AGENTIC_ENROLL_FLOW */
                const sleep = (ms) => new Promise(r => setTimeout(r, ms));
                const findBtn = (re) => Array.from(document.querySelectorAll('button, a'))
                    .find(b => re.test((b.innerText || '').trim()));
                const enroll = findBtn(/enroll/i);
                if (!enroll || /unroll|unenroll/i.test(enroll.innerText || '')) {
                    return {enrolled: false, reason: 'no-enroll-button'};
                }
                enroll.click();
                await sleep(2000);
                const audit = findBtn(/audit/i) || findBtn(/full course, no certificate/i);
                if (audit) {
                    audit.click();
                    await sleep(2000);
                    return {enrolled: true, via: 'audit'};
                }
                const pay = /payment|add a card|card details/i.test(document.body.innerText || '');
                const still = findBtn(/^enroll/i);
                if (pay || still) {
                    return {enrolled: false, reason: 'payment-or-choice-needed'};
                }
                return {enrolled: true, via: 'direct'};
            }''')
        except Exception as e:
            return {"enrolled": False, "reason": f"error: {e}"}

    async def crawl_specialization_courses(self, spec_slug_or_url: str) -> List[Dict[str, str]]:
        """
        Crawls a Coursera Specialization page and extracts all child courses in sequence.
        Returns a list of dicts: [{"title": "Course Name", "slug": "course-slug", "url": "https://..."}]
        """
        if not self.page:
            raise ValueError("No active browser page attached.")

        if "coursera.org" in spec_slug_or_url:
            target_url = spec_slug_or_url
        else:
            clean_slug = spec_slug_or_url.strip("/ ")
            target_url = f"https://www.coursera.org/specializations/{clean_slug}"

        current_url = getattr(self.page, "url", "")
        if target_url not in current_url:
            await self.page.evaluate("(u) => window.location.href = u", target_url)

        try:
            await self.page.wait_for_selector("a[href*=\"/learn/\"], h3", timeout=6000)
        except Exception:
            await asyncio.sleep(1.0)

        courses = await self.page.evaluate('''() => {
            const courseLinks = Array.from(document.querySelectorAll('a[href*="/learn/"]'));
            const results = [];
            const seen = new Set();
            
            courseLinks.forEach(a => {
                const match = a.href.match(/\\/learn\\/([a-zA-Z0-9_-]+)/);
                if (match) {
                    const slug = match[1];
                    const cleanHref = "https://www.coursera.org/learn/" + slug;
                    if (!seen.has(cleanHref) && !slug.includes("home") && !slug.includes("welcome")) {
                        seen.add(cleanHref);
                        const heading = a.querySelector('h3, h4, strong') || a;
                        const title = heading ? heading.innerText.trim().split('\\n')[0] : slug;
                        results.push({
                            title: title,
                            slug: slug,
                            url: cleanHref
                        });
                    }
                }
            });
            return results;
        }''')
        return courses
