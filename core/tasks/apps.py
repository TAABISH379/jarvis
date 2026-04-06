"""
JARVIS Task — Application Launcher / Closer
────────────────────────────────────────────
Handles: open / launch / close / quit named applications.
App paths are discovered dynamically on Windows and can be
extended via config.yaml [apps] section.
"""

from __future__ import annotations

import logging
import re
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)

# ── Well-known app resolution map (Windows-centric, with cross-platform guards)
# Values can be:
#   str  → command / executable name (found on PATH or as absolute path)
#   list → full command list passed to subprocess.Popen
_APP_MAP: dict[str, str | list[str]] = {
    # Browsers
    "chrome": "chrome",
    "google chrome": "chrome",
    "firefox": "firefox",
    "edge": "msedge",
    "microsoft edge": "msedge",

    # Editors / IDEs
    "notepad": "notepad",
    "notepad++": "notepad++",
    "vscode": "code",
    "vs code": "code",
    "visual studio code": "code",
    "visual studio": "devenv",
    "sublime": "subl",
    "sublime text": "subl",

    # Office
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "outlook": "outlook",
    "onenote": "onenote",

    # Media
    "spotify": "spotify",
    "vlc": "vlc",
    "windows media player": "wmplayer",

    # Communication
    "discord": "discord",
    "slack": "slack",
    "teams": "teams",
    "microsoft teams": "teams",
    "zoom": "zoom",
    "whatsapp": "whatsapp",
    "telegram": "telegram",
    "skype": "skype",

    # Utilities
    "calculator": "calc",
    "paint": "mspaint",
    "snipping tool": "snippingtool",
    "task manager": "taskmgr",
    "explorer": "explorer",
    "file explorer": "explorer",
    "registry editor": "regedit",
    "device manager": ["mmc", "devmgmt.msc"],
    "control panel": "control",

    # Terminals
    "terminal": "wt",
    "windows terminal": "wt",
    "cmd": "cmd",
    "command prompt": "cmd",
    "powershell": "powershell",

    # Misc
    "steam": "steam",
    "obs": "obs64",
    "obs studio": "obs64",
}

# Patterns for the process to kill when closing apps
_CLOSE_PROCESS_MAP: dict[str, str] = {
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "firefox": "firefox.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "notepad": "notepad.exe",
    "vscode": "code.exe",
    "vs code": "code.exe",
    "visual studio code": "code.exe",
    "word": "winword.exe",
    "excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
    "spotify": "spotify.exe",
    "vlc": "vlc.exe",
    "discord": "discord.exe",
    "slack": "slack.exe",
    "teams": "teams.exe",
    "zoom": "zoom.exe",
    "calculator": "calculator.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
    "powershell": "powershell.exe",
    "cmd": "cmd.exe",
}


# ────────────────────────────────────────────────────────────────────────────

def handle(command: str, extra_apps: dict | None = None) -> str:
    """
    Route an app open/close command.

    Args:
        command: Raw transcript text.
        extra_apps: Optional additional app-name → executable mapping
                    (merged from config.yaml at runtime).

    Returns:
        Human-readable result string.
    """
    cmd = command.lower()

    # Determine action
    is_close = bool(re.search(r"\b(close|quit|exit|kill|stop)\b", cmd))
    is_open = bool(re.search(r"\b(open|launch|start|run)\b", cmd))

    app_name = _extract_app_name(cmd)

    if not app_name:
        return "Please specify the application name."

    # Merge runtime extras from config
    app_lookup = dict(_APP_MAP)
    if extra_apps:
        app_lookup.update({k.lower(): v for k, v in extra_apps.items()})

    if is_close:
        return _close_app(app_name, app_lookup)
    if is_open:
        return _open_app(app_name, app_lookup)

    # Ambiguous — try open
    return _open_app(app_name, app_lookup)


# ── Sub-handlers ─────────────────────────────────────────────────────────────

