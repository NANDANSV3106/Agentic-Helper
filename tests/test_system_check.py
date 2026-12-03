"""System check (2026-11-30, extended 2026-12-01): per-machine CPU/RAM/disk
-> recommended tabs, and the engine picks it automatically.

Nandan asked how to know each system because the tool is used by
different users on different laptops. 2026-12-01 he asked for the
feature itself: the max tabs come from the processor and RAM size -
one tab per 2 CPU cores, 1 GB RAM per tab after a 4 GB reserve, capped
at 8. Omitting max_concurrency anywhere (orchestrator, scheduler, MCP
tools, CLI) means "let this machine's specs decide". The recommendation
is a starting point to test live, not a guarantee. Tests fake the
hardware readers - no real machine is touched, and the real Linux RAM
reader is exercised against the live /proc/meminfo only to prove it
returns a sane number.
"""
import json
import subprocess
import sys
from pathlib import Path

from quiz_pilot import system_check as sc

ROOT = Path(__file__).resolve().parents[1]
INSTRUCTION_FILES = ["AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules",
                     ".github/copilot-instructions.md",
                     ".agents/skills/agentic-helper/SKILL.md",
                     ".gemini/skills/agentic-helper/SKILL.md"]


class _Usage:
    def __init__(self, total, free):
        self.total = total
        self.free = free
        self.used = total - free


def _detect(cpu=16, ram_gb=16.0, free_gb=100.0, total_gb=500.0):
    return sc.detect_system(
        _cpu_count=lambda: cpu,
        _ram_bytes=(lambda: int(ram_gb * sc.GB)) if ram_gb is not None else (lambda: None),
        _disk_usage=lambda p: _Usage(int(total_gb * sc.GB), int(free_gb * sc.GB)),
        _which=lambda n: None)


# ---------- recommendation table: CPU + RAM decide, cap 8 ----------

def test_nandans_machine_gets_8():
    # i7-14650HX: 24 logical cores, 16 GB RAM - CPU allows 12, RAM 12,
    # the 8-tab ceiling binds.
    tabs, reasons = sc.recommend_tabs(24, 16.0, 100.0)
    assert tabs == 8
    assert any("24 CPU cores" in r for r in reasons)
    assert any("16.0 GB RAM" in r for r in reasons)


def test_strong_machine_gets_8():
    tabs, _ = sc.recommend_tabs(16, 16.0, 100.0)
    assert tabs == 8


def test_8gb_8core_gets_4():
    tabs, _ = sc.recommend_tabs(8, 8.0, 100.0)
    assert tabs == 4


def test_6gb_laptop_gets_2():
    tabs, _ = sc.recommend_tabs(8, 6.0, 100.0)
    assert tabs == 2


def test_4gb_laptop_gets_1():
    # 4 GB reserve for Windows + IDE leaves nothing for a second tab.
    tabs, _ = sc.recommend_tabs(8, 4.0, 100.0)
    assert tabs == 1


def test_few_cores_caps_tabs():
    tabs, reasons = sc.recommend_tabs(2, 16.0, 100.0)
    assert tabs == 1
    assert any("2 CPU cores" in r for r in reasons)


def test_tiny_disk_caps_tabs():
    tabs, _ = sc.recommend_tabs(16, 16.0, 1.0)
    assert tabs == 2


def test_never_above_8_whatever_the_hardware():
    tabs, _ = sc.recommend_tabs(64, 128.0, 2000.0)
    assert tabs == 8


def test_unknown_ram_does_not_limit():
    tabs, reasons = sc.recommend_tabs(16, None, 100.0)
    assert tabs == 8
    assert any("could not be read" in r for r in reasons)


def test_unknown_everything_safe_default_4():
    tabs, reasons = sc.recommend_tabs(None, None, None)
    assert tabs == 4
    assert any("safe default 4" in r for r in reasons)


def test_weakest_machine_gets_1_not_zero():
    tabs, _ = sc.recommend_tabs(1, 1.0, 1.0)
    assert tabs == 1


# ---------- resolve_max_concurrency ----------

def test_resolve_explicit_number_honoured_and_clamped():
    assert sc.resolve_max_concurrency(3) == 3
    assert sc.resolve_max_concurrency(12) == 8
    assert sc.resolve_max_concurrency(0) == 1
    assert sc.resolve_max_concurrency("6") == 6
    assert sc.resolve_max_concurrency("junk") == 4


def test_resolve_none_uses_detection(monkeypatch):
    monkeypatch.setattr(sc, "detect_system",
                        lambda: {"recommended_tabs": 6})
    assert sc.resolve_max_concurrency(None) == 6


def test_resolve_none_falls_back_to_4_when_detection_fails(monkeypatch):
    def _boom():
        raise RuntimeError("no hardware info")

    monkeypatch.setattr(sc, "detect_system", _boom)
    assert sc.resolve_max_concurrency(None) == 4


