"""
Model Context Protocol (MCP) Server for Agentic-Helper.

Exposes native tools for Claude Desktop, Cursor, Antigravity, and AI Agents:
- extract_questions
- fill_answer
- solve_batch
- submit_assessment
- get_feedback
- solve_multicast
- solve_diagram
"""

import os
import sys
import json
import time
import asyncio
from typing import Dict, Any, List, Optional
from playwright.async_api import async_playwright

from quiz_pilot.lms_adapters import get_lms_adapter
from quiz_pilot.attempt_protector import FastAttemptManager
from quiz_pilot.graph_solvers import MulticastSimulator, LamportVectorClockSolver
from quiz_pilot.diagram_parser import LocalDiagramParser
from quiz_pilot.browser_launcher import launch_browser, new_page_without_raising, silence_media_on_browser
from quiz_pilot.session_manager import logout_coursera
from quiz_pilot.tab_scheduler import AsyncTabScheduler
from quiz_pilot.programming_solver import ProgrammingAssignmentManager
from quiz_pilot import exec_backend
from quiz_pilot.peer_review_solver import PeerReviewManager
from quiz_pilot.syllabus_crawler import SyllabusCrawler
from quiz_pilot.direct_api_solver import CourseraDirectAPI
from quiz_pilot.course_orchestrator import CourseOrchestrator
from quiz_pilot.packet_mode import PacketManager
from quiz_pilot.telemetry import record_tool_call, default_telemetry_path

# Initialize helper engines
attempt_mgr = FastAttemptManager()
diagram_parser = LocalDiagramParser()
prog_manager = ProgrammingAssignmentManager()
packet_mgr = PacketManager(attempt_mgr)


def _compact(obj) -> str:
    # Every tool result lands in the host agent's context: compact JSON
    # only (no indent / pretty-printing) to keep token cost down.
    return json.dumps(obj, separators=(",", ":"))


# Managers holding their own CDP connection may register a page-provider
# here so browser tools reuse ONE persistent connection per server
# process instead of reconnecting Playwright/CDP on every call.
_SHARED_PAGE_PROVIDERS = []


def _register_page_provider(provider) -> None:
    if provider not in _SHARED_PAGE_PROVIDERS:
        _SHARED_PAGE_PROVIDERS.append(provider)


# The programming manager keeps one persistent CDP connection; let every
# browser tool ride it (registered here, after the registry exists).
_register_page_provider(prog_manager.get_page)

# ---------------------------------------------------------------------------
# Tool profiles (Phase 1 token efficiency): the host only needs the tools
# for the task at hand, but all 24 schemas otherwise sit in its context for
# the whole session. The server filters tools/list by the profile named in
# AGENTIC_TOOL_PROFILE and refuses out-of-profile calls with a clear error.
# Default is "full" (all tools) so existing setups behave exactly as before;
# see MCP_PROFILES.md for per-profile server configuration.
# ---------------------------------------------------------------------------
TOOL_PROFILES = {
    "quiz": ["launch_browser", "prepare_packet", "apply_packet", "get_feedback"],
    "course": ["launch_browser", "prepare_packet", "apply_packet", "get_feedback",
               "crawl_syllabus", "smart_multiworker", "open_and_solve_parallel",
               "auto_complete_entire_course", "auto_complete_specialization", "auto_complete_courses", "logout"],
    "programming": ["launch_browser", "inspect_programming_task", "submit_code_file",
                    "poll_autograder_results", "auto_solve_current_assignment", "exec_command"],
    "peer": ["launch_browser", "submit_peer_assignment", "complete_peer_reviews",
             "auto_solve_current_assignment"],
    "solvers": ["solve_multicast", "solve_diagram"],
    "full": None,  # None = every tool in TOOLS
}


def get_tool_profile() -> str:
    profile = os.environ.get("AGENTIC_TOOL_PROFILE", "full").strip().lower()
    return profile if profile in TOOL_PROFILES else "full"


def active_tools():
    names = TOOL_PROFILES[get_tool_profile()]
    if names is None:
        return TOOLS
    return [t for t in TOOLS if t.get("name") in names]


def _telemetry_path() -> str:
    try:
        return default_telemetry_path(attempt_mgr.base_cache_dir)
    except Exception:
        return default_telemetry_path()

