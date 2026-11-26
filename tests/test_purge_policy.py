"""Per-quiz purge policy (2026-11-03).

The agent must never wipe the whole .assessment_cache after a pass:
purge_all() erases every quiz's verified memory AND all Host-Packet
state (.assessment_cache/packets/), which a multi-quiz or
specialization run depends on. The settled policy is:
- on a pass, purge ONLY the finished quiz via purge_cache(quiz_id);
- a full wipe is manual-only (the user running `agentic-helper clean`).
"""
import json
import os
from pathlib import Path

from quiz_pilot.attempt_protector import FastAttemptManager

ROOT = Path(__file__).resolve().parents[1]
INSTRUCTION_FILES = [
    ".agents/skills/agentic-helper/SKILL.md",
    ".gemini/skills/agentic-helper/SKILL.md",
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".cursorrules",
    ".github/copilot-instructions.md",
]


def test_purge_cache_removes_only_that_quiz(tmp_path):
    cache = tmp_path / "cache"
    mgr = FastAttemptManager(base_cache_dir=str(cache))
    quiz_a = "Quiz A [course-a]"
    quiz_b = "Quiz B [course-b]"
    a_json = cache / f"{quiz_a}_attempt_1.json"
    a_md = cache / f"{quiz_a}_analysis.md"
    b_json = cache / f"{quiz_b}_attempt_1.json"
    packets = cache / "packets"
    packets.mkdir(parents=True, exist_ok=True)
    pkt = packets / "pkt-abc123.json"
    for p in (a_json, a_md, b_json, pkt):
        p.write_text("{}", encoding="utf-8")

    mgr.purge_cache(quiz_a)

    assert not a_json.exists()
    assert not a_md.exists()
    # Other quizzes' memory and Host-Packet state survive untouched.
    assert b_json.exists()
    assert pkt.exists()
    assert cache.exists()


def test_purge_course_cache_removes_only_that_course(tmp_path):
    cache = tmp_path / "cache"
    mgr = FastAttemptManager(base_cache_dir=str(cache))
    quiz_a = "Quiz A [course-a]"
    quiz_b = "Quiz B [course-b]"
    (cache / f"{quiz_a}_attempt_1.json").write_text("{}", encoding="utf-8")
    (cache / f"{quiz_a}_attempt_1.md").write_text("{}", encoding="utf-8")
    (cache / f"{quiz_a}_analysis.md").write_text("{}", encoding="utf-8")
    (cache / f"{quiz_b}_attempt_1.json").write_text("{}", encoding="utf-8")
    (cache / "quiz_analysis.md").write_text("shared record", encoding="utf-8")
    packets = cache / "packets"
    packets.mkdir(parents=True, exist_ok=True)
    (packets / "pkt-a.json").write_text(
        json.dumps({"quiz_id": quiz_a, "packet_id": "pkt-a"}), encoding="utf-8"
    )
    (packets / "pkt-b.json").write_text(
        json.dumps({"quiz_id": quiz_b, "packet_id": "pkt-b"}), encoding="utf-8"
    )
    (packets / "pkt-broken.json").write_text("not json", encoding="utf-8")
    telemetry = cache / "telemetry"
    telemetry.mkdir(parents=True, exist_ok=True)
    (telemetry / "tool_calls.jsonl").write_text("{}", encoding="utf-8")
    (cache / "screenshots").mkdir(parents=True, exist_ok=True)
    (cache / "screenshots" / "quiz-a.png").write_text("png", encoding="utf-8")
    mgr.quiz_memory[quiz_a] = {"questions": {}}
    mgr.quiz_memory[quiz_b] = {"questions": {}}

    result = mgr.purge_course_cache("course-a")

    assert result["attempt_files"] == 3
    assert result["packet_files"] == 1
    assert result["memory_buckets"] == 1
    assert not (cache / f"{quiz_a}_attempt_1.json").exists()
    assert not (cache / f"{quiz_a}_attempt_1.md").exists()
    assert not (cache / f"{quiz_a}_analysis.md").exists()
    assert not (packets / "pkt-a.json").exists()
    assert quiz_a not in mgr.quiz_memory
    # Other course, shared record, telemetry, screenshots and the
    # unreadable packet file all survive untouched.
    assert (cache / f"{quiz_b}_attempt_1.json").exists()
    assert (packets / "pkt-b.json").exists()
    assert (packets / "pkt-broken.json").exists()
    assert (cache / "quiz_analysis.md").exists()
    assert (telemetry / "tool_calls.jsonl").exists()
    assert (cache / "screenshots" / "quiz-a.png").exists()
    assert quiz_b in mgr.quiz_memory


