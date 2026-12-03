"""Per-machine system check (2026-11-30): how many parallel tabs this
laptop can safely handle, so the same fixed tab limit is not blindly
used on every machine.

Nandan asked (2026-11-29) how to know each system, because the tool
is used by different users on different laptops. What the tool already
detected - WSL, g++, bash/PowerShell in exec_backend.detect_environment
and Chrome presence - says nothing about the tab limit. This reads the
three things that decide it: CPU cores, total RAM, free disk.

Stdlib only, so it runs on any Windows laptop with plain Python - no
psutil, no new dependency. Windows reads RAM through
GlobalMemoryStatusEx; Linux falls back to /proc/meminfo (so the VM
tests can exercise the real reader); anything else reports RAM as
unknown instead of guessing.

The recommendation is a starting point to test live, not a guarantee:
Coursera throttling and the agent keeping track of tabs matter too.
The recommendation comes from the hardware itself: one tab per 2 CPU cores, 1 GB RAM per tab after a 4 GB reserve for Windows and the IDE, capped at 8 - beyond that the agent's attention thins and Coursera may throttle. A weak machine gets fewer: a 4 GB laptop gets 1. The live proof the number works is
peak_tabs in a run result when that many assignments were pending.

Usage (run once per machine, before the first run on it):
    python -m quiz_pilot.system_check
    python -m quiz_pilot.system_check --json
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

MAX_TABS = 8
GB = 1024 ** 3


def _total_ram_bytes_windows() -> Optional[int]:
    """Total physical RAM on Windows via GlobalMemoryStatusEx."""
    try:
        kernel32 = ctypes.windll.kernel32

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(status)
        if not kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
        return int(status.ullTotalPhys)
    except Exception:
        return None


def _total_ram_bytes_linux() -> Optional[int]:
    """Total physical RAM on Linux via /proc/meminfo."""
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    parts = line.split()
                    return int(parts[1]) * 1024
    except Exception:
        return None
    return None


def _total_ram_bytes() -> Optional[int]:
    if sys.platform.startswith("win"):
        return _total_ram_bytes_windows()
    if sys.platform.startswith("linux"):
        return _total_ram_bytes_linux()
    return None


def recommend_tabs(cpu_count: Optional[int],
                   total_ram_gb: Optional[float],
                   free_disk_gb: Optional[float]) -> Tuple[int, List[str]]:
    """Recommend a safe parallel-tab count from CPU cores and RAM.

    Formula, kept transparent so the user can see why:
    - CPU: one tab per 2 cores (a tab's browser + Playwright + solver work).
    - RAM: 1 GB per tab after a 4 GB reserve for Windows and the IDE.
    - Disk: under 2 GB free caps at 2 tabs, under 5 GB caps at 3.
    The recommendation is the smallest of those, never below 1, never
    above MAX_TABS. Unknown inputs do not limit the recommendation;
    they are reported as unknown instead of guessed. When nothing at
    all could be read, the safe default is 4.
    """
    reasons: List[str] = []
    limits: List[int] = []

    if cpu_count is None:
        reasons.append("CPU core count could not be read, so it does not limit the recommendation")
    else:
        cpu_tabs = max(1, int(cpu_count) // 2)
        limits.append(cpu_tabs)
        reasons.append(f"{cpu_count} CPU cores - 1 tab per 2 cores = {cpu_tabs} tabs by CPU")

    if total_ram_gb is None:
        reasons.append("RAM could not be read on this machine, so RAM does not limit the recommendation")
    else:
        ram_tabs = max(1, int(total_ram_gb - 4))
        limits.append(ram_tabs)
        reasons.append(f"{total_ram_gb:.1f} GB RAM - 1 GB per tab after a 4 GB reserve = {ram_tabs} tabs by RAM")

    if free_disk_gb is None:
        reasons.append("free disk could not be read, so it does not limit the recommendation")
    elif free_disk_gb < 2:
        limits.append(2)
        reasons.append(f"only {free_disk_gb:.1f} GB free disk - 2 tabs; free space first, the portable toolchain and recordings need room")
    elif free_disk_gb < 5:
        limits.append(3)
        reasons.append(f"only {free_disk_gb:.1f} GB free disk - 3 tabs")
    else:
        reasons.append(f"{free_disk_gb:.1f} GB free disk - does not limit the recommendation")

    if not limits:
        recommended = 4
        reasons.append("CPU and RAM could not be read - safe default 4 tabs")
    else:
        recommended = min(limits)
    recommended = max(1, min(MAX_TABS, recommended))
    reasons.append(f"tab ceiling: never above {MAX_TABS}, whatever the hardware says - beyond this the agent's attention thins and Coursera may throttle")
    return recommended, reasons


def resolve_max_concurrency(max_concurrency=None) -> int:
    """The tab count a run actually uses.

    An explicit number is honoured and clamped to 1..MAX_TABS. When
    omitted (None), the number comes from this machine's CPU and RAM
    via detect_system(); if that fails for any reason, the safe
    default is 4. This is what the orchestrator, scheduler, MCP tools
    and CLI all call, so omitting max_concurrency anywhere means
    "let this machine's specs decide"."""
    if max_concurrency is None:
        try:
            return int(detect_system()["recommended_tabs"])
        except Exception:
            return 4
    try:
        n = int(max_concurrency)
    except (TypeError, ValueError):
        return 4
    return max(1, min(MAX_TABS, n))


def detect_system(_cpu_count: Callable[[], Optional[int]] = os.cpu_count,
                  _ram_bytes: Callable[[], Optional[int]] = _total_ram_bytes,
                  _disk_usage: Callable[[Any], Any] = shutil.disk_usage,
                  _which: Callable[[str], Optional[str]] = shutil.which,
                  disk_path: Any = None) -> Dict[str, Any]:
    """Report this machine: CPU, RAM, disk, and the execution pieces
    detect_environment() already reports, plus the recommended tabs.

    The _cpu_count / _ram_bytes / _disk_usage / _which callables are
    injectable so tests can fake any machine without touching hardware.
    """
    try:
        cpu = _cpu_count()
    except Exception:
        cpu = None
    try:
        ram_bytes = _ram_bytes()
    except Exception:
        ram_bytes = None
    path = Path(disk_path) if disk_path is not None else Path.cwd()
    try:
        usage = _disk_usage(path)
        free_disk_gb = usage.free / GB
        total_disk_gb = usage.total / GB
    except Exception:
        free_disk_gb = None
        total_disk_gb = None

    ram_gb = (ram_bytes / GB) if ram_bytes is not None else None
    tabs, reasons = recommend_tabs(cpu, ram_gb, free_disk_gb)
    return {
        "cpu_count": cpu,
        "total_ram_gb": round(ram_gb, 1) if ram_gb is not None else None,
        "free_disk_gb": round(free_disk_gb, 1) if free_disk_gb is not None else None,
        "total_disk_gb": round(total_disk_gb, 1) if total_disk_gb is not None else None,
        "disk_path": str(path),
        "wsl": _which("wsl.exe") is not None,
        "gpp": _which("g++"),
        "bash": _which("bash"),
        "powershell": _which("powershell"),
        "recommended_tabs": tabs,
        "reasons": reasons,
    }


def format_report(info: Dict[str, Any]) -> str:
    """One human-readable report for the terminal."""
    def _show(value: Any, unit: str = "") -> str:
        return f"{value}{unit}" if value is not None else "unknown"

    lines = [
        "System check - this machine:",
        f"  CPU cores: {_show(info.get('cpu_count'))}",
        f"  Total RAM: {_show(info.get('total_ram_gb'), ' GB')}",
        f"  Free disk: {_show(info.get('free_disk_gb'), ' GB')} of "
        f"{_show(info.get('total_disk_gb'), ' GB')} at {info.get('disk_path')}",
        f"  WSL: {info.get('wsl')}, g++: {info.get('gpp') or 'not found'}, "
        f"bash: {info.get('bash') or 'not found'}, "
        f"PowerShell: {info.get('powershell') or 'not found'}",
        "",
        f"Recommended tabs: {info['recommended_tabs']} (max_concurrency={info['recommended_tabs']})",
    ]
    for reason in info.get("reasons", []):
        lines.append(f"  - {reason}")
    lines.append("This is a starting point to test live, not a guarantee - "
                 "watch peak_tabs and Coursera errors on the first run.")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="quiz_pilot.system_check",
        description="Report this machine's CPU, RAM and disk and recommend "
                    "a safe parallel-tab count (never above 8).")
    parser.add_argument("--json", action="store_true",
                        help="print the full result as JSON instead of text")
    parser.add_argument("--path", default=None,
                        help="directory whose disk is checked (default: current directory)")
    args = parser.parse_args(argv)
    info = detect_system(disk_path=args.path)
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        print(format_report(info))
    return 0


if __name__ == "__main__":
    sys.exit(main())
