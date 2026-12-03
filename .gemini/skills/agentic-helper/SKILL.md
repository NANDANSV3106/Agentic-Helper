---
name: agentic-helper
description: Universal LMS and Web Assessment Automation Engine. Automatically bootstraps dependencies, launches browser with remote debugging port 9222, connects to Coursera/Canvas, waits for login if needed, extracts questions, solves domain/graph/theory problems, and submits quizzes across Coursera, Canvas, Moodle, Blackboard, Google Forms, and custom web assessments. Supports multi-tab parallel workers. Use whenever the user types /agentic-helper, /agentic-helper multiworker, "solve quiz", "complete assessment", "do coursera quiz", "automate exam", or asks the agent to autonomously complete an online assessment.
---

# Agentic-Helper: Autonomous LMS Assessment Engine

When invoked (via `/agentic-helper`, course URLs, or assessment requests), take **100% autonomous end-to-end responsibility**. 
The human user does **NOT** need to run any terminal commands or install anything manually.

> [!CAUTION]
> **IMMUTABLE ENGINE LAW: ZERO SCRATCH PYTHON FILES**
> Agents must **NEVER** write one-off Python scripts (e.g. `solve_hw1.py`, `quiz.py`, `check.py`, `dump.py`) to disk!
> The entire engine is already pre-built in `quiz_pilot`. All operations must execute **in-memory** directly via Playwright CDP, `CourseraAdapter`, `FastAttemptManager`, or native MCP tools. The repository must remain completely pristine.

> [!IMPORTANT]
> **MANDATORY PARALLEL MULTI-TAB DISPATCH DIRECTIVE (ALL AGENTS & PLATFORMS)**
> Whenever `/agentic-helper` is invoked on Windows, macOS, or Linux, **NEVER solve sequentially one-by-one in a single tab!**
> Agents **MUST** inspect the course type and immediately execute multi-tab parallel workers:
> - **Tab Limit Rule (DEFAULT):** Never more than the system_check recommendation (at most 8 tabs). Work one course at a time: fill all the recommended tabs with that course's pending quizzes (if it has fewer, run them all together); if the course has fewer pending quizzes than the limit, pull the next course's pending quizzes into the free tabs so the recommended number stay busy whenever work exists. The engine (`smart_multiworker` / `auto_complete_specialization`) does this by default — use it, never hand-drive tabs one by one, and never open one tab per course.
> - **Single Course (`/learn/<slug>`)**: Open **different module assignments in separate browser tabs simultaneously** (Week 1, Week 2, Week 3, Week 4 Quizzes) and complete all modules in parallel concurrently!
> - **Universal 1-Line Execution**: `smart_multiworker_sync(max_concurrency=4)` (or MCP `smart_multiworker()`, or CLI `agentic-helper multiworker --concurrency 4`). Specializations must finish in under 30 minutes!

---

## ⚡ Zero-Touch Autonomous Execution Protocol

### Phase 0: Self-Healing Environment Setup (Run Silently)
Before anything else, verify that required dependencies exist. If not, install them in the background without asking the user:
```bash
python3 -c "import playwright" 2>/dev/null || (pip install -e . && python3 -m playwright install chromium)
# On Windows:
python -c "import playwright" 2>nul || (pip install -e . && python -m playwright install chromium)
```

---

### Phase 1: Autonomous Browser Launch & URL Navigation
Check if the debugging browser is running. If not, **launch it automatically**:
```python
from quiz_pilot.browser_launcher import ensure_browser, is_browser_running

# Launch Chrome/Edge with port 9222 and open target URL (or default Coursera)
# Cross-platform: Windows, Linux, and macOS. Automatically navigates if browser is already open!
course_url = "<URL_PROVIDED_BY_USER_OR_COURSERA>"
ensure_browser(url=course_url, port=9222)
```
*(Or use native MCP tool `launch_browser(url=course_url)` if MCP is active.)*

