"""
JARVIS Task — Browser Automation
──────────────────────────────────
Handles: open URLs, search Google / YouTube, get weather,
         navigate to websites
"""

from __future__ import annotations

import logging
import re
import webbrowser
from urllib.parse import quote_plus

log = logging.getLogger(__name__)

# ── Default search engine base URLs ──────────────────────────────────────────
_SEARCH_ENGINES = {
    "google": "https://www.google.com/search?q=",
    "youtube": "https://www.youtube.com/results?search_query=",
    "bing": "https://www.bing.com/search?q=",
    "duckduckgo": "https://duckduckgo.com/?q=",
}

_WEATHER_URL = "https://wttr.in/{city}?format=3"

# Named shortcuts
_SITE_SHORTCUTS: dict[str, str] = {
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "reddit": "https://www.reddit.com",
    "twitter": "https://www.twitter.com",
    "x": "https://www.x.com",
    "linkedin": "https://www.linkedin.com",
    "netflix": "https://www.netflix.com",
    "amazon": "https://www.amazon.com",
    "chatgpt": "https://chat.openai.com",
    "stackoverflow": "https://stackoverflow.com",
}


# ────────────────────────────────────────────────────────────────────────────

def handle(command: str) -> str:
    """
    Route a browser-related command.

    Args:
        command: Raw transcript text.

    Returns:
        Human-readable result string.
    """
    cmd = command.lower()

    # Weather query
    if re.search(r"\bweather\b", cmd):
        return _get_weather(command)

    # YouTube search
    m_yt = re.search(r"\bsearch\s+youtube(?:\s+for)?\s+(.+)", cmd)
    if m_yt:
        return _search("youtube", m_yt.group(1).strip())

    # Generic search
    m_gs = re.search(r"\bsearch(?:\s+(?:google|the\s+web|for))?\s+(.+)", cmd)
    if m_gs:
        query = m_gs.group(1).strip()
        engine = "youtube" if "youtube" in cmd else "google"
        return _search(engine, query)

    # Open a specific URL or named site
    if re.search(r"\bopen\b|\bgo\s+to\b|\bnavigate\b|\bbrowse\b", cmd):
        return _open_site(command)

    return "I didn't understand which website action you wanted."


# ── Sub-handlers ─────────────────────────────────────────────────────────────

def _search(engine: str, query: str) -> str:
    """
    Open a web search in the default browser.

    Args:
        engine: One of the keys in _SEARCH_ENGINES.
        query: Search query string.

    Returns:
        Confirmation message.
    """
    base_url = _SEARCH_ENGINES.get(engine, _SEARCH_ENGINES["google"])
    url = base_url + quote_plus(query)
    log.info("Opening %s search: %s", engine, url)
    webbrowser.open(url)
    return f"Searching {engine.capitalize()} for '{query}'."


def _get_weather(command: str) -> str:
    """
    Open a weather page for a city extracted from the command.
    Falls back to a general weather search.

    Args:
        command: Full command text (used to extract city name).

    Returns:
        Confirmation message.
    """
    # Extract city name: "weather in London" / "weather for Paris"
    m = re.search(r"\bweather\s+(?:in|for|at)\s+([a-zA-Z\s]+)", command, re.IGNORECASE)
    if m:
        city = m.group(1).strip().replace(" ", "+")
        url = f"https://wttr.in/{city}"
    else:
        url = "https://wttr.in/"
    webbrowser.open(url)
    return "Opening weather page."


def _open_site(command: str) -> str:
    """
    Open a URL or a named site shortcut.

    Args:
        command: Full command text.

    Returns:
        Confirmation message.
    """
    cmd_lower = command.lower()

    # Check named shortcuts
    for name, url in _SITE_SHORTCUTS.items():
        if name in cmd_lower:
            webbrowser.open(url)
            log.info("Opening site: %s", url)
            return f"Opening {name.capitalize()}."

    # Extract a bare URL (http / https / www)
    url_match = re.search(
        r"(https?://[^\s]+|www\.[^\s]+\.[a-z]{2,})",
        command,
        re.IGNORECASE,
    )
    if url_match:
        url = url_match.group(1)
        if not url.startswith("http"):
            url = "https://" + url
        webbrowser.open(url)
        return f"Opening '{url}'."

    # Last attempt: open with a Google search
    # strip command words and treat the rest as a query
    stripped = re.sub(
        r"\b(open|go\s+to|navigate\s+to|browse\s+to|launch|start)\b",
        "",
        cmd_lower,
        flags=re.IGNORECASE,
    ).strip()
    if stripped:
        url = _SEARCH_ENGINES["google"] + quote_plus(stripped)
        webbrowser.open(url)
        return f"Searching for '{stripped}'."

    return "Please specify a URL or website name to open."