TOOLS = [
    {
        "name": "launch_browser",
        "description": "Launches Chrome, Edge, or Brave on remote debugging port 9222 and opens the course/assessment URL automatically.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Assessment or Course URL (default: https://www.coursera.org)",
                    "default": "https://www.coursera.org"
                },
                "port": {
                    "type": "integer",
                    "description": "CDP debugging port (default: 9222)",
                    "default": 9222
                }
            }
        }
    },
    {
        "name": "extract_questions",
        "description": "Extracts structured questions, options, types, and images from the active LMS/assessment browser page.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cdp_url": {
                    "type": "string",
                    "description": "Chrome DevTools Protocol URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                },
                "tab_keyword": {
                    "type": "string",
                    "description": "Optional keyword in URL or Title to pick a specific tab (e.g. 'coursera', 'quiz')"
                }
            }
        }
    },
    {
        "name": "fill_answer",
        "description": "Selects radio/checkbox option or fills numeric/text value for a specific question.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "question_index": {"type": "integer", "description": "0-based question index"},
                "value": {"description": "Option index (int), option text (str), array of indices, or numeric value"}
            },
            "required": ["question_index", "value"]
        }
    },
    {
        "name": "solve_batch",
        "description": "Fills multiple question answers in one ultra-fast atomic DOM execution (<50ms). Optionally marks and submits immediately.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answers": {
                    "type": "object",
                    "description": "Map of question_index (int or str) to answer value"
                },
                "auto_submit": {
                    "type": "boolean",
                    "description": "Whether to tick honor code and submit immediately in the same call (default: false)",
                    "default": False
                }
            },
            "required": ["answers"]
        }
    },
    {
        "name": "submit_assessment",
        "description": "Submits assessment. Enforces Attempt Budget Protector (blocks submission if confidence < threshold).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "predicted_confidence_pct": {
                    "type": "number",
                    "description": "Estimated confidence percentage (0-100)",
                    "default": 100.0
                },
                "force": {
                    "type": "boolean",
                    "description": "Bypass safety threshold check",
                    "default": False
                }
            }
        }
    },
    {
        "name": "get_feedback",
        "description": "Parses score percentage and per-question correctness from assessment results screen.",
        "inputSchema": {"type": "object", "properties": {}}
    },
    {
        "name": "record_quiz_analysis",
        "description": "Records quiz feedback, locks in verified correct options, eliminates wrong options, and updates quiz_analysis.md.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "quiz_id": {"type": "string", "description": "Assessment identifier or title"},
                "questions": {"type": "array", "description": "List of question objects"},
                "answers": {"type": "object", "description": "Map of question index to submitted answer"},
                "feedback": {"type": "object", "description": "Map of question index to boolean correctness (True/False)"},
                "score_pct": {"type": "number", "description": "Final score percentage (0-100)"},
                "attempt_num": {"type": "integer", "description": "Attempt sequence number (default: 1)", "default": 1},
                "md_path": {"type": "string", "description": "Optional markdown export file path"}
            },
            "required": ["questions", "answers", "feedback"]
        }
    },
    {
        "name": "get_retry_answers",
        "description": "Retrieves answers for a quiz attempt by locking in verified correct choices from quiz_analysis.md and eliminating old wrong options.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "questions": {"type": "array", "description": "List of current question objects on screen"},
                "quiz_id": {"type": "string", "description": "Optional assessment identifier or title"},
                "md_path": {"type": "string", "description": "Optional markdown export file path"}
            },
            "required": ["questions"]
        }
    },
    {
        "name": "prepare_packet",
        "description": "HOST-PACKET MODE (default for quizzes): extracts the quiz ONCE, pre-solves every question already verified correct in memory, and returns a compact packet with ONLY the unresolved questions (index i, type t, prompt q, options o, eliminated option indices e, images img). Solve the packet questions and call apply_packet - never re-request the full quiz.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cdp_url": {"type": "string", "description": "CDP URL (default: http://127.0.0.1:9222)", "default": "http://127.0.0.1:9222"},
                "tab_keyword": {"type": "string", "description": "Optional keyword in URL or Title to pick the quiz tab"},
                "quiz_id": {"type": "string", "description": "Optional quiz memory id; default derived as 'Title [course-slug]'"}
            }
        }
    },
    {
        "name": "apply_packet",
        "description": "HOST-PACKET MODE: submits the host answers for a packet prepared by prepare_packet. The server merges them with locked verified answers, validates every value, enforces the 80% coverage floor when submitting (below it: fills only, no attempt used), fills + submits, records feedback, and returns a short receipt. On failure, call prepare_packet again for a delta packet of only the still-wrong questions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packet_id": {"type": "string", "description": "Packet id returned by prepare_packet"},
                "answers": {"description": "Map of question_index to answer (option index, option text, list of indices for multi-select, or text/number value). A compact list of [index, value] pairs is also accepted."},
                "submit": {"type": "boolean", "description": "Fill and submit (default: true). False fills only.", "default": True},
                "cdp_url": {"type": "string", "description": "CDP URL (default: http://127.0.0.1:9222)", "default": "http://127.0.0.1:9222"},
                "tab_keyword": {"type": "string", "description": "Optional keyword in URL or Title to pick the quiz tab"}
            },
            "required": ["packet_id", "answers"]
        }
    },
    {
        "name": "solve_multicast",
        "description": "Simulates FIFO or Causal Multicast delivery with Vector Clocks. Returns sequence vectors and buffered count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["fifo", "causal"], "description": "Ordering mode"},
                "num_processes": {"type": "integer", "default": 4},
                "multicasts": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of multicasts: [{'id': 'M1', 'src': 1}, ...]"
                },
                "arrivals": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of arrivals: [{'msg': 'M1', 'dst': 0}, ...]"
                }
            },
            "required": ["mode", "multicasts", "arrivals"]
        }
    },
    {
        "name": "solve_diagram",
        "description": "Ultra-fast (<150ms) diagram & network topology solver. Supports local paths, remote HTTP/HTTPS URLs, and base64. Solves spacetime diagrams (Lamport/vector clocks, cuts), network topologies (Fat-Tree, Clos, Leaf-Spine), and matches against quiz options.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "image_path": {
                    "type": "string",
                    "description": "Local file path, HTTP/HTTPS URL, or base64 data URI of the diagram image"
                },
                "question_prompt": {
                    "type": "string",
                    "description": "Optional quiz question prompt text asking about the diagram"
                },
                "options": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of multiple choice option strings to match against"
                }
            },
            "required": ["image_path"]
        }
    },
    {
        "name": "smart_multiworker",
        "description": "Universal parallel executor: auto-detects whether the page is a Specialization (opens child courses in parallel tabs) or a Single Course (opens module quizzes across parallel tabs) and completes all tasks concurrently.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "concurrency": {
                    "type": "integer",
                    "description": "Maximum concurrent browser tabs (default: 4)",
                    "default": 4
                },
                "auto_submit": {
                    "type": "boolean",
                    "description": "Whether to auto-submit quizzes (default: true)",
                    "default": True
                }
            }
        }
    },
    {
        "name": "open_and_solve_parallel",
        "description": "Opens multiple course or assessment URLs into separate browser tabs and solves all of them concurrently in parallel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of course, module, or assessment URLs to open in tabs"
                },
                "max_concurrency": {
                    "type": "integer",
                    "description": "Maximum number of parallel workers (omit for auto: picked from this machine's CPU and RAM, up to 8)"
                },
                "auto_submit": {
                    "type": "boolean",
                    "description": "Whether to automatically submit answers (default: true)",
                    "default": True
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            },
            "required": ["urls"]
        }
    },
    {
        "name": "inspect_programming_task",
        "description": "Scrapes programming assignment instructions, starter code archive links (.zip, .py), upload inputs, and grading status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tab_keyword": {
                    "type": "string",
                    "description": "Optional keyword in URL or Title to pick a specific tab (e.g. 'programming', 'mp1')"
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            }
        }
    },
    {
        "name": "submit_code_file",
        "description": "Attaches a local solution file or archive (.zip, .tar.gz, .py) to the LMS file upload dropzone, ticks honor code, and submits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Absolute or relative path to the local solution file or .zip"
                },
                "tab_keyword": {
                    "type": "string",
                    "description": "Optional tab title/URL keyword"
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            },
            "required": ["file_path"]
        }
    },
    {
        "name": "poll_autograder_results",
        "description": "Polls the LMS autograder results view until grading completes. Extracts score percentage, pass/fail state, and test case error logs. When several assignments are pending, use a short timeout (30-60s) and round-robin between tabs instead of one long wait: a TIMEOUT result means still grading - work another tab, then poll again.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "timeout_sec": {
                    "type": "integer",
                    "description": "Maximum seconds to wait for autograder completion (default: 120)",
                    "default": 120
                },
                "tab_keyword": {
                    "type": "string",
                    "description": "Optional tab keyword"
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            }
        }
    },
    {
        "name": "exec_command",
        "description": "Runs a shell command for EXTERNAL programming assignments: compiling C++ (g++), running starter tests, Mininet topologies (mn), and the spec's CLI submission commands. Backend auto (default) uses WSL Ubuntu when present, else the native Windows toolchain (Git Bash / MinGW g++); backend wsl/native force one side. Mininet commands require WSL or a Linux VM. Windows paths are translated to /mnt/<drive>/ under WSL; use workdir for the starter-code folder. as_root runs as root under WSL (needed to start Open vSwitch). Never prompts for a password. If no C++ compiler is found, setup_toolchain (default true) downloads the portable MinGW toolchain into .tools/ - no admin, no system changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Shell command to run, e.g. 'g++ -std=c++17 -o app main.cpp && ./app'"
                },
                "backend": {
                    "type": "string",
                    "description": "Execution backend: auto (WSL when present, else native Windows toolchain), wsl (WSL Ubuntu only), or native (Windows only). Mininet commands require wsl. (default: auto)",
                    "default": "auto"
                },
                "workdir": {
                    "type": "string",
                    "description": "Working directory (Windows or WSL path) the command runs in"
                },
                "timeout_sec": {
                    "type": "integer",
                    "description": "Maximum seconds to wait (default: 300)",
                    "default": 300
                },
                "as_root": {
                    "type": "boolean",
                    "description": "Run as root via wsl -u root (default: false). Use for service commands.",
                    "default": False
                },
                "distro": {
                    "type": "string",
                    "description": "WSL distribution name (default: Ubuntu)",
                    "default": "Ubuntu"
                },
                "setup_toolchain": {
                    "type": "boolean",
                    "description": "Native backend only: if no C++ compiler is found, download the portable MinGW toolchain into .tools/ (default: true)",
                    "default": True
                }
            },
            "required": ["command"]
        }
    },
    {
        "name": "submit_peer_assignment",
        "description": "Uploads and submits a peer-graded assignment report (PDF) and optional video URL on Coursera.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Project title"
                },
                "report_pdf_path": {
                    "type": "string",
                    "description": "Path to local PDF report file"
                },
                "video_url": {
                    "type": "string",
                    "description": "Optional video demonstration link (YouTube, Vimeo, etc.)"
                },
                "tab_keyword": {
                    "type": "string",
                    "description": "Optional tab keyword"
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            },
            "required": ["title", "report_pdf_path"]
        }
    },
    {
        "name": "complete_peer_reviews",
        "description": "Fulfills required peer evaluations by selecting highest rubric ratings and providing constructive feedback until quota is completed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "count": {
                    "type": "integer",
                    "description": "Number of peer reviews to complete (default: 4)",
                    "default": 4
                },
                "tab_keyword": {
                    "type": "string",
                    "description": "Optional tab keyword"
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            }
        }
    },
    {
        "name": "auto_solve_current_assignment",
        "description": "Universal assessment solver that detects whether active page is a Quiz, Programming Assignment, or Peer Assignment, and automates completion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tab_keyword": {
                    "type": "string",
                    "description": "Optional tab keyword"
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            }
        }
    },
    {
        "name": "crawl_syllabus",
        "description": "Crawls course syllabus table and extracts complete status of all quizzes, programming tasks, and peer reviews, returning an execution plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "course_url": {
                    "type": "string",
                    "description": "Course URL or course slug (e.g. 'cloud-networking' or full Coursera URL)"
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            },
            "required": ["course_url"]
        }
    },
    {
        "name": "auto_complete_entire_course",
        "description": "End-to-end autonomous course solver: discovers syllabus, solves quizzes via Direct API/DOM, submits peer reviews, and runs parallel workers without human interruption.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "course_url": {
                    "type": "string",
                    "description": "Course URL or slug to complete"
                },
                "max_concurrency": {
                    "type": "integer",
                    "description": "Maximum parallel tab workers (omit for auto: picked from this machine's CPU and RAM, up to 8)"
                },
                "prefer_direct_api": {
                    "type": "boolean",
                    "description": "Whether to use sub-second Direct REST API submissions where supported",
                    "default": True
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            },
            "required": ["course_url"]
        }
    },
    {
        "name": "auto_complete_specialization",
        "description": "Autonomously discovers all courses in a Specialization, slices the requested count (e.g. first 4), opens tabs, and completes them concurrently in parallel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "specialization_url": {
                    "type": "string",
                    "description": "Specialization URL or slug (e.g. 'cloud-computing' or full URL)"
                },
                "max_courses": {
                    "type": "integer",
                    "description": "Number of initial courses to complete (e.g. 4 for first 4 courses)"
                },
                "max_concurrency": {
                    "type": "integer",
                    "description": "Max parallel workers (omit for auto: picked from this machine's CPU and RAM, up to 8)"
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            },
            "required": ["specialization_url"]
        }
    },
    {
        "name": "logout",
        "description": "Logs the browser out of Coursera (profile menu Log out, verified on the page; falls back to clearing Coursera cookies). Use after a course completes when the user agrees to log out, or before the next account logs in. Never handles passwords - the user logs in themselves.",
        "inputSchema": {"type": "object", "properties": {
            "tab_keyword": {"type": "string", "description": "Optional keyword to pick the Coursera tab to log out from"}
        }}
    },
    {
        "name": "auto_complete_courses",
        "description": "Completes several independent course links in one run: pass every course URL the user gave and all of them are done through one shared pool (tabs stay busy across course boundaries). Use when the user gives more than one course link.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "course_urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "All course URLs to complete, in the user's order"
                },
                "max_concurrency": {
                    "type": "integer",
                    "description": "Max parallel workers (omit for auto: picked from this machine's CPU and RAM, up to 8)"
                },
                "cdp_url": {
                    "type": "string",
                    "description": "CDP URL (default: http://127.0.0.1:9222)",
                    "default": "http://127.0.0.1:9222"
                }
            },
            "required": ["course_urls"]
        }
    }
]