**Browser Launch Rule (Windows):** Launch the browser ONLY via the MCP `launch_browser` tool (or `ensure_browser(...)` in Python). If a terminal command is truly unavoidable, run exactly `python -m quiz_pilot.browser_launcher "<URL>"`. NEVER launch through PowerShell/cmd chains and never invoke `launch_browser_windows.bat` from a shell - antivirus blocks nested-shell launches as a "malicious command line" and the browser then never opens. The .bat exists for the USER to double-click only.
**Browser Lifetime Rule (Windows):** A browser launched from an IDE terminal may be killed by Windows the instant the launching command exits (job-object kill-on-close), so a launch can report success yet the very next command gets ECONNREFUSED on port 9222 with no window ever appearing. Launch ONLY via the MCP `launch_browser` tool, whose server process lives for the whole session, so the browser survives. NEVER re-launch in a loop to diagnose a dead browser, and NEVER launch raw `chrome.exe` from a shell. The launcher escapes the job itself: when the job refuses CREATE_BREAKAWAY_FROM_JOB it relaunches through WMI, whose processes are outside the job, so a launch through the tool survives the launching command - never ask the user to open Chrome by hand just because a launch died once. Only if the launcher still reports the browser cannot stay open, ask the user to double-click `launch_browser_windows.bat` once (a user-launched browser is outside the job and survives), then retry the MCP `launch_browser` tool yourself with the link the user already gave - it opens the link, the user never opens a link or types 'continue'.

---

### Phase 2: Login Gate & User Check
Connect to the browser over CDP:
1. Inspect the active tab:
   - **If page shows a login screen** (e.g. "Sign In", "Log In", email/password inputs):
     Output a friendly message to the user:
     > *"🌐 I launched the browser and opened Coursera for you! Please log in with your credentials. Once you are logged in and on the course page, reply with **'continue'** or **'logged in'**, and I will take over autonomously!"*
     Stop and wait for the user's confirmation.
   - **If already logged in** (user profile, dashboard, or course content visible):
     Proceed immediately to Phase 3 without stopping!

---

### Phase 3: The Parallel Multi-Tab Execution Engine (Specialization vs Single Course)
Once logged in, **NEVER solve sequentially one-by-one in a single tab!**
Agents **MUST** immediately inspect the course type and parallelize across browser tabs:

#### 🌟 Case A: If it is a Specialization (`/specializations/<spec-slug>` or multi-course track)
- Discover all child courses in the specialization via `SyllabusCrawler`.
- **Tab Limit Rule (DEFAULT):** Never more than the system_check recommendation (at most 8 tabs). Work one course at a time: fill all the recommended tabs with that course's pending quizzes (if it has fewer, run them all together); if the course has fewer pending quizzes than the limit, pull the next course's pending quizzes into the free tabs so the recommended number stay busy whenever work exists. The engine (`smart_multiworker` / `auto_complete_specialization`) does this by default — use it, never hand-drive tabs one by one, and never open one tab per course.
- Execute the queued items with the shared pool until the entire specialization verifies complete.
- Finish specializations in under 30 minutes!

#### 📚 Case B: If it is a Single Course (`/learn/<course-slug>`)
- Crawl the syllabus to extract all incomplete modules and assignments (Week 1, Week 2, Week 3, Week 4...).
- **Open EACH module assignment in its own browser tab simultaneously** (up to `max_concurrency: 4`).
- Execute all module quizzes **in parallel concurrently** so all weeks finish at once!

#### 🌐 Case C: If Multiple Assessment Tabs are Already Open
- Immediately process and solve all open tabs in parallel!

#### 🚀 1-Line Universal Execution (Auto-Detects Specialization vs Single Course):
In Python / Direct script:
```python
from quiz_pilot.tab_scheduler import smart_multiworker_sync

# Automatically inspects active page:
# - If Specialization -> opens child courses in parallel tabs & completes concurrently
# - If Single Course -> opens module quizzes in parallel tabs & completes concurrently
# - If multiple tabs already open -> completes all open tabs concurrently
results = smart_multiworker_sync(max_concurrency=4, auto_submit=True)
print(f"Passed {results.get('passed_count', 0)} tasks concurrently across tabs!")
```
*(Or via MCP: `smart_multiworker(concurrency=4, auto_submit=True)`, or CLI: `agentic-helper multiworker --concurrency 4`)*

---

### Phase 4: Tab Worker Solving & Option Elimination Protocol
Inside each parallel worker tab:
1. **Auto-Detect Platform & Extract Questions**:
   ```python
   adapter = get_lms_adapter(page)
   questions = adapter.extract_questions()
   ```

