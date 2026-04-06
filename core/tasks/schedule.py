"""
JARVIS Task — Reminders, Timers & Alarms
──────────────────────────────────────────
Handles: set reminder in N minutes/hours, countdown timers,
         repeating alarms.  All timers run in daemon threads.
TTS alerts are delivered via a callback passed in at module import.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from datetime import datetime, timedelta
from typing import Callable

log = logging.getLogger(__name__)

# Module-level speak callback — injected by brain / gui after import.
# Signature: speak_fn(text: str) -> None
_speak_fn: Callable[[str], None] | None = None

# Registry of active timers so we can report them
_active_timers: dict[str, threading.Timer] = {}
_timer_lock = threading.Lock()


def set_speak_callback(fn: Callable[[str], None]) -> None:
    """
    Wire up the TTS speak function.  Called from main.py / JarvisApp.

    Args:
        fn: Function that accepts a text string and speaks it aloud.
    """
    global _speak_fn
    _speak_fn = fn
    log.debug("Schedule module: speak callback registered")


# ────────────────────────────────────────────────────────────────────────────

def handle(command: str) -> str:
    """
    Route a scheduling command.

    Args:
        command: Raw transcript text.

    Returns:
        Confirmation string including scheduled time.
    """
    cmd = command.lower()

    if re.search(r"\b(reminder|remind\b)", cmd):
        return _set_reminder(command)
    if re.search(r"\b(timer|countdown)\b", cmd):
        return _set_timer(command)
    if re.search(r"\balarm\b", cmd):
        return _set_alarm(command)

    return "Please say 'set a reminder in 10 minutes' or 'set a timer for 5 minutes'."


# ── Sub-handlers ─────────────────────────────────────────────────────────────

def _set_reminder(command: str) -> str:
    """
    Set a one-shot reminder with an optional message.
    Parses: "set a reminder in 10 minutes to <message>"

    Args:
        command: Full command text.

    Returns:
        Confirmation with exact fire time.
    """
    seconds, message = _parse_duration_and_message(command)
    if seconds <= 0:
        return "Please specify a duration, e.g. 'set reminder in 10 minutes'."

    msg = message if message else "Time for your reminder!"
    fire_at = datetime.now() + timedelta(seconds=seconds)
    label = f"reminder_{int(time.time())}"

    def _fire() -> None:
        log.info("Reminder firing: %s", msg)
        _alert(f"Reminder: {msg}")
        with _timer_lock:
            _active_timers.pop(label, None)

    t = threading.Timer(seconds, _fire)
    t.daemon = True
    t.start()

    with _timer_lock:
        _active_timers[label] = t

    return (
        f"Reminder set for {fire_at.strftime('%H:%M:%S')}: '{msg}'."
    )


def _set_timer(command: str) -> str:
    """
    Set a countdown timer that alerts when it expires.
    Parses: "set a timer for 5 minutes"

    Args:
        command: Full command text.

    Returns:
        Confirmation with duration.
    """
    seconds, _ = _parse_duration_and_message(command)
    if seconds <= 0:
        return "Please specify a timer duration, e.g. 'set timer for 5 minutes'."

    label = f"timer_{int(time.time())}"
    human = _seconds_to_human(seconds)

    def _fire() -> None:
        log.info("Timer expired: %s", human)
        _alert(f"Your {human} timer is up!")
        with _timer_lock:
            _active_timers.pop(label, None)

    t = threading.Timer(seconds, _fire)
    t.daemon = True
    t.start()

    with _timer_lock:
        _active_timers[label] = t

    return f"Timer set for {human}."


def _set_alarm(command: str) -> str:
    """
    Set an alarm at a specific clock time (HH:MM).
    Parses: "set alarm for 7:30 AM / 07:30"

    Args:
        command: Full command text.

    Returns:
        Confirmation or error.
    """
    m = re.search(
        r"(\d{1,2}):(\d{2})\s*(am|pm)?",
        command,
        re.IGNORECASE,
    )
    if not m:
        return "Please specify a time for the alarm, e.g. 'set alarm for 7:30 AM'."

    hour = int(m.group(1))
    minute = int(m.group(2))
    meridiem = (m.group(3) or "").lower()
    if meridiem == "pm" and hour < 12:
        hour += 12
    if meridiem == "am" and hour == 12:
        hour = 0

    now = datetime.now()
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)  # Schedule for next day

    seconds_until = (target - now).total_seconds()
    label = f"alarm_{int(time.time())}"

    def _fire() -> None:
        log.info("Alarm firing for %s", target.strftime("%H:%M"))
        _alert(f"Alarm! It's {target.strftime('%I:%M %p')}!")
        with _timer_lock:
            _active_timers.pop(label, None)

    t = threading.Timer(seconds_until, _fire)
    t.daemon = True
    t.start()

    with _timer_lock:
        _active_timers[label] = t

    return f"Alarm set for {target.strftime('%I:%M %p')}."


def list_active() -> str:
    """
    Return a summary of all active timers/reminders.

    Returns:
        Formatted string listing active timers.
    """
    with _timer_lock:
        if not _active_timers:
            return "No active timers or reminders."
        return "Active: " + ", ".join(_active_timers.keys())


def cancel_all() -> str:
    """
    Cancel all pending timers.

    Returns:
        Confirmation message.
    """
    with _timer_lock:
        count = len(_active_timers)
        for t in _active_timers.values():
            t.cancel()
        _active_timers.clear()
    return f"Cancelled {count} timer(s)."


# ── Helpers ───────────────────────────────────────────────────────────────────

def _alert(message: str) -> None:
    """
    Deliver a TTS + print alert.

    Args:
        message: Alert message text.
    """
    print(f"\n🔔 JARVIS alert: {message}\n")
    if _speak_fn:
        _speak_fn(message)
    else:
        log.warning("No speak callback — alert not spoken: %s", message)


def _parse_duration_and_message(command: str) -> tuple[int, str]:
    """
    Extract a duration in seconds and an optional message from a command string.

    Supports patterns like:
        "in 5 minutes to drink water"
        "for 2 hours"
        "in 30 seconds"

    Args:
        command: Full command text.

    Returns:
        (seconds, message) tuple.  seconds=0 if not found.
    """
    m = re.search(
        r"\b(?:in|for)\s+(\d+)\s*(second|sec|minute|min|hour|hr)s?"
        r"(?:\s+(?:to|and)\s+(.+))?",
        command,
        re.IGNORECASE,
    )
    if not m:
        return 0, ""

    value = int(m.group(1))
    unit = m.group(2).lower()
    message = (m.group(3) or "").strip()

    if unit.startswith("h"):
        seconds = value * 3600
    elif unit.startswith("m"):
        seconds = value * 60
    else:
        seconds = value

    return seconds, message


def _seconds_to_human(seconds: int) -> str:
    """
    Convert a seconds count to a human-readable string.

    Args:
        seconds: Duration in seconds.

    Returns:
        E.g. "2 hours 30 minutes", "45 seconds".
    """
    parts = []
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h:
        parts.append(f"{h} hour{'s' if h > 1 else ''}")
    if m:
        parts.append(f"{m} minute{'s' if m > 1 else ''}")
    if s and not h:
        parts.append(f"{s} second{'s' if s > 1 else ''}")
    return " ".join(parts) if parts else f"{seconds} seconds"
