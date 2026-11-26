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

    async def crawl_course_assignments(self, course_slug_or_url: str) -> Dict[str, Any]:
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
            try:
                await self.page.goto(target_url, wait_until="domcontentloaded", timeout=15000)
            except Exception:
                try:
                    await self.page.evaluate("(u) => window.location.href = u", target_url)
                    await self.page.wait_for_load_state("domcontentloaded", timeout=10000)
                except Exception:
                    pass

        # Wait reactively for assignments table or links to render
        try:
            await self.page.wait_for_selector("a[href*='/assignment-submission/'], a[href*='/exam/'], a[href*='/quiz/'], [class*='css-1qd65r'], div[role='row'], table, div[role='table'], [data-testid='grade-item']", timeout=15000)
        except Exception:
            await asyncio.sleep(2.0)

        items = []
        for _attempt in range(3):
            try:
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
                if (/programming/i.test(href)) {
                    itemType = 'programming';
                } else if (/assignment-submission/i.test(href)) {
                    itemType = 'quiz';
                } else if (/programming/i.test(text)) {
                    itemType = 'programming';
                } else if (/peer/i.test(text) || /peer/i.test(href) || /feedback/i.test(href)) {
                    itemType = 'peer';
                } else if (/review/i.test(text)) {
                    itemType = 'peer_review';
                }
                
                let status = 'not_attempted';
                const lower = text.toLowerCase();
                if (lower.includes('passed') || lower.includes('success') || /\\b\\d+\\/\\d+\\s+reviewed\\b/.test(lower) || lower.includes('complete')) {
                    status = 'passed';
                } else if (lower.includes('submitted')) {
                    status = 'submitted';
                }
                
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
                        weight: weight,
                        url: href,
                        raw_text: text.replace(/\\s+/g, ' ').trim()
                    });
                }
            });
            return results;
        }''')
                break
            except Exception as e:
                if "destroyed" in str(e).lower() or "navigation" in str(e).lower():
                    await asyncio.sleep(1.5)
                    try:
                        await self.page.wait_for_load_state("domcontentloaded", timeout=8000)
                    except Exception:
                        pass
                else:
                    raise

        # Deduplicate items by title
        deduped = []
        seen_titles = set()
        for it in items:
            t = it.get("title", "").strip()
            if t and t not in seen_titles:
                seen_titles.add(t)
                deduped.append(it)

        incomplete = [it for it in deduped if it["status"] not in ("passed", "submitted")]

        return {
            "course_slug": course_slug,
            "total_items": len(deduped),
            "completed_count": len(deduped) - len(incomplete),
            "pending_count": len(incomplete),
            "all_items": deduped,
            "execution_plan": incomplete
        }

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
            try:
                await self.page.goto(target_url, wait_until="domcontentloaded", timeout=15000)
            except Exception:
                try:
                    await self.page.evaluate("(u) => window.location.href = u", target_url)
                    await self.page.wait_for_load_state("domcontentloaded", timeout=10000)
                except Exception:
                    pass

        try:
            await self.page.wait_for_selector("a[href*=\"/learn/\"], h3", timeout=6000)
        except Exception:
            await asyncio.sleep(1.0)

        courses = []
        for _attempt in range(3):
            try:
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
                break
            except Exception as e:
                if "destroyed" in str(e).lower() or "navigation" in str(e).lower():
                    await asyncio.sleep(1.5)
                    try:
                        await self.page.wait_for_load_state("domcontentloaded", timeout=8000)
                    except Exception:
                        pass
                else:
                    raise
        return courses