async def find_assessment_page(browser, target_keyword: Optional[str] = None):
    """
    Finds the active assessment page across all browser contexts and tabs.
    Prioritizes:
    1. Explicit keyword match in title or URL.
    2. Any page whose URL or Title matches known LMS platforms (coursera, canvas, moodle, blackboard, etc.).
    3. The ONLY page, if exactly one tab is open. If several tabs are open and
       none matches, returns None - never hijack another worker's tab (pages[0]).
    """
    all_pages = []
    for ctx in browser.contexts:
        for p in ctx.pages:
            all_pages.append(p)

    if not all_pages:
        return None

    if target_keyword:
        kw = target_keyword.lower()
        for p in all_pages:
            try:
                title = p.title()
                if asyncio.iscoroutine(title):
                    title = await title
                title_str = (str(title) if title else "").lower()
                url_str = getattr(p, "url", "").lower()
                if kw in url_str or kw in title_str:
                    return p
            except Exception:
                pass

    lms_keywords = [
        "coursera.org", "instructure.com", "canvas", "moodle",
        "blackboard", "forms.gle", "docs.google.com/forms",
        "assignment", "quiz", "exam", "assessment"
    ]
    for kw in lms_keywords:
        for p in all_pages:
            try:
                title = p.title()
                if asyncio.iscoroutine(title):
                    title = await title
                title_str = (str(title) if title else "").lower()
                url_str = getattr(p, "url", "").lower()
                if kw in url_str or kw in title_str:
                    return p
            except Exception:
                pass

    # Tab-ownership rule: NEVER fall back to the first tab when several tabs
    # are open - that tab may belong to another worker/course. A single open
    # page may be used implicitly; otherwise the caller must pass tab_keyword.
    if len(all_pages) == 1:
        return all_pages[0]
    return None


