"""
JARVIS Task — Media & Screen Control
─────────────────────────────────────
Handles: volume (set/mute/unmute/up/down), screenshots,
         play/pause media, brightness (where supported)
"""

from __future__ import annotations

import logging
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

# ── Optional imports ──────────────────────────────────────────────────────────
try:
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume  # type: ignore
    from ctypes import cast, POINTER
    from comtypes import CLSCTX_ALL  # type: ignore
    PYCAW_AVAILABLE = True
except ImportError:
    PYCAW_AVAILABLE = False
    log.warning("pycaw not installed — volume control will use nircmd fallback")

try:
    import pyautogui  # type: ignore
    PYAUTOGUI_AVAILABLE = True
except ImportError:
    PYAUTOGUI_AVAILABLE = False
    log.warning("pyautogui not installed — screenshot / media key control unavailable")

try:
    import keyboard  # type: ignore
    KEYBOARD_AVAILABLE = True
except ImportError:
    KEYBOARD_AVAILABLE = False
    log.warning("keyboard not installed — media key shortcuts unavailable")

# Screenshot save directory
_SCREENSHOT_DIR = Path.home() / "Pictures" / "JARVIS Screenshots"


# ────────────────────────────────────────────────────────────────────────────

def handle(command: str) -> str:
    """
    Route a media/screen command to the appropriate sub-handler.

    Args:
        command: Raw transcript text.

    Returns:
        Human-readable result string.
    """
    cmd = command.lower()

    if re.search(r"\b(screenshot|screen\s*shot|capture\s+screen)\b", cmd):
        return _take_screenshot()
    if re.search(r"\bmute\b", cmd) and "unmute" not in cmd:
        return _mute_volume()
    if re.search(r"\bunmute\b", cmd):
        return _unmute_volume()
    if re.search(r"\bset\s+volume\b|\bvolume\s+to\b", cmd):
        return _set_volume(cmd)
    if re.search(r"\b(louder|volume\s+up|increase\s+volume|turn\s+up)\b", cmd):
        return _volume_step(+10)
    if re.search(r"\b(quieter|volume\s+down|decrease\s+volume|turn\s+down)\b", cmd):
        return _volume_step(-10)
    if re.search(r"\bplay\b", cmd):
        return _media_key("play_pause")
    if re.search(r"\bpause\b", cmd):
        return _media_key("play_pause")
    if re.search(r"\b(next\s+track|skip)\b", cmd):
        return _media_key("next_track")
    if re.search(r"\bprevious\s+track\b", cmd):
        return _media_key("prev_track")
    if re.search(r"\bstop\s+music\b", cmd):
        return _media_key("play_pause")
    if re.search(r"\bbrightness\b", cmd):
        return _set_brightness(cmd)

    return "I didn't recognise which media action you wanted."


# ── Sub-handlers ─────────────────────────────────────────────────────────────

def _take_screenshot() -> str:
    """
    Capture the full screen and save to the JARVIS screenshots directory.

    Returns:
        Path to saved file or error message.
    """
    _SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = _SCREENSHOT_DIR / f"screenshot_{timestamp}.png"

    if PYAUTOGUI_AVAILABLE:
        try:
            screenshot = pyautogui.screenshot()
            screenshot.save(str(filename))
            log.info("Screenshot saved: %s", filename)
            return f"Screenshot saved to '{filename}'."
        except Exception as exc:
            log.error("Screenshot error: %s", exc)
            return f"Screenshot failed: {exc}"

    # Windows fallback: use built-in Snipping Tool / print-screen via PowerShell
    if sys.platform == "win32":
        try:
            script = (
                f"Add-Type -AssemblyName System.Windows.Forms; "
                f"[System.Windows.Forms.Screen]::PrimaryScreen | Out-Null; "
                f"$bitmap = [System.Drawing.Bitmap]::new("
                f"[System.Windows.Forms.Screen]::PrimaryScreen.Bounds.Width,"
                f"[System.Windows.Forms.Screen]::PrimaryScreen.Bounds.Height); "
                f"$graphics = [System.Drawing.Graphics]::FromImage($bitmap); "
                f"$graphics.CopyFromScreen(0,0,0,0,$bitmap.Size); "
                f"$bitmap.Save('{filename}'); "
                f"$graphics.Dispose(); $bitmap.Dispose()"
            )
            subprocess.run(
                ["powershell", "-NonInteractive", "-Command", script],
                check=True,
                shell=False,
            )
            return f"Screenshot saved to '{filename}'."
        except Exception as exc:
            log.error("PowerShell screenshot error: %s", exc)
            return f"Screenshot failed: {exc}"

    return "Screenshot: pyautogui not installed and no fallback available."


def _mute_volume() -> str:
    """Mute system volume."""
    if PYCAW_AVAILABLE and sys.platform == "win32":
        try:
            _get_pycaw_volume().SetMute(1, None)
            return "Volume muted."
        except Exception as exc:
            log.error("Pycaw mute error: %s", exc)
    return _nircmd_volume("mutesysvolume 1") or "Muted volume."


