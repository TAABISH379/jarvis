"""
JARVIS Task — System Automation
─────────────────────────────────
Handles: shutdown, restart, sleep, kill process,
         CPU / RAM / disk stats, process listing
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
from typing import Optional

log = logging.getLogger(__name__)

# psutil is optional — graceful degradation
try:
    import psutil  # type: ignore
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False
    log.warning("psutil not installed — system stats will be limited")


# ────────────────────────────────────────────────────────────────────────────

def handle(command: str) -> str:
    """
    Route a system-related command to the appropriate sub-handler.

    Args:
        command: Raw transcript text from the voice engine.

    Returns:
        Human-readable result / status string.
    """
    cmd = command.lower()

    if _match(cmd, r"\bshutdown\b"):
        return _shutdown(cmd)
    if _match(cmd, r"\b(restart|reboot)\b"):
        return _restart(cmd)
    if _match(cmd, r"\b(sleep|hibernate)\b"):
        return _sleep(cmd)
    if _match(cmd, r"\b(log\s*off|sign\s*out)\b"):
        return _logoff()
    if _match(cmd, r"\b(kill|end)\b.*(process|task)\b"):
        return _kill_process(cmd)
    if _match(cmd, r"\b(cpu|processor)\b"):
        return _cpu_stats()
    if _match(cmd, r"\b(ram|memory)\b"):
        return _ram_stats()
    if _match(cmd, r"\bdisk\b"):
        return _disk_stats()
    if _match(cmd, r"\bprocess(es)?\b|\brunning\s+apps?\b"):
        return _list_processes()

    return "I couldn't determine which system action you wanted."


# ── Sub-handlers ─────────────────────────────────────────────────────────────

def _shutdown(cmd: str) -> str:
    """
    Schedule or execute system shutdown.
    Looks for time qualifiers like "in 5 minutes".

    Args:
        cmd: Lower-cased command.

    Returns:
        Confirmation string.
    """
    minutes = _extract_minutes(cmd)
    if sys.platform == "win32":
        seconds = minutes * 60 if minutes else 0
        _run(["shutdown", "/s", "/t", str(seconds)])
        return (
            f"Shutting down in {minutes} minute(s)."
            if minutes
            else "Shutting down now."
        )
    else:
        _run(["sudo", "shutdown", "-h", f"+{minutes}" if minutes else "now"])
        return f"Shutdown scheduled in {minutes} minute(s)." if minutes else "Shutting down."


def _restart(cmd: str) -> str:
    """Restart the computer, optionally after a delay."""
    minutes = _extract_minutes(cmd)
    if sys.platform == "win32":
        seconds = minutes * 60 if minutes else 0
        _run(["shutdown", "/r", "/t", str(seconds)])
    else:
        _run(["sudo", "shutdown", "-r", f"+{minutes}" if minutes else "now"])
    return f"Restarting in {minutes} minute(s)." if minutes else "Restarting now."


def _sleep(cmd: str) -> str:
    """Put the computer to sleep / hibernate."""
    if sys.platform == "win32":
        _run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0", "1", "0"])
        return "Going to sleep."
    elif sys.platform == "darwin":
        _run(["pmset", "sleepnow"])
        return "Going to sleep."
    else:
        _run(["systemctl", "suspend"])
        return "Going to sleep."


def _logoff() -> str:
    """Sign out the current user."""
    if sys.platform == "win32":
        _run(["shutdown", "/l"])
        return "Logging off."
    else:
        _run(["pkill", "-KILL", "-u", os.getenv("USER", ""), ])
        return "Logging off."


def _kill_process(cmd: str) -> str:
    """
    Kill a named process.
    Extracts the process name after "kill" or "end".

    Args:
        cmd: Lower-cased command.

    Returns:
        Result string.
    """
    match = re.search(
        r"\b(?:kill|end)\s+(?:process\s+|task\s+)?([a-z0-9_\-\.]+)", cmd
    )
    if not match:
        return "Please specify the process name to kill (e.g., 'kill process notepad')."

    proc_name: str = match.group(1).strip()

    if not PSUTIL_AVAILABLE:
        if sys.platform == "win32":
            _run(["taskkill", "/IM", f"{proc_name}.exe", "/F"])
        else:
            _run(["pkill", "-f", proc_name])
        return f"Attempted to kill '{proc_name}'."

    killed = 0
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if proc_name.lower() in (proc.info["name"] or "").lower():
                proc.kill()
                killed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    if killed:
        return f"Killed {killed} instance(s) of '{proc_name}'."
    return f"No running process named '{proc_name}' found."


def _cpu_stats() -> str:
    """Return current CPU usage percentage."""
    if not PSUTIL_AVAILABLE:
        return "psutil not available — cannot read CPU stats."
    percent = psutil.cpu_percent(interval=1)
    cores = psutil.cpu_count(logical=True)
    freq = psutil.cpu_freq()
    freq_str = f" @ {freq.current:.0f} MHz" if freq else ""
    return f"CPU usage is {percent}% ({cores} logical cores{freq_str})."


def _ram_stats() -> str:
    """Return current RAM usage."""
    if not PSUTIL_AVAILABLE:
        return "psutil not available — cannot read RAM stats."
    vm = psutil.virtual_memory()
    used_gb = vm.used / 1024 ** 3
    total_gb = vm.total / 1024 ** 3
    return (
        f"RAM usage is {vm.percent}%  "
        f"({used_gb:.1f} GB used of {total_gb:.1f} GB)."
    )


def _disk_stats() -> str:
    """Return disk usage for the primary drive."""
    if not PSUTIL_AVAILABLE:
        return "psutil not available — cannot read disk stats."
    if sys.platform == "win32":
        partition = "C:\\"
    else:
        partition = "/"
    try:
        usage = psutil.disk_usage(partition)
        used_gb = usage.used / 1024 ** 3
        total_gb = usage.total / 1024 ** 3
        return (
            f"Disk ({partition}): {usage.percent}% used  "
            f"({used_gb:.1f} GB of {total_gb:.1f} GB)."
        )
    except PermissionError as exc:
        return f"Could not read disk stats: {exc}"


def _list_processes() -> str:
    """List the top 10 CPU-consuming processes."""
    if not PSUTIL_AVAILABLE:
        return "psutil not available — cannot list processes."
    procs = []
    for proc in psutil.process_iter(["pid", "name", "cpu_percent"]):
        try:
            procs.append((proc.info["cpu_percent"] or 0, proc.info["name"]))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    # Sort descending by CPU usage and take top 10
    top = sorted(procs, key=lambda x: x[0], reverse=True)[:10]
    if not top:
        return "No running processes found."
    lines = ["Top running processes:"]
    for cpu, name in top:
        lines.append(f"  {name} — {cpu:.1f}% CPU")
    return "\n".join(lines)


# ── Utility helpers ───────────────────────────────────────────────────────────

def _match(text: str, pattern: str) -> Optional[re.Match]:
    """Convenience wrapper around re.search."""
    return re.search(pattern, text, re.IGNORECASE)


def _extract_minutes(text: str) -> int:
    """
    Extract a numeric time offset from a command string.
    Supports patterns like "in 5 minutes", "in 2 hours".

    Args:
        text: Lower-cased command string.

    Returns:
        Number of minutes (0 if not found).
    """
    m = re.search(r"in\s+(\d+)\s*(minute|min|hour|hr|second|sec)", text)
    if not m:
        return 0
    value = int(m.group(1))
    unit = m.group(2)
    if "hour" in unit or "hr" in unit:
        return value * 60
    if "second" in unit or "sec" in unit:
        return max(1, value // 60)
    return value


def _run(cmd_list: list[str]) -> None:
    """
    Execute a system command safely (no shell=True).

    Args:
        cmd_list: List of command tokens.
    """
    try:
        log.info("Executing system command: %s", " ".join(cmd_list))
        subprocess.Popen(cmd_list, shell=False)
    except FileNotFoundError as exc:
        log.error("Command not found: %s — %s", cmd_list[0], exc)
    except Exception as exc:
        log.error("Failed to run %s: %s", cmd_list, exc)