async def handle_call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Profile gate + telemetry wrapper around _handle_call_tool_impl.

    Out-of-profile calls are refused BEFORE any work runs, and every call
    (success or failure) is timed and measured into the telemetry JSONL -
    counts and sizes only, never content (see quiz_pilot/telemetry.py)."""
    profile = get_tool_profile()
    allowed = TOOL_PROFILES[profile]
    if allowed is not None and name not in allowed:
        refusal = {"isError": True, "content": [{"type": "text", "text": (
            f"Tool '{name}' is not available in the '{profile}' tool profile. "
            "Restart the MCP server with AGENTIC_TOOL_PROFILE set to the "
            "matching profile (or 'full') to use it.")}]}
        # A refusal is a wasted host turn - it belongs in the telemetry too.
        record_tool_call(_telemetry_path(), tool=name, profile=profile,
                         elapsed_ms=0.0, request_obj=arguments, response=refusal)
        return refusal
    start = time.perf_counter()
    try:
        result = await _handle_call_tool_impl(name, arguments)
    except Exception:
        record_tool_call(_telemetry_path(), tool=name, profile=profile,
                         elapsed_ms=(time.perf_counter() - start) * 1000.0,
                         request_obj=arguments, response=None, error=True)
        raise
    record_tool_call(_telemetry_path(), tool=name, profile=profile,
                     elapsed_ms=(time.perf_counter() - start) * 1000.0,
                     request_obj=arguments, response=result)
    return result


async def _handle_call_tool_impl(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    if name == "launch_browser":
        target_url = arguments.get("url", "https://www.coursera.org")
        port = int(arguments.get("port", 9222))
        ok, msg = launch_browser(url=target_url, port=port)
        return {"content": [{"type": "text", "text": _compact({"success": ok, "message": msg})}]}

    cdp_url = arguments.get("cdp_url", "http://127.0.0.1:9222")

    # VISIBILITY: deliberately NOT raised here (2026-11-27). Chrome is
    # brought to the front ONCE at run start - by the launch_browser
    # tool and by the run entry points (auto_complete_* /
    # smart_multiworker) - and never again mid-run: the user may be
    # working in another app and a raise would interrupt them.

    if name == "solve_multicast":
        mode = arguments["mode"]
        n_proc = arguments.get("num_processes", 4)
        mcasts = arguments["multicasts"]
        arrs = arguments["arrivals"]
        sim = MulticastSimulator(n_proc)
        if mode == "causal":
            res = sim.simulate_causal(n_proc, mcasts, arrs)
        else:
            res = sim.simulate_fifo(n_proc, mcasts, arrs)
        return {"content": [{"type": "text", "text": _compact(res)}]}

    if name == "solve_diagram":
        img_path = arguments["image_path"]
        q_prompt = arguments.get("question_prompt")
        opts = arguments.get("options")
        if q_prompt and opts:
            res = diagram_parser.solve_diagram_question(
                image_source=img_path,
                question_prompt=q_prompt,
                options=opts
            )
            return {"content": [{"type": "text", "text": _compact(res)}]}
        else:
            parsed = diagram_parser.parse_spacetime_diagram(img_path)
            solved = diagram_parser.solve_fast_lamport(parsed)
            return {"content": [{"type": "text", "text": _compact({"parsed": parsed, "solution": solved})}]}

    if name == "record_quiz_analysis":
        qid = arguments.get("quiz_id", "assessment")
        qs = arguments.get("questions", [])
        ans = arguments.get("answers", {})
        fb = arguments.get("feedback", {})
        score = arguments.get("score_pct")
        att = arguments.get("attempt_num", 1)
        md_path = arguments.get("md_path", "quiz_analysis.md")
        attempt_mgr.record_attempt(
            quiz_id=qid,
            attempt_num=att,
            questions=qs,
            answers=ans,
            feedback=fb,
            score_pct=score,
            md_path=md_path
        )
        # SHORT RECEIPT instead of the full markdown: the file stays on
        # disk to read when needed; returning it whole burned a full copy
        # of quiz_analysis.md into the host's context on every call.
        # Counts cover THIS attempt's questions (other quizzes may share
        # the manager's in-memory store across a long server session).
        _norm = attempt_mgr._normalize_text
        _keys = {_norm(q.get("prompt", "")) for q in qs if isinstance(q, dict)}
        _mem = attempt_mgr.quiz_memory.get(qid, {}).get("questions", {})
        _scoped = [v for k, v in _mem.items() if k in _keys] or list(_mem.values())
        _receipt = {
            "recorded": True, "quiz_id": qid, "attempt": att, "score_pct": score,
            "locked_correct": sum(1 for v in _scoped if v.get("status") == "LOCKED_CORRECT"),
            "needs_retry": sum(1 for v in _scoped if v.get("status") == "NEEDS_RETRY"),
            "md_path": md_path,
        }
        return {"content": [{"type": "text", "text": _compact(_receipt)}]}

    if name == "get_retry_answers":
        qs = arguments.get("questions", [])
        qid = arguments.get("quiz_id")
        md_path = arguments.get("md_path", "quiz_analysis.md")
        answers = attempt_mgr.get_retry_answers(questions=qs, quiz_id=qid, md_path=md_path)
        return {"content": [{"type": "text", "text": _compact(answers)}]}

    if name == "inspect_all_tabs":
        scheduler = AsyncTabScheduler(cdp_url=cdp_url)
        tabs = await scheduler.inspect_all_tabs()
        return {"content": [{"type": "text", "text": _compact(tabs)}]}

    if name in ("solve_parallel_quizzes", "smart_multiworker"):
        concurrency = arguments.get("concurrency") or arguments.get("max_concurrency")
        auto_sub = arguments.get("auto_submit", True)
        scheduler = AsyncTabScheduler(cdp_url=cdp_url, max_concurrency=concurrency)
        batch_results = await scheduler.smart_multiworker(auto_submit=auto_sub)
        return {"content": [{"type": "text", "text": _compact(batch_results)}]}

    if name == "open_and_solve_parallel":
        urls = arguments["urls"]
        concurrency = arguments.get("max_concurrency")
        auto_sub = arguments.get("auto_submit", True)
        scheduler = AsyncTabScheduler(cdp_url=cdp_url, max_concurrency=concurrency)
        batch_results = await scheduler.open_and_solve_parallel(urls=urls, auto_submit=auto_sub)
        return {"content": [{"type": "text", "text": _compact(batch_results)}]}

    if name == "inspect_programming_task":
        tab_kw = arguments.get("tab_keyword")
        pm = ProgrammingAssignmentManager(cdp_url=cdp_url)
        res = await pm.extract_task_spec(tab_keyword=tab_kw)
        return {"content": [{"type": "text", "text": _compact(res)}]}

    if name == "submit_code_file":
        f_path = arguments["file_path"]
        tab_kw = arguments.get("tab_keyword")
        pm = ProgrammingAssignmentManager(cdp_url=cdp_url)
        res = await pm.upload_and_submit(file_path=f_path, tab_keyword=tab_kw)
        return {"content": [{"type": "text", "text": _compact(res)}]}

    if name == "poll_autograder_results":
        t_sec = int(arguments.get("timeout_sec", 120))
        tab_kw = arguments.get("tab_keyword")
        pm = ProgrammingAssignmentManager(cdp_url=cdp_url)
        res = await pm.poll_autograder_results(tab_keyword=tab_kw, timeout_sec=t_sec)
        return {"content": [{"type": "text", "text": _compact(res)}]}

    if name in ("exec_command", "wsl_exec"):
        # wsl_exec is the pre-rename alias: same handler, backend forced to wsl.
        backend = "wsl" if name == "wsl_exec" else arguments.get("backend", "auto")
        res = exec_backend.run_command(
            command=arguments["command"],
            workdir=arguments.get("workdir"),
            backend=backend,
            timeout_sec=int(arguments.get("timeout_sec", 300)),
            distro=arguments.get("distro", "Ubuntu"),
            as_root=bool(arguments.get("as_root", False)),
            setup_toolchain=bool(arguments.get("setup_toolchain", True)),
        )
        return {"content": [{"type": "text", "text": _compact(res)}]}

    if name == "logout":
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(cdp_url)
            await silence_media_on_browser(browser)
            page = await find_assessment_page(browser, arguments.get("tab_keyword"))
            if not page:
                # Any Coursera tab works for a logout; open one if needed.
                context = browser.contexts[0] if browser.contexts else await browser.new_context()
                page = await new_page_without_raising(context)
                await page.goto("https://www.coursera.org", wait_until="domcontentloaded")
            res = await logout_coursera(page)
            return {"content": [{"type": "text", "text": _compact(res)}]}

    if name == "submit_peer_assignment":
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(cdp_url)
            await silence_media_on_browser(browser)
            page = await find_assessment_page(browser, arguments.get("tab_keyword"))
            if not page:
                return {"isError": True, "content": [{"type": "text", "text": "No assessment page found."}]}
            prm = PeerReviewManager(page)
            res = prm.submit_peer_assignment(
                title=arguments["title"],
                report_pdf_path=arguments["report_pdf_path"],
                video_url=arguments.get("video_url", "")
            )
            return {"content": [{"type": "text", "text": _compact(res)}]}

    if name == "complete_peer_reviews":
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(cdp_url)
            await silence_media_on_browser(browser)
            page = await find_assessment_page(browser, arguments.get("tab_keyword"))
            if not page:
                return {"isError": True, "content": [{"type": "text", "text": "No assessment page found."}]}
            prm = PeerReviewManager(page)
            cnt = int(arguments.get("count", 4))
            res = prm.complete_peer_reviews(count=cnt)
            return {"content": [{"type": "text", "text": _compact(res)}]}

    if name == "auto_solve_current_assignment":
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(cdp_url)
            await silence_media_on_browser(browser)
            page = await find_assessment_page(browser, arguments.get("tab_keyword"))
            if not page:
                return {"isError": True, "content": [{"type": "text", "text": "No assessment page found."}]}
            
            url = page.url.lower()
            text = (await page.evaluate("() => document.body.innerText")).lower()

            if "/peer/" in url or "give-feedback" in url or "reviews" in text:
                prm = PeerReviewManager(page)
                t_info = prm.detect_peer_task(url, text)
                if t_info.get("mode") == "review":
                    res = prm.complete_peer_reviews(count=t_info.get("reviews_left") or 4)
                    return {"content": [{"type": "text", "text": _compact({"type": "peer_review", "result": res})}]}
                else:
                    return {"content": [{"type": "text", "text": _compact({"type": "peer_submission_ready", "info": t_info})}]}

            elif "programming" in url or "upload files and submit" in text:
                pm = ProgrammingAssignmentManager(cdp_url=cdp_url)
                spec = await pm.extract_task_spec(tab_keyword=arguments.get("tab_keyword"))
                return {"content": [{"type": "text", "text": _compact({"type": "programming_assignment", "spec": spec})}]}

            else:
                adapter = get_lms_adapter(page)
                questions = await adapter.extract_questions_async()
                return {"content": [{"type": "text", "text": _compact({"type": "quiz", "questions_count": len(questions), "sample": questions[:2]})}]}

    if name == "crawl_syllabus":
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(cdp_url)
            await silence_media_on_browser(browser)
            page = await find_assessment_page(browser)
            if not page:
                return {"isError": True, "content": [{"type": "text", "text": "No assessment page found."}]}
            crawler = SyllabusCrawler(page=page)
            res = await crawler.crawl_course_assignments(arguments["course_url"])
            return {"content": [{"type": "text", "text": _compact(res)}]}

    if name == "auto_complete_entire_course":
        concurrency = arguments.get("max_concurrency")
        pref_direct = arguments.get("prefer_direct_api", True)
        orchestrator = CourseOrchestrator(cdp_url=cdp_url, max_concurrency=concurrency)
        res = await orchestrator.auto_complete_course(
            course_url=arguments["course_url"],
            prefer_direct_api=pref_direct
        )
        return {"content": [{"type": "text", "text": _compact(res)}]}

    if name == "auto_complete_specialization":
        spec_url = arguments["specialization_url"]
        max_c = arguments.get("max_courses")
        concurrency = arguments.get("max_concurrency")
        orchestrator = CourseOrchestrator(cdp_url=cdp_url, max_concurrency=concurrency)
        res = await orchestrator.auto_complete_specialization(
            spec_url=spec_url,
            max_courses=max_c
        )
        return {"content": [{"type": "text", "text": _compact(res)}]}

    if name == "auto_complete_courses":
        concurrency = arguments.get("max_concurrency")
        pref_direct = arguments.get("prefer_direct_api", True)
        orchestrator = CourseOrchestrator(cdp_url=cdp_url, max_concurrency=concurrency)
        res = await orchestrator.auto_complete_courses(
            course_urls=arguments["course_urls"],
            prefer_direct_api=pref_direct
        )
        return {"content": [{"type": "text", "text": _compact(res)}]}

    # Browser tools: if a manager registered a live page-provider,
    # reuse its persistent CDP connection instead of reconnecting.
    for _provider in list(_SHARED_PAGE_PROVIDERS):
        try:
            _shared_page = await _provider(arguments.get("tab_keyword"))
        except Exception:
            _shared_page = None
        if _shared_page is not None:
            return await _dispatch_browser_tool(name, arguments, _shared_page, cdp_url)

    # Browser tools via CDP
    async with async_playwright() as p:
        try:
            browser = await p.chromium.connect_over_cdp(cdp_url)
            await silence_media_on_browser(browser)
        except Exception as e:
            return {"isError": True, "content": [{"type": "text", "text": f"CDP Connection failed: {e}. Ensure browser launched with --remote-debugging-port=9222"}]}

        page = await find_assessment_page(browser, arguments.get("tab_keyword"))
        if not page:
            return {"isError": True, "content": [{"type": "text", "text": "No browser tabs open. Please open your quiz in the browser."}]}

        return await _dispatch_browser_tool(name, arguments, page, cdp_url)

async def _dispatch_browser_tool(name: str, arguments: Dict[str, Any], page, cdp_url: str) -> Dict[str, Any]:
    adapter = get_lms_adapter(page)

    if name == "prepare_packet":
        questions = await adapter.extract_questions_async()
        quiz_id = arguments.get("quiz_id")
        if not quiz_id:
            try:
                _title = await page.title()
            except Exception:
                _title = ""
            _slug = (page.url or "").split("?")[0].rstrip("/").split("/")[-1]
            quiz_id = f"{_title} [{_slug}]" if _title else (_slug or "assessment")
        packet = packet_mgr.build_packet(quiz_id=quiz_id, questions=questions)
        return {"content": [{"type": "text", "text": json.dumps(packet, separators=(",", ":"))}]}

    elif name == "apply_packet":
        state = packet_mgr.load_state(arguments.get("packet_id", ""))
        if not state:
            return {"isError": True, "content": [{"type": "text", "text": "Unknown or expired packet_id. Call prepare_packet first."}]}
        merged = packet_mgr.merge_answers(state, arguments.get("answers", {}))
        answers = merged["answers"]
        want_submit = arguments.get("submit", True)
        # Same 80% FLOOR as solve_batch: below it, fill only and
        # burn NO attempt; the receipt names the questions the
        # agent still has to solve (its job, never the human's).
        if want_submit and merged["coverage_pct"] < 80.0:
            if answers:
                await adapter.batch_fill_answers_async(answers, auto_submit=False)
            _by_idx = {q.get("index", 0): q for q in state.get("questions", [])}
            _remaining = []
            for _i in merged["remaining_unknown"]:
                _q = _by_idx.get(_i, {})
                _remaining.append({"i": _i, "t": _q.get("type", "radio"), "q": _q.get("prompt", ""),
                                   "o": [o.get("text", "") if isinstance(o, dict) else str(o) for o in _q.get("options", [])]})
            return {"content": [{"type": "text", "text": json.dumps({
                "status": "NEEDS_REVIEW_NOT_SUBMITTED", "submitted": False,
                "coverage_pct": merged["coverage_pct"], "packet_id": state["packet_id"],
                "errors": merged["errors"], "remaining_questions": _remaining,
                "message": "Coverage below the 80% floor: filled known answers only, did NOT submit (no attempt used). Solve the remaining questions and call apply_packet again with the same packet_id."}, separators=(",", ":"))}]}
        fill_results = await adapter.batch_fill_answers_async(answers, auto_submit=False)
        if not want_submit:
            return {"content": [{"type": "text", "text": json.dumps({
                "status": "FILLED_NOT_SUBMITTED", "submitted": False, "packet_id": state["packet_id"],
                "coverage_pct": merged["coverage_pct"], "filled": len(answers),
                "errors": merged["errors"], "fill_results": fill_results}, separators=(",", ":"))}]}
        submitted = await adapter.submit_assessment_async()
        receipt = {"status": "SUBMITTED", "submitted": bool(submitted), "packet_id": state["packet_id"],
                   "coverage_pct": merged["coverage_pct"], "known_count": len(state.get("known", {})),
                   "host_count": merged["accepted"], "errors": merged["errors"]}
        if submitted:
            await asyncio.sleep(2)
            try:
                fb = await adapter.extract_feedback_async()
            except Exception:
                fb = {}
            _fb_map = fb.get("feedback", {}) if isinstance(fb, dict) else {}
            if _fb_map:
                _attempt = attempt_mgr.next_attempt_num(state["quiz_id"])
                attempt_mgr.record_attempt(
                    quiz_id=state["quiz_id"], attempt_num=_attempt,
                    questions=state.get("questions", []), answers=answers,
                    feedback=_fb_map, score_pct=fb.get("score_pct"))
                _wrong = []
                for _k, _v in _fb_map.items():
                    if _v is False:
                        try:
                            _wrong.append(int(_k))
                        except (TypeError, ValueError):
                            pass
                _passed = bool(fb.get("passed")) if fb.get("passed") is not None else (fb.get("score_pct") or 0) >= 80.0
                receipt.update({"status": "PASSED" if _passed else "FAILED",
                                "score_pct": fb.get("score_pct"), "attempt": _attempt,
                                "wrong_indices": _wrong})
                if _passed:
                    packet_mgr.delete_state(state["packet_id"])
                    receipt["packet_id"] = None
                elif _attempt >= 10:
                    # 10-attempt safety cap: stop honestly, do not burn more.
                    receipt.update({"next_action": "CAP_REACHED", "retry_required": False,
                                    "attempts_remaining": 0,
                                    "next": "Safety cap of 10 attempts reached. Report this quiz as FAILED honestly - do not re-attempt it in this run."})
                else:
                    # A FAILED quiz is UNFINISHED work. The receipt says so in
                    # machine-readable fields, not just prose, so the host
                    # agent cannot read it as "submitted, task done".
                    receipt.update({"next_action": "RETRY", "retry_required": True,
                                    "attempts_remaining": 10 - _attempt,
                                    "next": f"FAILED (attempt {_attempt}/10) - this quiz is NOT done. You MUST call prepare_packet again in this same run: it returns a delta packet with only the still-wrong questions (correct ones are now locked, wrong options eliminated). Stop only on PASSED, the 10-attempt cap, a Coursera attempt lock, or nothing new to submit."})
            else:
                receipt["status"] = "SUBMITTED_FEEDBACK_PENDING"
                receipt["next"] = "Feedback not readable yet - call get_feedback, then record_quiz_analysis with this packet's quiz_id."
        return {"content": [{"type": "text", "text": json.dumps(receipt, separators=(",", ":"))}]}

    if name == "extract_questions":
        questions = await adapter.extract_questions_async()
        return {"content": [{"type": "text", "text": _compact(questions)}]}

    elif name == "fill_answer":
        idx = arguments["question_index"]
        val = arguments["value"]
        ok = await adapter.fill_answer_async(idx, val)
        return {"content": [{"type": "text", "text": json.dumps({"question_index": idx, "success": ok})}]}

    elif name == "solve_batch":
        answers = arguments["answers"]
        auto_sub = arguments.get("auto_submit", False)
        # 80% FLOOR on this path too (previously solve_batch auto-submitted
        # with NO gate at all). The floor is a wasted-attempt guard, NOT
        # a score target - the target is the maximum grade, every
        # question genuinely answered. When auto_submit is requested, count the
        # questions first; if the supplied answers cover < 80% of them,
        # fill the known answers only and DO NOT submit (0 attempts used).
        gate_blocked = False
        coverage_pct = None
        total_q = 0
        unknown_detail = []
        _qs = []
        if auto_sub:
            try:
                if hasattr(adapter, "extract_questions_async"):
                    _qs = await adapter.extract_questions_async()
                elif hasattr(adapter, "extract_questions"):
                    _qs = adapter.extract_questions()
                    if asyncio.iscoroutine(_qs):
                        _qs = await _qs
                else:
                    _qs = []
                total_q = len(_qs or [])
            except Exception:
                total_q = 0
            if total_q:
                coverage_pct = round(100.0 * len(answers) / total_q, 1)
                if coverage_pct < 80.0:
                    gate_blocked = True
                    _answered = set()
                    for _k in answers:
                        try:
                            _answered.add(int(_k))
                        except (TypeError, ValueError):
                            pass
                    # The unknown questions go back to the agent WITH
                    # their text: solving them is the agent's job (the
                    # human never does a quiz). It works them out and
                    # re-calls solve_batch with the merged full set -
                    # still the same single attempt, nothing submitted yet.
                    for _q in (_qs or []):
                        _qi = _q.get("index", 0)
                        if _qi not in _answered:
                            unknown_detail.append({
                                "index": _qi,
                                "prompt": _q.get("prompt", ""),
                                "options": [
                                    (o.get("text", "") if isinstance(o, dict) else str(o))
                                    for o in _q.get("options", [])
                                ],
                            })
        fill_auto = auto_sub and not gate_blocked
        if hasattr(adapter, "batch_fill_answers_async"):
            results = await adapter.batch_fill_answers_async(answers, auto_submit=fill_auto)
        elif hasattr(adapter, "batch_fill_answers"):
            results = adapter.batch_fill_answers(answers, auto_submit=fill_auto)
        else:
            results = {}
            for q_idx, val in answers.items():
                results[str(q_idx)] = await adapter.fill_answer_async(int(q_idx), val)
            if fill_auto:
                await adapter.submit_assessment_async()
        if gate_blocked:
            return {"content": [{"type": "text", "text": json.dumps({
                "submitted": False,
                "status": "NEEDS_REVIEW_NOT_SUBMITTED",
                "coverage_pct": coverage_pct,
                "unknown_count": total_q - len(answers),
                "unknown_questions": unknown_detail,
                "message": "Known answers cover < 80% of questions: filled known answers only, did NOT submit (no attempt used). Solve or review the unknown questions, then submit.",
                "fill_results": results
            }, separators=(",", ":"))}]}
        return {"content": [{"type": "text", "text": _compact(results)}]}

    elif name == "submit_assessment":
        conf = float(arguments.get("predicted_confidence_pct", 100.0))
        force = arguments.get("force", False)
        if not force:
            allowed, reason = attempt_mgr.verify_attempt_budget(conf)
            if not allowed:
                return {"isError": True, "content": [{"type": "text", "text": reason}]}
    
        submitted = await adapter.submit_assessment_async()
        return {"content": [{"type": "text", "text": json.dumps({"submitted": submitted})}]}

    elif name == "get_feedback":
        fb = await adapter.extract_feedback_async()
        if isinstance(fb, dict):
            _passed = fb.get("passed")
            if _passed is None and fb.get("score_pct") is not None:
                _passed = fb["score_pct"] >= 80.0
            fb["status"] = "PASSED" if _passed is True else ("FAILED" if _passed is False else "UNKNOWN")
            if _passed is False:
                fb["next_action"] = "RETRY"
                fb["retry_required"] = True
                fb["next"] = ("FAILED - this quiz is NOT done. Re-attempt it in this same run: "
                              "call prepare_packet for a delta packet (packet flow) or re-solve the wrong "
                              "questions and resubmit (manual flow). Correct answers stay locked, wrong "
                              "options stay eliminated. Stop only on PASSED, the 10-attempt cap, a Coursera "
                              "attempt lock, or nothing new to submit.")
        return {"content": [{"type": "text", "text": _compact(fb)}]}

    return {"isError": True, "content": [{"type": "text", "text": f"Unknown browser tool: {name}"}]}


    return {"isError": True, "content": [{"type": "text", "text": f"Unknown tool: {name}"}]}


def run_mcp_server():
    """Runs stdio JSON-RPC MCP server loop."""
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue

        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params", {})

        if method == "tools/list":
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": active_tools()}
            }
        elif method == "tools/call":
            tool_name = params.get("name")
            tool_args = params.get("arguments", {})
            try:
                res = asyncio.run(handle_call_tool(tool_name, tool_args))
                resp = {"jsonrpc": "2.0", "id": req_id, "result": res}
            except Exception as e:
                resp = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32603, "message": str(e)}}
        elif method == "initialize":
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "agentic-helper", "version": "1.0.0"}
                }
            }
        else:
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {}}

        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    if "--list-tools" in sys.argv:
        # One-command health check: proves the server code loads and
        # lists its tools without starting the stdio loop.
        names = [tool["name"] for tool in active_tools()]
        print(f"agentic-helper MCP server OK - {len(names)} tools:")
        for _n in names:
            print(f"  {_n}")
    else:
        run_mcp_server()