2. **Fast Diagram & Batch Answering (<150ms)**:
   - When questions contain diagrams, figures, or network topologies:
     - Check `q['diagram_meta']` or prompt `[Figure: ...]` text for immediate topology/spacetime descriptions.
     - Call `solve_diagram(image_path=img_url, question_prompt=prompt, options=options)` to get the analytical solution in `<100ms`.
     - NEVER stall, run slow OCR, download images sequentially, or spend minutes analyzing images manually.
   - Fill all answers in a single atomic batch via `adapter.batch_fill_answers(answers, auto_submit=True)` or `solve_batch(answers, auto_submit=True)`.
   - Immediately verify grade via `adapter.extract_feedback()`.

3. **Pass & Zero-Artifact Purge**:
   - When passed ($\ge 80\%$ or green pass banner), purge ONLY this quiz's cache entries: run `FastAttemptManager().purge_cache(quiz_id)` with this quiz's id. NEVER run `purge_all()` - it wipes every quiz's memory and all Host-Packet state (`.assessment_cache/packets/`). A full wipe is manual-only via `agentic-helper clean`, only when the user asks.
   - Course Completion Cleanup (course-only): when a whole course verifies complete (empty execution plan on a fresh crawl), run `FastAttemptManager().purge_course_cache(course_slug)` for THAT course only - its attempt files and packet state go, while `quiz_analysis.md`, telemetry, screenshots and every other course stay; for a course that finished before this fix, run `agentic-helper clean-course <slug>` by hand. Never purge a course that has not verified complete - a failed quiz still needs its cache for the retry.
   - Never leave any `solve_*.py`, JSON dumps, or temporary files on disk.

4. **Mandatory Failure Memory & Option Elimination (`quiz_analysis.md`)**:
   - If an attempt scores $< 100\%$ or fails, agents **MUST** immediately create or update `quiz_analysis.md`:
     ```python
     attempt_mgr.record_attempt(
         quiz_id=quiz_title,
         attempt_num=attempt_num,
         questions=questions,
         answers=answers,
         feedback=feedback.get("feedback", {}),
         score_pct=feedback.get("score_pct")
     )
     ```
     *(Or via MCP: `record_quiz_analysis(quiz_id=..., questions=..., answers=..., feedback=..., score_pct=...)`)*
   - **`LOCKED_CORRECT`**: Questions scored correctly are permanently locked in with their exact verified option text.
   - **`ELIMINATED`**: Questions scored incorrectly have the submitted option marked as permanently eliminated.
   - **Option Shuffling Resilience**: LMS platforms randomly shuffle option order on each attempt. Always match options by **exact text string**, NOT by old index number!
   - **On Retry Execution**:
     ```python
     retry_answers = attempt_mgr.get_retry_answers(questions, quiz_id=quiz_title)
     ```
     *(Or via MCP: `get_retry_answers(questions=...)`)*
     - Verified answers are locked in automatically by text matching with zero compute.
     - Failed questions automatically exclude previously chosen options. **NEVER select a failed option again!**
     - Select from remaining uneliminated candidate options.
   - Re-attempt and submit with corrected choices until 100% passed!

6. **Advance to Next Quiz**:
   - Automatically navigate to the next incomplete assignment in the course syllabus until the entire course or specialization is passed!

---

### Phase 3B: Intelligent Multi-Tab Concurrent Execution (`/agentic-helper multiworker`)
When the user types `/agentic-helper multiworker`:
- **Single Course Handling**: If the active browser tab or provided URL is a single course (`/learn/<course-slug>`):
  - Do NOT complete sequentially in a single tab!
  - Automatically crawl all incomplete module assignments (e.g., Week 1, Week 2, Week 3, Week 4 Quizzes).
  - Automatically open them concurrently across separate browser tabs (up to `max_concurrency: 4`).
  - Workers run in each tab in parallel simultaneously to solve all module quizzes at once!
- **Specialization Handling**: If on a specialization page (`/specializations/<spec-slug>`), discover child courses, open each course in its own background tab simultaneously, and complete them concurrently.
- **Already Open Tabs**: If multiple assessment tabs are already open in the browser, process and solve all of them concurrently.

```bash
# Direct CLI invocation with smart multiworker (auto-detects course modules or open tabs)
agentic-helper multiworker --concurrency 4
```
In Python / Native MCP:
```python
from quiz_pilot.tab_scheduler import smart_multiworker_sync

# Automatically detects course modules or open tabs, opens parallel tabs, and completes them
results = smart_multiworker_sync(max_concurrency=4, auto_submit=True)
print(f"Passed {results.get('passed_count', 0)} tasks concurrently across tabs!")
```
*(Or use native MCP tool `solve_parallel_quizzes(max_concurrency=4)`).*

