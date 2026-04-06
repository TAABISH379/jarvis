"""
JARVIS Memory — Conversation History & User Preferences Store
──────────────────────────────────────────────────────────────
• Stores all command/response pairs with timestamps (JSON Lines format)
• Maintains user preference key-value store (JSON file)
• Provides query helpers for recent history
• Thread-safe writes via a re-entrant lock
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


class Memory:
    """
    Persistent, thread-safe conversation memory and user-preference store.

    Files:
        <data_dir>/history.jsonl  — append-only interaction log
        <data_dir>/prefs.json     — user preference key-value store
    """

    def __init__(self, config: dict) -> None:
        """
        Args:
            config: Full config.yaml dict.  Uses config["memory"]["data_dir"]
                    (default: "data").
        """
        data_dir = Path(
            config.get("memory", {}).get("data_dir", "data")
        )
        data_dir.mkdir(parents=True, exist_ok=True)

        self._history_file = data_dir / "history.jsonl"
        self._prefs_file = data_dir / "prefs.json"
        self._lock = threading.RLock()

        # In-memory cache of recent interactions (capped list)
        self._recent: list[dict] = []
        self._max_recent: int = config.get("memory", {}).get("max_recent", 200)

        # Load preferences into memory
        self._prefs: dict[str, Any] = self._load_prefs()

        # Load last N lines of history into _recent cache
        self._bootstrap_recent()

        log.info(
            "Memory initialised (history=%s, prefs=%s)",
            self._history_file,
            self._prefs_file,
        )

    # ── Interaction logging ───────────────────────────────────────────────────

    def add_interaction(self, command: str, response: str) -> None:
        """
        Append a command/response pair to the history log.
        Thread-safe.

        Args:
            command: The user's spoken/typed command.
            response: JARVIS's response text.
        """
        record = {
            "ts": datetime.utcnow().isoformat() + "Z",
            "command": command,
            "response": response,
        }
        with self._lock:
            # Append to JSONL file
            try:
                with self._history_file.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(record) + "\n")
            except OSError as exc:
                log.error("Failed to write history: %s", exc)

            # Update in-memory cache
            self._recent.append(record)
            if len(self._recent) > self._max_recent:
                self._recent.pop(0)

    def get_recent(self, n: int = 20) -> list[dict]:
        """
        Return the last *n* interactions.

        Args:
            n: Number of recent records to return.

        Returns:
            List of dicts with keys "ts", "command", "response".
        """
        with self._lock:
            return list(self._recent[-n:])

    def search_history(self, keyword: str) -> list[dict]:
        """
        Simple substring search across all history records.

        Args:
            keyword: Search term (case-insensitive).

        Returns:
            Matching records.
        """
        kw = keyword.lower()
        with self._lock:
            return [
                r for r in self._recent
                if kw in r.get("command", "").lower()
                or kw in r.get("response", "").lower()
            ]

    # ── Preferences ───────────────────────────────────────────────────────────

    def get_pref(self, key: str, default: Any = None) -> Any:
        """
        Retrieve a user preference value.

        Args:
            key: Preference key.
            default: Value to return if key not found.

        Returns:
            Stored value or *default*.
        """
        with self._lock:
            return self._prefs.get(key, default)

    def set_pref(self, key: str, value: Any) -> None:
        """
        Persist a user preference.

        Args:
            key: Preference key.
            value: Serialisable value.
        """
        with self._lock:
            self._prefs[key] = value
            self._save_prefs()

    # ── Flush / cleanup ───────────────────────────────────────────────────────

    def flush(self) -> None:
        """
        Save all in-memory state to disk.  Call on application shutdown.
        """
        with self._lock:
            self._save_prefs()
        log.info("Memory flushed to disk")

    # ── Private helpers ───────────────────────────────────────────────────────

    def _load_prefs(self) -> dict[str, Any]:
        """
        Load preferences from the JSON file.

        Returns:
            Parsed preferences dict (empty dict if file missing or corrupt).
        """
        if not self._prefs_file.exists():
            return {}
        try:
            with self._prefs_file.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (json.JSONDecodeError, OSError) as exc:
            log.error("Could not load prefs: %s", exc)
            return {}

    def _save_prefs(self) -> None:
        """Write preferences to disk.  Must be called within self._lock."""
        try:
            with self._prefs_file.open("w", encoding="utf-8") as fh:
                json.dump(self._prefs, fh, indent=2)
        except OSError as exc:
            log.error("Could not save prefs: %s", exc)

    def _bootstrap_recent(self) -> None:
        """
        Populate the in-memory _recent cache from the last N lines of
        the history file.
        """
        if not self._history_file.exists():
            return
        try:
            with self._history_file.open("r", encoding="utf-8") as fh:
                lines = fh.readlines()
            tail = lines[-self._max_recent:]
            for line in tail:
                line = line.strip()
                if line:
                    try:
                        self._recent.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
            log.debug("Bootstrapped %d recent interactions from disk", len(self._recent))
        except OSError as exc:
            log.error("Could not read history file: %s", exc)