def _open_app(app_name: str, app_lookup: dict) -> str:
    """
    Launch an application by name.

    Args:
        app_name: Normalised app name string.
        app_lookup: Full app name → executable mapping.

    Returns:
        Confirmation or error message.
    """
    # 1. Check lookup table
    cmd_val = app_lookup.get(app_name)
    if cmd_val:
        return _launch(app_name, cmd_val)

    # 2. Fuzzy match: find any key that starts with the given name
    for key, val in app_lookup.items():
        if app_name in key or key in app_name:
            return _launch(key, val)

    # 3. On Windows, attempt direct Popen with the name as-is
    if sys.platform == "win32":
        return _launch(app_name, app_name)

    return f"I don't know how to open '{app_name}'."


def _launch(app_name: str, cmd_val: str | list[str]) -> str:
    """
    Execute a launch command.

    Args:
        app_name: Display name for logging.
        cmd_val:  Executable string or token list.

    Returns:
        Confirmation or error message.
    """
    try:
        if isinstance(cmd_val, list):
            subprocess.Popen(cmd_val, shell=False)
        else:
            subprocess.Popen([cmd_val], shell=False)
        log.info("Launched '%s' (%s)", app_name, cmd_val)
        return f"Opening {app_name.title()}."
    except FileNotFoundError:
        log.warning("Executable not found for '%s': %s", app_name, cmd_val)
        # Windows fallback: use 'start' command via explorer
        if sys.platform == "win32":
            try:
                subprocess.Popen(
                    ["cmd", "/c", "start", "", str(cmd_val)],
                    shell=False,
                )
                return f"Opening {app_name.title()}."
            except Exception as exc2:
                log.error("Fallback launch failed: %s", exc2)
        return f"Could not find '{app_name}'. Is it installed and on your PATH?"
    except Exception as exc:
        log.error("Launch error for '%s': %s", app_name, exc)
        return f"Failed to open '{app_name}': {exc}"


def _close_app(app_name: str, app_lookup: dict) -> str:
    """
    Terminate a running application by process name.

    Args:
        app_name: Normalised app name.
        app_lookup: App-name → executable mapping (not used for close; kept for symmetry).

    Returns:
        Confirmation or error message.
    """
    # Look up process name from close map
    proc_name = _CLOSE_PROCESS_MAP.get(app_name)

    # Fuzzy fallback
    if not proc_name:
        for key, val in _CLOSE_PROCESS_MAP.items():
            if app_name in key or key in app_name:
                proc_name = val
                break

    if not proc_name:
        # Assume <app_name>.exe on Windows
        proc_name = f"{app_name.replace(' ', '')}.exe"

    try:
        if sys.platform == "win32":
            result = subprocess.run(
                ["taskkill", "/IM", proc_name, "/F"],
                capture_output=True,
                text=True,
                shell=False,
            )
            if result.returncode == 0:
                return f"Closed '{app_name}'."
            else:
                return f"'{app_name}' is not running."
        else:
            subprocess.run(["pkill", "-f", app_name], shell=False, check=False)
            return f"Sent close signal to '{app_name}'."
    except Exception as exc:
        log.error("Close app error: %s", exc)
        return f"Could not close '{app_name}': {exc}"


# ── Extraction helper ─────────────────────────────────────────────────────────

def _extract_app_name(cmd: str) -> str:
    """
    Pull the application name from the command text by stripping
    common action verbs and prepositions.

    Args:
        cmd: Lower-cased command text.

    Returns:
        Extracted app name, or empty string.
    """
    # Remove leading action words
    cleaned = re.sub(
        r"^\s*(?:hey\s+jarvis[,\s]*)?(?:please\s+)?(?:open|launch|start|run|"
        r"close|quit|exit|kill|stop)\s+",
        "",
        cmd,
    ).strip()
    # Strip trailing filler
    cleaned = re.sub(r"\s+(for\s+me|now|please)$", "", cleaned).strip()
    return cleaned
