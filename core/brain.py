"""
JARVIS Brain — Intent Parser & Command Router
──────────────────────────────────────────────
• Lightweight first-pass: regex + keyword matching (no network needed)
• Optional LLM fallback: Ollama / llama.cpp for complex commands
• Routes to the correct task module and returns a string response
• Logs every interaction to memory.py
"""

from __future__ import annotations

import logging
import queue
import re
import threading
from datetime import datetime
from typing import Callable

log = logging.getLogger(__name__)

# ── Task module imports ──────────────────────────────────────────────────────
from core.tasks.apps import handle as handle_apps
from core.tasks.browser import handle as handle_browser
from core.tasks.files import handle as handle_files
from core.tasks.media import handle as handle_media
from core.tasks.schedule import handle as handle_schedule
from core.tasks.system import handle as handle_system

# ── Optional LLM (Ollama) ────────────────────────────────────────────────────
try:
    import requests as _requests  # type: ignore
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False


# ────────────────────────────────────────────────────────────────────────────
# Intent definitions — each entry is a (patterns, handler) pair
# ────────────────────────────────────────────────────────────────────────────

#: Compiled regex patterns map — populated by _build_rules() at class init
_RULES: list[tuple[re.Pattern, Callable[[str], str]]] = []


def _build_rules() -> list[tuple[re.Pattern, Callable[[str], str]]]:
    """
    Build the ordered list of (compiled-regex, handler) pairs.
    Patterns are tried in order; first match wins.

    Returns:
        A list of (pattern, handler_callable) tuples.
    """
    raw: list[tuple[str, Callable[[str], str]]] = [
        # ── System tasks ──────────────────────────────────────────────────
        (
            r"\b(shutdown|restart|reboot|sleep|hibernate|log\s*off|"
            r"sign\s*out|kill\s+process|end\s+task|cpu\s*(usage|stats?)?|"
            r"ram\s*(usage|stats?)?|memory\s*usage|disk\s*(usage|space)|"
            r"processes?|running\s+apps?)\b",
            handle_system,
        ),
        # ── File tasks ────────────────────────────────────────────────────
        (
            r"\b(open\s+file|move\s+(file|folder)|copy\s+(file|folder)|"
            r"delete\s+(file|folder)|rename\s+(file|folder)|create\s+folder|"
            r"list\s+(files?|folders?|directory)|files?\s+in\s+downloads?|"
            r"archive|organis[e|z]e\s+files?)\b",
            handle_files,
        ),
        # ── Browser tasks ─────────────────────────────────────────────────
        (
            r"\b(open\s+(chrome|firefox|edge|browser|url|site|website|link)|"
            r"search\s+(google|youtube|youtube\s+for|for|the\s+web)?|"
            r"go\s+to|weather|navigate\s+to|browse\s+to)\b",
            handle_browser,
        ),
        # ── Media tasks ───────────────────────────────────────────────────
        (
            r"\b(volume|mute|unmute|louder|quieter|set\s+volume|"
            r"screenshot|screen\s*shot|capture\s+screen|"
            r"play|pause|stop\s+music|next\s+track|previous\s+track|"
            r"brightness)\b",
            handle_media,
        ),
        # ── App tasks ─────────────────────────────────────────────────────
        (
            r"\b(open|launch|start|close|quit|exit)\s+"
            r"(notepad|chrome|firefox|edge|vs\s*code|visual\s*studio|"
            r"word|excel|powerpoint|spotify|vlc|discord|slack|"
            r"terminal|cmd|powershell|explorer|calculator|paint|"
            r"teams|zoom|whatsapp|telegram|[a-z0-9_\-]+)\b",
            handle_apps,
        ),
        # ── Schedule tasks ────────────────────────────────────────────────
        (
            r"\b(remind(er)?|remind\s+me|timer|alarm|countdown|"
            r"set\s+(a\s+)?(reminder|timer|alarm)|alert(\s+me)?|"
            r"in\s+\d+\s+(second|minute|hour)s?|wake\s+me)\b",
            handle_schedule,
        ),
    ]
    return [(re.compile(pat, re.IGNORECASE), fn) for pat, fn in raw]


# ────────────────────────────────────────────────────────────────────────────