# ---------- auto-select in orchestrator / scheduler ----------

def test_orchestrator_default_stays_4():
    from quiz_pilot.course_orchestrator import CourseOrchestrator
    assert CourseOrchestrator().max_concurrency == 4


def test_orchestrator_none_means_auto(monkeypatch):
    from quiz_pilot import course_orchestrator as co
    monkeypatch.setattr(sc, "resolve_max_concurrency",
                        lambda n: 7 if n is None else n)
    assert co.CourseOrchestrator(max_concurrency=None).max_concurrency == 7


def test_orchestrator_explicit_number_clamped_to_8():
    from quiz_pilot.course_orchestrator import CourseOrchestrator
    assert CourseOrchestrator(max_concurrency=12).max_concurrency == 8


def test_scheduler_default_stays_4():
    from quiz_pilot.tab_scheduler import AsyncTabScheduler
    assert AsyncTabScheduler().max_concurrency == 4


def test_scheduler_none_means_auto(monkeypatch):
    from quiz_pilot import tab_scheduler as ts
    monkeypatch.setattr(sc, "resolve_max_concurrency",
                        lambda n: 7 if n is None else n)
    assert ts.AsyncTabScheduler(max_concurrency=None).max_concurrency == 7


def test_scheduler_explicit_number_clamped_to_8():
    from quiz_pilot.tab_scheduler import AsyncTabScheduler
    assert AsyncTabScheduler(max_concurrency=12).max_concurrency == 8


# ---------- detection ----------

def test_detect_system_strong_machine():
    info = _detect()
    assert info["cpu_count"] == 16
    assert info["total_ram_gb"] == 16.0
    assert info["free_disk_gb"] == 100.0
    assert info["recommended_tabs"] == 8
    assert info["wsl"] is False


def test_detect_system_weak_machine():
    info = _detect(cpu=4, ram_gb=4.0, free_gb=50.0)
    assert info["recommended_tabs"] == 1


def test_detect_system_reports_env_pieces():
    info = sc.detect_system(
        _cpu_count=lambda: 8,
        _ram_bytes=lambda: int(8 * sc.GB),
        _disk_usage=lambda p: _Usage(int(200 * sc.GB), int(50 * sc.GB)),
        _which=lambda n: r"C:\Windows\System32\bash.exe" if n == "bash" else None)
    assert info["bash"] is not None
    assert info["gpp"] is None
    assert info["recommended_tabs"] == 4


def test_real_linux_ram_reader_returns_sane_number():
    if not sys.platform.startswith("linux"):
        return
    ram = sc._total_ram_bytes_linux()
    assert ram is not None and ram > 0


def test_format_report_names_the_number_and_why():
    report = sc.format_report(_detect(cpu=4, ram_gb=4.0, free_gb=50.0))
    assert "Recommended tabs: 1" in report
    assert "4.0 GB RAM" in report
    assert "starting point to test live" in report


# ---------- CLI ----------

def test_cli_text_runs_on_this_machine():
    res = subprocess.run([sys.executable, "-m", "quiz_pilot.system_check"],
                         cwd=ROOT, capture_output=True, text=True)
    assert res.returncode == 0
    assert "Recommended tabs:" in res.stdout


def test_cli_json_is_parseable_and_capped():
    res = subprocess.run([sys.executable, "-m", "quiz_pilot.system_check", "--json"],
                         cwd=ROOT, capture_output=True, text=True)
    assert res.returncode == 0
    info = json.loads(res.stdout)
    assert 1 <= info["recommended_tabs"] <= 8
    assert "reasons" in info and info["reasons"]


# ---------- instruction files ----------

def test_system_check_rule_in_all_instruction_files():
    missing = [f for f in INSTRUCTION_FILES
               if "System Check Rule" not in (ROOT / f).read_text(encoding="utf-8")]
    assert not missing, f"System Check Rule missing from: {missing}"


def test_system_check_rule_never_exceeds_8_in_all_files():
    for f in INSTRUCTION_FILES:
        text = (ROOT / f).read_text(encoding="utf-8")
        assert "never above 8" in text, f


def test_tab_limit_rule_in_all_instruction_files():
    for f in INSTRUCTION_FILES:
        text = (ROOT / f).read_text(encoding="utf-8")
        assert "Tab Limit Rule" in text, f
        assert "fewer pending quizzes than the limit" in text, f
        assert "next course" in text, f


def test_tabs_always_busy_rule_in_all_instruction_files():
    for f in INSTRUCTION_FILES:
        text = (ROOT / f).read_text(encoding="utf-8")
        assert "Tabs Always Busy" in text, f
        assert "mixed kinds across tabs is expected" in text, f