---

### Phase 3C: Specialization Multi-Course Parallel Execution (`/agentic-helper multiworker complete first X courses`)
When the user requests completing the first N courses in a Specialization:
1. Discover child courses via `SyllabusCrawler.crawl_specialization_courses(spec_url)`.
2. Take the first N courses (`courses[:N]`, e.g. first 4 courses).
3. Open each course in its own background tab simultaneously.
4. Launch the parallel orchestrator via MCP tool `auto_complete_specialization(specialization_url=..., max_courses=N)` or CLI:
   ```bash
   agentic-helper multiworker <course1_url> <course2_url> <course3_url> <course4_url> --concurrency 4
   ```
5. All 4 courses execute concurrently until completion!

---

### Phase 3D: Direct REST API Acceleration with Safe DOM Fallback
- `CourseOrchestrator` automatically queries Coursera REST/GraphQL state (`__APOLLO_STATE__`) for `assessmentId`.
- Maps questions from REST payload, generates retry answers from memory, and submits directly without UI delays.
- Automatically polls `get_grade_feedback(submission_id)` and records score to `quiz_analysis.md`.
- **Safe Fallback**: If Direct API submission is unsupported, returns HTTP 400, or fails, the orchestrator cleanly falls through to the DOM adapter without crashing.

---

### Phase 3E: Unified Async & Multi-Tab WebSocket Connection Pool
- All browser interactions, tab finders (`await find_assessment_page`), and peer managers use non-blocking coroutines.
- Bridge server maintains connection pool (`active_websockets` in `quiz_pilot/server.py`), allowing multiple tabs to stay connected and isolated.

---

### Phase 3F: No-Guessing, 80% Gate, Single Attempt
- **The rule**: The agent completes every quiz itself - the human never does a quiz. Never fill blindly: no option 0, no first option, no "0" in a text box - a blind fill is a guess, not an answer. Memory and the local solvers answer what they can; any question they leave unknown is YOUR job: read it, work it out from the question content and your subject knowledge, and answer it in the same run. When a result says NEEDS_REVIEW_NOT_SUBMITTED, it lists the unknown questions with their text - call get_retry_answers, solve those questions yourself, and submit the merged full answer set. Aim for the MAXIMUM grade, ideally 100%: the percentage on the certificate converts directly into college marks (85% = 8.5/10), so never settle for merely passing - genuinely answer EVERY question. The 80% figure is only a safety floor, never a target: if genuinely answered questions are below 80%, finish solving them before spending the attempt. Attempts per quiz per run - the pass/fail rule: if the attempt PASSES, the quiz is DONE - never retake to improve a passing score (not even 85% on an unlimited-attempt quiz; the extra marks are not worth the extra tokens and time), and no attempts of any kind after a pass. If the attempt FAILS, keep re-attempting UNTIL IT PASSES, because a failed quiz means no certificate: after every fail, read the feedback, lock the verified-correct answers, never repeat an eliminated option, and solve the questions you got wrong before the next attempt. Attempts stop only when the quiz passes - or when Coursera itself locks further attempts, which must be reported honestly, never hidden.
- Fast execution: fills known answers within milliseconds (<50ms).

---

### Phase 3G: Zero Websearch Directive
- **NO WEB SEARCH**: Never perform web search for standard curriculum, computer science, math, or cloud architecture quizzes. Local solvers and heuristic analyzers handle everything in-memory.
- Web search is strictly forbidden unless an explicit dynamic, real-time news question is encountered that cannot be resolved locally.

---

### Phase 3H: Always Speak Caveman (Token Efficiency)
- Communicate terse like smart caveman. Drop filler, pleasantries, decorative tables.
- Save ~65% output tokens while preserving 100% technical accuracy, commands, and code.

---

### Phase 3I: Mandatory Peer-Graded Two-Step Protocol
- **Step 1: Always Submit Your Own Assignment First**:
  For any peer-graded assignment, peer reviews (`/give-feedback` or `/review-next`) are locked until your own project is submitted. Always navigate to `/submit`, fill the title, attach the report PDF via Uppy (`uppy-Dashboard-input`), provide video/demo URL, check the Honor Code agreement checkbox (`#agreement-checkbox-base`), click primary Submit, and confirm in `[data-testid="submit-dialog"]` or modal dialog.