class Brain:
    """
    Routes a text command to the appropriate task handler.
    Optionally queries a local LLM for disambiguation.
    """

    def __init__(
        self,
        config: dict,
        memory: "Memory",  # noqa: F821 — forward reference
        response_queue: queue.Queue,
    ) -> None:
        """
        Args:
            config: Full config.yaml dict.
            memory: Shared Memory instance.
            response_queue: Queue for pushing responses back to the GUI.
        """
        self.config = config
        self.memory = memory
        self.response_queue = response_queue

        self._rules = _build_rules()

        bcfg = config.get("brain", {})
        self.llm_enabled: bool = bcfg.get("llm_enabled", False)
        self.ollama_host: str = bcfg.get("ollama_host", "http://localhost:11434")
        self.ollama_model: str = bcfg.get("ollama_model", "llama3")
        self.llm_timeout: int = bcfg.get("llm_timeout", 10)

        log.info(
            "Brain initialised (llm=%s, model=%s)",
            self.llm_enabled,
            self.ollama_model if self.llm_enabled else "N/A",
        )

    # ── Public API ────────────────────────────────────────────────────────────

    def process(self, command: str) -> None:
        """
        Parse intent and route the command.
        Executes in a thread so the voice event loop is never blocked.

        Args:
            command: Raw transcript text from the voice engine.
        """
        threading.Thread(
            target=self._process_blocking,
            args=(command,),
            daemon=True,
            name="BrainProcess",
        ).start()

    # ── Internal routing logic ────────────────────────────────────────────────

    def _process_blocking(self, command: str) -> None:
        """
        Blocking version of process() — runs in its own thread.

        Args:
            command: Raw transcript text.
        """
        log.info("Processing command: %s", command)
        response: str = ""

        # ── 1. Regex / keyword first pass ────────────────────────────────
        handler = self._match_intent(command)
        if handler:
            try:
                response = handler(command)
            except Exception as exc:
                log.error("Task handler error: %s", exc, exc_info=True)
                response = f"Task error: {exc}"
        # ── 2. Optional LLM fallback ─────────────────────────────────────
        elif self.llm_enabled:
            response = self._query_llm(command)
        # ── 3. Unrecognised ──────────────────────────────────────────────
        else:
            response = self._unknown_command(command)

        log.info("Response: %s", response)

        # ── Persist to memory & push response to GUI queue ───────────────
        self.memory.add_interaction(command=command, response=response)
        self._push_response(command=command, response=response)

    def _match_intent(self, command: str) -> Callable[[str], str] | None:
        """
        Test each compiled regex against the command.

        Args:
            command: Input text.

        Returns:
            The matched handler callable, or None if no match.
        """
        for pattern, handler in self._rules:
            if pattern.search(command):
                log.debug("Intent matched by pattern '%s'", pattern.pattern[:40])
                return handler
        return None

    def _unknown_command(self, command: str) -> str:
        """
        Produce a helpful response when no intent matches and LLM is off.

        Args:
            command: The unrecognised command text.

        Returns:
            Friendly string response.
        """
        suggestions = [
            "open Chrome",
            "take a screenshot",
            "set a timer for 5 minutes",
            "search YouTube for something",
            "what is the CPU usage",
        ]
        return (
            f"I didn't understand '{command}'. "
            f"Try something like: {', '.join(suggestions)}."
        )

    # ── LLM integration ───────────────────────────────────────────────────────

    def _query_llm(self, command: str) -> str:
        """
        Send the command to a locally running Ollama instance.
        Falls back to the unknown-command message on any error.

        Args:
            command: The natural language command.

        Returns:
            LLM-generated response string.
        """
        if not REQUESTS_AVAILABLE:
            return self._unknown_command(command)

        system_prompt = (
            "You are JARVIS, an AI desktop assistant. "
            "Respond concisely to the user's command in plain text (no markdown). "
            "If you cannot perform an action, say so briefly."
        )
        payload = {
            "model": self.ollama_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": command},
            ],
            "stream": False,
        }
        try:
            resp = _requests.post(
                f"{self.ollama_host}/api/chat",
                json=payload,
                timeout=self.llm_timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("message", {}).get("content", "").strip()
        except Exception as exc:
            log.error("LLM query failed: %s", exc)
            return self._unknown_command(command)

    # ── Queue helper ──────────────────────────────────────────────────────────

    def _push_response(self, command: str, response: str) -> None:
        """
        Push a structured response event to the GUI response_queue.

        Args:
            command: Original command text.
            response: Task handler output text.
        """
        event = {
            "type": "response",
            "command": command,
            "response": response,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
        }
        try:
            self.response_queue.put_nowait(event)
        except queue.Full:
            log.warning("response_queue full — dropping response")