def _unmute_volume() -> str:
    """Unmute system volume."""
    if PYCAW_AVAILABLE and sys.platform == "win32":
        try:
            _get_pycaw_volume().SetMute(0, None)
            return "Volume unmuted."
        except Exception as exc:
            log.error("Pycaw unmute error: %s", exc)
    return _nircmd_volume("mutesysvolume 0") or "Unmuted volume."


def _set_volume(cmd: str) -> str:
    """
    Set volume to a specific % level extracted from the command.

    Args:
        cmd: Lower-cased command.

    Returns:
        Confirmation message.
    """
    m = re.search(r"(\d{1,3})\s*(?:percent|%)?", cmd)
    if not m:
        return "Please specify a volume level (0-100)."
    level = max(0, min(100, int(m.group(1))))

    if PYCAW_AVAILABLE and sys.platform == "win32":
        try:
            vol = _get_pycaw_volume()
            # pycaw scalar: 0.0 – 1.0
            vol.SetMasterVolumeLevelScalar(level / 100.0, None)
            return f"Volume set to {level}%."
        except Exception as exc:
            log.error("Pycaw set-volume error: %s", exc)

    # nircmd fallback (0 – 65535)
    nircmd_val = int(level / 100 * 65535)
    _nircmd_volume(f"setsysvolume {nircmd_val}")
    return f"Volume set to {level}%."


def _volume_step(delta: int) -> str:
    """
    Increase or decrease volume by *delta* percent.

    Args:
        delta: Positive to increase, negative to decrease.

    Returns:
        Confirmation message.
    """
    direction = "up" if delta > 0 else "down"
    if PYCAW_AVAILABLE and sys.platform == "win32":
        try:
            vol = _get_pycaw_volume()
            current = vol.GetMasterVolumeLevelScalar()
            new_level = max(0.0, min(1.0, current + delta / 100.0))
            vol.SetMasterVolumeLevelScalar(new_level, None)
            return f"Volume {direction} to {int(new_level * 100)}%."
        except Exception as exc:
            log.error("Pycaw step-volume error: %s", exc)

    # Keyboard media key fallback
    if KEYBOARD_AVAILABLE:
        key = "volume up" if delta > 0 else "volume down"
        steps = abs(delta) // 5
        for _ in range(max(1, steps)):
            keyboard.press_and_release(key)
        return f"Volume {direction}."

    return f"Cannot adjust volume — pycaw and keyboard library unavailable."


def _media_key(action: str) -> str:
    """
    Send a media key event.

    Args:
        action: One of "play_pause", "next_track", "prev_track".

    Returns:
        Confirmation message.
    """
    key_map = {
        "play_pause": "play/pause media",
        "next_track": "next track",
        "prev_track": "previous track",
    }
    display = key_map.get(action, action)

    if KEYBOARD_AVAILABLE:
        try:
            keyboard.press_and_release(action.replace("_", " "))
            return f"Media: {display}."
        except Exception as exc:
            log.error("Keyboard media key error: %s", exc)

    if PYAUTOGUI_AVAILABLE:
        key_map_pg = {
            "play_pause": "playpause",
            "next_track": "nexttrack",
            "prev_track": "prevtrack",
        }
        try:
            pyautogui.press(key_map_pg.get(action, "playpause"))
            return f"Media: {display}."
        except Exception as exc:
            log.error("PyAutoGUI media key error: %s", exc)

    return f"Could not send media key '{display}' — keyboard/pyautogui unavailable."


def _set_brightness(cmd: str) -> str:
    """
    Adjust screen brightness on Windows via WMI.

    Args:
        cmd: Lower-cased command.

    Returns:
        Confirmation or error message.
    """
    m = re.search(r"(\d{1,3})\s*(?:percent|%)?", cmd)
    if not m:
        return "Please specify a brightness level (0-100)."
    level = max(0, min(100, int(m.group(1))))

    if sys.platform == "win32":
        try:
            script = (
                f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
                f".WmiSetBrightness(1,{level})"
            )
            subprocess.run(
                ["powershell", "-NonInteractive", "-Command", script],
                check=True,
                shell=False,
            )
            return f"Brightness set to {level}%."
        except Exception as exc:
            log.error("Brightness error: %s", exc)
            return f"Could not set brightness: {exc}"

    return "Brightness control is only supported on Windows."


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_pycaw_volume():
    """
    Return the pycaw IAudioEndpointVolume interface.
    Caller must handle exceptions.
    """
    devices = AudioUtilities.GetSpeakers()
    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(interface, POINTER(IAudioEndpointVolume))


def _nircmd_volume(cmd_str: str) -> str:
    """
    Run a nircmd volume command (Windows utility).
    Returns empty string to indicate nircmd not installed if FileNotFoundError.

    Args:
        cmd_str: nircmd argument string.

    Returns:
        Empty string on success/failure (caller provides own message).
    """
    try:
        subprocess.Popen(["nircmd.exe"] + cmd_str.split(), shell=False)
    except FileNotFoundError:
        log.debug("nircmd not found — volume command skipped")
    return ""