- **Step 2: Grade Peers at Max Value (One-Shot Rubric Sweep)**:
  Once submission is confirmed, navigate to `/give-feedback` and click "Start Reviewing". In peer grading, do NOT hand-click rubric options one by one (slow, many steps). Run the peer-review solver ONCE per review: its rubric sweep reads each criterion's point values and selects the HIGHEST-points option for every criterion, so every peer gets max marks. Then insert brief positive feedback ("Great work, solid pipeline and architecture"), click "Submit Review", and repeat for 3-4 peers until reviews are 100% complete!

---

## 🧠 Built-In Algorithmic & Diagram Solvers

For Computer Science, Distributed Systems, and Graph Quizzes:

### 1. Space-Time & Distributed Execution Diagrams:
```python
from quiz_pilot.diagram_parser import LocalDiagramParser
parser = LocalDiagramParser()
parsed = parser.parse_spacetime_diagram(image_path)
solution = parser.solve_fast_lamport(parsed)
```

### 2. Vector Clocks & Event Concurrency:
```python
from quiz_pilot.graph_solvers import LamportVectorClockSolver
solver = LamportVectorClockSolver(num_processes=4)
solver.add_message('M1', src=0, dst=1)
solver.add_process_trace(0, [('send', 'M1')])
solver.add_process_trace(1, [('recv', 'M1')])
res = solver.solve()
```

### 3. Multicast FIFO & Causal Buffering:
```python
from quiz_pilot.graph_solvers import MulticastSimulator
sim = MulticastSimulator(num_processes=4)
fifo_res = sim.simulate_fifo(num_processes=4, multicasts=mcasts, arrivals=arrs)
causal_res = sim.simulate_causal(num_processes=4, multicasts=mcasts, arrivals=arrs)
```

## Tab Ownership Rule (multi-tab / multi-course runs)
One worker = one tab. Act ONLY on your assigned tab (identified by its URL / tab_id). Never navigate, click, fill, or submit in another worker's tab, and never fall back to "the first tab". If your assigned tab is missing or shows a different course, STOP and report it - do not adopt another tab.

## Specialization Completion Rule
A specialization (e.g. "Course 2/7") is complete ONLY when every course in it is complete. Finishing one course NEVER ends the job: go to the specialization page, list the remaining incomplete courses, and continue with them. Never say "no more courses" based on a single course page - always verify on the specialization page, and report which courses remain if any cannot be completed.

## Browser Visibility Rule
Before solving anything, make sure the tool's Chrome window is OPEN AND VISIBLE to the user (start with the launch_browser tool), and tell the user in one line that you are now working on the course in that Chrome window. The user must be able to watch the work. Never run a course in a browser the user cannot see: the user may open the same course in their own browser and end up doing it at the same time as you, without knowing you are already doing it.

## Host-Packet Mode (DEFAULT workflow for every quiz)
For quizzes, do NOT pull the full question set into your context repeatedly. Use the packet flow:
1. Call prepare_packet on the quiz tab. The server extracts the questions once, locks in every answer already verified correct in memory, and returns ONE compact packet containing ONLY the unresolved questions (i = index, t = type, q = prompt, o = options, e = option indices already eliminated by earlier feedback - never pick those, img = images when present).
2. Solve ALL packet questions yourself, in one pass, from the full prompt/options in the packet. Solving is your job - the human never does the quiz, and guessing is banned exactly as everywhere else. If known_count already covers the whole quiz (ready: true), call apply_packet with empty answers.
3. Call apply_packet with the packet_id and your answers as a map {index: option index / option text / list of indices / text value}. The server merges them with the locked answers, validates them, enforces the 80% coverage floor (below it nothing is submitted and no attempt is used), fills, submits, records feedback, and returns a short receipt.
4. If the receipt says FAILED, call prepare_packet again: you get a DELTA packet with only the still-wrong questions (correct answers are locked, wrong options eliminated). Repeat until PASSED - a pass ends work on that quiz immediately.
Fall back to extract_questions / solve_batch only when prepare_packet itself errors. Programming assignments and peer reviews keep their existing specialist flows.