def test_purge_course_cache_invalid_slug_deletes_nothing(tmp_path):
    cache = tmp_path / "cache"
    mgr = FastAttemptManager(base_cache_dir=str(cache))
    target = cache / "Quiz A [course-a]_attempt_1.json"
    target.write_text("{}", encoding="utf-8")
    for bad in ("", "  ", "../course-a", "course/a"):
        result = mgr.purge_course_cache(bad)
        assert result["attempt_files"] == 0
        assert result["packet_files"] == 0
        assert "error" in result
        assert target.exists()


def test_instruction_files_direct_per_quiz_purge_only():
    for rel in INSTRUCTION_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "purge_cache(quiz_id)" in text, f"{rel}: missing per-quiz purge directive"
        assert "purge_course_cache" in text, f"{rel}: missing course-completion purge directive"
        for line in text.splitlines():
            if "purge_all" in line:
                assert ("NEVER" in line) or ("Never" in line), (
                    f"{rel}: purge_all mentioned without a prohibition: {line.strip()[:100]}"
                )


def test_purge_course_cache_needs_qualified_titles(tmp_path):
    """Regression (2026-11-26): the single-course path once passed raw
    titles to the pool, so attempt files carried no [slug] marker and
    purge_course_cache matched nothing - the cache silently stayed.
    Only files whose quiz title carries the '[slug]' tag belong to
    the course and get deleted."""
    cache = tmp_path / "cache"
    mgr = FastAttemptManager(base_cache_dir=str(cache))
    raw = cache / "Homework 1_attempt_1.json"
    qualified = cache / "Homework 1 [course-a]_attempt_1.json"
    raw.write_text("{}", encoding="utf-8")
    qualified.write_text("{}", encoding="utf-8")

    result = mgr.purge_course_cache("course-a")

    assert result["attempt_files"] == 1
    assert raw.exists()  # unqualified title: not matched, left alone
    assert not qualified.exists()


def test_purge_all_temp_removes_everything_and_clears_memory(tmp_path):
    """Temp cleanup (2026-11-27): after a verified-complete run ALL
    temp files go - the whole .assessment_cache folder - and the
    in-memory quiz_memory is cleared too."""
    cache = tmp_path / "cache"
    mgr = FastAttemptManager(base_cache_dir=str(cache))
    (cache / "Quiz A [course-a]_attempt_1.json").write_text("{}", encoding="utf-8")
    (cache / "Quiz B [course-b]_attempt_1.json").write_text("{}", encoding="utf-8")
    packets = cache / "packets"
    packets.mkdir(parents=True, exist_ok=True)
    (packets / "pkt-abc123.json").write_text("{}", encoding="utf-8")
    (cache / "quiz_analysis.md").write_text("# record", encoding="utf-8")
    telemetry = cache / "telemetry"
    telemetry.mkdir(parents=True, exist_ok=True)
    (telemetry / "tool_calls.jsonl").write_text("{}\n", encoding="utf-8")
    (cache / "screenshots").mkdir(parents=True, exist_ok=True)
    (cache / "screenshots" / "shot.png").write_text("x", encoding="utf-8")
    mgr.quiz_memory["Quiz A [course-a]"] = {"q": "a"}
    mgr.quiz_memory["Quiz B [course-b]"] = {"q": "b"}

    result = mgr.purge_all_temp()

    assert result == {"temp_files_removed": 6}
    assert not (cache / "Quiz A [course-a]_attempt_1.json").exists()
    assert not (cache / "Quiz B [course-b]_attempt_1.json").exists()
    assert not (packets / "pkt-abc123.json").exists()
    assert not (cache / "quiz_analysis.md").exists()
    assert not (telemetry / "tool_calls.jsonl").exists()
    assert not (cache / "screenshots" / "shot.png").exists()
    assert mgr.quiz_memory == {}