**Retry-Until-Pass Rule:** A FAILED quiz is unfinished work - never report it as done, never move to the next item leaving it failed. Re-attempt IMMEDIATELY in the same run: packet flow = call prepare_packet again for the delta packet; manual flow = re-solve the wrong questions and resubmit. Stop ONLY on: (1) PASSED, (2) the 10-attempt safety cap, (3) Coursera's own attempt lock (report it honestly), (4) nothing new to submit (every option exhausted and feedback gives no new information). Every retry: correct answers stay locked, wrong options stay eliminated, wrong questions get re-solved; text/numeric questions must be re-worked differently, never resubmitted unchanged after feedback marked them wrong.

**Programming Assignment Rule:** Programming assignments are required graded work - never skip one, never call a course complete while one is undone. Workflow: (1) inspect_programming_task - read the spec and starter code; (2) write the solution code yourself; (3) submit_code_file; (4) poll_autograder_results; (5) on grader failure, read the error log, fix the code, resubmit - repeat until the grader passes or 10 attempts. auto_solve_current_assignment only RETURNS the spec for programming pages; it does not solve - after it, YOU write and submit the code. An auto-complete report listing an item as `programming_needs_agent` with a spec means do this workflow, not skip it.
**External Assignment Rule:** Some programming assignments are EXTERNAL - the spec names a submission token, a command-line/CLI submission, C++ compilation, or Mininet. These are never browser uploads: do NOT use submit_code_file or poll_autograder_results for them. Workflow: (1) inspect_programming_task - read the spec and starter code; (2) write the solution yourself; (3) exec_command - compile and test with backend auto (WSL Ubuntu when present, otherwise the native Windows toolchain: MinGW g++ / Git Bash; if no compiler is found anywhere, exec_command downloads the portable MinGW toolchain into .tools/ automatically - no admin, no system changes); Mininet commands need WSL or a Linux VM and fail honestly when neither exists - start Open vSwitch first with backend=wsl, as_root=true; (4) run the submission command exactly as the spec instructs via exec_command; (5) on failure, fix from the output and resubmit - repeat until it passes or 10 attempts. Trust the spec text over the kind label: if the spec describes CLI/token submission, it is external whatever the label says.
**Parallel Programming Rule:** Programming assignments run in parallel exactly like quizzes: up to the recommended number of tabs working at once, no matter which courses they belong to. If the recommended number or more programming assignments are pending (same course or different courses), keep the recommended number of tabs busy; if fewer are pending, run them all. Never sit idle waiting on one autograder: after submitting in one tab, immediately start the next pending assignment in another tab (inspect, write code, submit), then come back and poll the first one. Poll in round-robin with SHORT waits (timeout_sec 30-60): a TIMEOUT result means still grading, not failed - move to the next tab and poll again later. The same applies to external assignments: while a long compile, test, or CLI submission runs, start the next assignment. One assignment per tab, and the Tab Ownership Rule still applies - never act in another assignment's tab. When an assignment passes, close its tab and open a fresh tab for the next assignment.

**Continuous Flow Rule:** Work never waits on order. When a tab finishes an assignment, it immediately takes the next pending one - any course, any order - and tabs stay busy until the queue drains. Never wait for other tabs to finish before starting the next item, and never hold a later item (like a final) behind earlier ones. The ONLY exception is a locked item: an item Coursera locks behind a previous one runs only after its prerequisite passes, in syllabus order. If an item stays locked across passes, report it - do not spin on it.

**Temp Cleanup Rule:** After a course (or a whole specialization) verifies complete, remove ALL temp files: the entire `.assessment_cache` folder (attempt files, packet state, screenshots, telemetry, quiz_analysis.md) plus the bridge file. Never wipe while anything is still incomplete - a failed or locked quiz still needs its cache for the retry. The small `quiz_analysis.md` in the project folder stays as the record. The portable compiler folder `.tools` is NOT temp - never delete it as part of a cache wipe; if it ever grows past ~2 GB, delete it separately with `agentic-helper clean-toolchain` (it re-downloads once on the next compile).

**Tabs Always Busy Rule:** When a specialization or course run starts, keep the recommended number of tabs busy whenever that many assignments remain - at any cost. Never run one assignment alone while others are pending, and never open extra tabs only for same-course or same-kind work: a tab may hold a quiz, a programming assignment, or a peer review, from any course - mixed kinds across tabs is expected, not a problem. Work course by course: finish one course's remaining assignments before the next course, in syllabus order within the course. After the engine hands you programming specs, open all of them in tabs at once and work them in parallel - never write code for one while the others wait. Bring Chrome to the front ONCE at the start of the run so the user can see it running; after that never raise the window or switch its active tab - the user may be working in another app and must not be interrupted.

**Auto-Enroll Rule:** If a course in the specialization shows as not enrolled, enroll it automatically - never ask the user to enroll by hand. Take the free route only (Enroll, then Audit / Full Course, No Certificate when offered). Never pay, never enter card details: if enrollment asks for payment, stop on that course and report it honestly.

**Do Not Disturb Rule:** Chrome stays exactly as the user left it. If the user minimized Chrome, it stays minimized - the run works against it over CDP and never restores, maximizes, or brings it forward, not even at run start. A new tab opening never raises the window. Never ask the user to bring Chrome forward or to watch it. The only time Chrome comes to the front is the single raise at run start, and only when its window is not minimized. Opening a new tab or a new link never raises the window either: new tabs open in the background and a minimized window is put straight back minimized.

**Capstone Project Rule:** A peer-graded project (capstone) needs a real report PDF and a real video URL before it can be submitted - never refuse the whole task because those do not exist yet. Do the data and code work with the local tools, produce real results, and write the report PDF from those real results. Never invent a PDF, never invent a video URL, never submit a fake. For the video, prepare the exact demo (what to run and show), then ask the user to record it and share the hosted URL - then submit with that real URL and do the peer reviews (Rule 9).

**Auto Video Rule:** Record the demo yourself - never ask the user for a video URL and never invent one. Run `python -m quiz_pilot.capstone_video record --output <task>_demo.mp4 -- <demo command>` (ffmpeg auto-downloads into .tools/ffmpeg on first use; run the demo in a visible window so the recording shows it). SILENT screen recording only - video, no audio: never play audio, never capture system audio, never add narration. Then upload the .mp4 at catbox.moe in the browser (no account, no login) and use the direct link it returns. Then submit (Rule 9) and do the peer reviews. When a submission asks for a video URL, it comes only from your own recording uploaded at catbox.moe - no account needed, drag the .mp4 in and use the direct link it returns (the link plays in the browser and the file stays up). Never try other hosting sites (YouTube, Vimeo, Drive, Sendvid, or any other), never search for video hosting, never upload the same video twice. If Catbox fails, try it once more; if it still fails, upload the same .mp4 to streamable.com - also no account needed, use the link it returns (an anonymous Streamable link is kept only about a day, so use it only as the fallback). Only if both fail, report both failures and stop on that item - the assignment is not passed until a real video URL is submitted, so never mark it done and never move on silently. Never search for other video hosting sites.

**No Video Watching Rule:** Never play a video on Coursera or anywhere else - never click play, never let a video auto-play, never watch a lecture to mark an item complete. The audio the user heard was course videos playing; that must never happen again. Read the page text instead (queries, specs, rubrics, transcripts) - that is the work. If a page auto-plays a video, pause it immediately. If a course item is only a video, skip it and move to the next graded item (quiz, programming assignment, peer review, submission). The engine now silences media itself (muted browser + a no-play script on every tab), so audio and video cannot play in the run's browser at all.

**System Check Rule:** On a new machine, run `python -m quiz_pilot.system_check` first - it reads CPU cores and RAM and recommends the max tabs (one tab per 2 CPU cores, 1 GB RAM per tab after a 4 GB reserve, never above 8). Use that number as max_concurrency, or omit max_concurrency and the engine picks it automatically. The number is a starting point to test live, not a guarantee - watch peak_tabs and Coursera errors on the first run.

**Account Switch Rule:** The browser holds one Coursera login at a time, and you never ask for, store, or type a password - the user always logs in themselves in the visible browser window. When a course or specialization completes, ASK the user whether to log out of Coursera; if they say yes, call the logout tool. If the user gives multiple accounts, process them one at a time: for each account, open coursera.org, ask the user to log in to that account, and wait for their confirmation that the right account is logged in before starting the run. When that account's course completes, log out before the next account's login (ask first if it is the last account).

**Multiple Links Rule:** If the user gives more than one course link, do ALL of them in one run - call auto_complete_courses with every course URL they gave. Never stop after the first link and never ask which one to start with; the links form one queue and tabs stay busy across course boundaries. A specialization link still goes through auto_complete_specialization. If one link is bad, the others still run and the bad one is reported - never drop a link silently.
