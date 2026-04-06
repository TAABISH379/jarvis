"""
JARVIS GUI — Main Application Window
──────────────────────────────────────
CustomTkinter dark-mode window with three-panel layout:
  LEFT   → Animated pulsing orb (idle / listening / speaking)
  CENTER → Conversation log + real-time transcript + text input
  RIGHT  → System stats panel (CPU, RAM, disk, clock, uptime)

All voice events arrive via thread-safe Queue and are
dispatched in the Tk mainloop via after() polling.
"""

from __future__ import annotations

import logging
import queue
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import customtkinter as ctk  # type: ignore

from gui.animations import OrbAnimator, WaveformAnimator
from gui.widgets import ConversationLog, SystemStatsPanel, ToastOverlay

if TYPE_CHECKING:
    from core.brain import Brain
    from core.voice import VoiceEngine

log = logging.getLogger(__name__)

# ── Design tokens ─────────────────────────────────────────────────────────────
COLORS = {
    "bg_deep": "#050A18",
    "bg_panel": "#080E24",
    "bg_card": "#0C1632",
    "accent_blue": "#00A8FF",
    "accent_cyan": "#00FFED",
    "accent_glow": "#0066CC",
    "text_primary": "#E0F4FF",
    "text_secondary": "#6B8FAF",
    "text_muted": "#3A5270",
    "border": "#0F2040",
    "success": "#00FF88",
    "warning": "#FFB700",
    "danger": "#FF3860",
    "listening": "#00FFED",
    "speaking": "#FF6B00",
}

FONT_MONO = ("Courier New", 11)
FONT_MONO_SM = ("Courier New", 9)
FONT_UI = ("Segoe UI", 10)
FONT_TITLE = ("Segoe UI", 13, "bold")

# Poll interval for the queue-drain loop (ms)
QUEUE_POLL_MS = 50
# Stats refresh interval (ms)
STATS_POLL_MS = 2000

# ─────────────────────────────────────────────────────────────────────────────


class JarvisApp:
    """
    Main JARVIS GUI application.
    Must be instantiated and .run() called on the main thread.
    """

    def __init__(
        self,
        config: dict,
        voice_event_queue: queue.Queue,
        response_queue: queue.Queue,
        brain: "Brain",
        voice: "VoiceEngine",
        stop_event: threading.Event,
    ) -> None:
        """
        Args:
            config: Full config.yaml dict.
            voice_event_queue: Events from VoiceEngine → GUI.
            response_queue: Responses from Brain → GUI.
            brain: Brain instance (for text-input commands).
            voice: VoiceEngine instance (for TTS + push-to-talk).
            stop_event: Shared stop signal.
        """
        self.config = config
        self.voice_q = voice_event_queue
        self.response_q = response_queue
        self.brain = brain
        self.voice = voice
        self.stop_event = stop_event

        self._start_time = datetime.now()
        self._current_state = "idle"  # idle | listening | speaking

        # Wire TTS callback into schedule module
        try:
            from core.tasks.schedule import set_speak_callback
            set_speak_callback(self.voice.speak)
        except Exception as exc:
            log.warning("Could not set schedule speak callback: %s", exc)

        # ── CustomTkinter global config ───────────────────────────────────
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.root = ctk.CTk()
        self.root.title("JARVIS — AI Voice Assistant")
        self.root.geometry("1280x780")
        self.root.minsize(960, 620)
        self.root.configure(fg_color=COLORS["bg_deep"])
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # ── Build UI ─────────────────────────────────────────────────────
        self._build_top_bar()
        self._build_main_panels()
        self._build_bottom_bar()

        # ── Keyboard shortcuts ────────────────────────────────────────────
        self.root.bind("<Control-space>", lambda _: self._push_to_talk())
        self.root.bind("<Return>", lambda _: self._send_text_command())

        # ── Start polling loops ───────────────────────────────────────────
        self.root.after(QUEUE_POLL_MS, self._poll_queues)
        self.root.after(STATS_POLL_MS, self._refresh_stats)

        log.info("JarvisApp UI built successfully")

    # ── Top bar ───────────────────────────────────────────────────────────────

    def _build_top_bar(self) -> None:
        """Build the header bar with JARVIS logo and mic/settings controls."""
        bar = ctk.CTkFrame(
            self.root,
            fg_color=COLORS["bg_panel"],
            corner_radius=0,
            height=52,
            border_color=COLORS["border"],
            border_width=1,
        )
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)

        # Logo / title
        ctk.CTkLabel(
            bar,
            text="⚡ JARVIS",
            font=("Courier New", 20, "bold"),
            text_color=COLORS["accent_cyan"],
        ).pack(side="left", padx=20, pady=10)

        ctk.CTkLabel(
            bar,
            text="AI Voice Automation Agent",
            font=FONT_UI,
            text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=0, pady=10)

        # Mic status indicator
        self._mic_label = ctk.CTkLabel(
            bar,
            text="● IDLE",
            font=("Courier New", 11, "bold"),
            text_color=COLORS["text_muted"],
        )
        self._mic_label.pack(side="right", padx=20)

        # Version badge
        ctk.CTkLabel(
            bar,
            text="v1.0.0",
            font=FONT_MONO_SM,
            text_color=COLORS["text_muted"],
        ).pack(side="right", padx=10)

    # ── Main panels ───────────────────────────────────────────────────────────

    def _build_main_panels(self) -> None:
        """Create the three-column layout inside a container frame."""
        container = ctk.CTkFrame(self.root, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=8, pady=8)

        # LEFT — Orb panel (fixed width)
        left = ctk.CTkFrame(
            container,
            fg_color=COLORS["bg_panel"],
            corner_radius=12,
            border_color=COLORS["border"],
            border_width=1,
            width=240,
        )
        left.pack(side="left", fill="y", padx=(0, 6))
        left.pack_propagate(False)
        self._build_orb_panel(left)

        # RIGHT — System stats panel (fixed width)
        right = ctk.CTkFrame(
            container,
            fg_color=COLORS["bg_panel"],
            corner_radius=12,
            border_color=COLORS["border"],
            border_width=1,
            width=240,
        )
        right.pack(side="right", fill="y", padx=(6, 0))
        right.pack_propagate(False)
        self.stats_panel = SystemStatsPanel(right, colors=COLORS)

        # CENTER — Conversation log
        center = ctk.CTkFrame(
            container,
            fg_color=COLORS["bg_panel"],
            corner_radius=12,
            border_color=COLORS["border"],
            border_width=1,
        )
        center.pack(side="left", fill="both", expand=True, padx=6)
        self._build_center_panel(center)

    def _build_orb_panel(self, parent: ctk.CTkFrame) -> None:
        """
        Build the left panel containing the animated orb.

        Args:
            parent: Parent frame for the orb.
        """
        ctk.CTkLabel(
            parent,
            text="STATUS",
            font=("Courier New", 9),
            text_color=COLORS["text_muted"],
        ).pack(pady=(14, 0))

        # Canvas for the pulsing orb
        self.orb_canvas = ctk.CTkCanvas(
            parent,
            width=200,
            height=200,
            bg=COLORS["bg_panel"],
            highlightthickness=0,
        )
        self.orb_canvas.pack(pady=10)

        # State label below orb
        self._state_label = ctk.CTkLabel(
            parent,
            text="IDLE",
            font=("Courier New", 13, "bold"),
            text_color=COLORS["text_muted"],
        )
        self._state_label.pack(pady=(0, 6))

        # Push-to-talk button
        self._ptalk_btn = ctk.CTkButton(
            parent,
            text="🎤  Hold to Talk\n⌨  Ctrl+Space",
            font=FONT_UI,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["accent_glow"],
            border_color=COLORS["accent_blue"],
            border_width=1,
            text_color=COLORS["text_secondary"],
            corner_radius=8,
            command=self._push_to_talk,
            width=180,
        )
        self._ptalk_btn.pack(pady=6)

        # Divider
        ctk.CTkFrame(parent, fg_color=COLORS["border"], height=1).pack(
            fill="x", padx=16, pady=8
        )

        # Wake word status
        ww_enabled = self.config.get("voice", {}).get("wake_word_enabled", True)
        ww_text = "● WAKE WORD ON" if ww_enabled else "○ WAKE WORD OFF"
        ww_color = COLORS["success"] if ww_enabled else COLORS["text_muted"]
        ctk.CTkLabel(
            parent,
            text=ww_text,
            font=FONT_MONO_SM,
            text_color=ww_color,
        ).pack(pady=2)

        stt = self.config.get("voice", {}).get("stt_engine", "google").upper()
        ctk.CTkLabel(
            parent,
            text=f"STT: {stt}",
            font=FONT_MONO_SM,
            text_color=COLORS["text_muted"],
        ).pack(pady=2)

        # Start the orb animation
        self.orb_anim = OrbAnimator(
            canvas=self.orb_canvas,
            width=200,
            height=200,
            colors=COLORS,
        )
        self.orb_anim.start()

    def _build_center_panel(self, parent: ctk.CTkFrame) -> None:
        """
        Build the center panel with conversation log and text input.

        Args:
            parent: Parent frame for conversation panel.
        """
        # Section header
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", padx=12, pady=(12, 4))

        ctk.CTkLabel(
            hdr,
            text="CONVERSATION LOG",
            font=("Courier New", 9),
            text_color=COLORS["text_muted"],
        ).pack(side="left")

        self._clear_btn = ctk.CTkButton(
            hdr,
            text="Clear",
            font=FONT_MONO_SM,
            fg_color="transparent",
            hover_color=COLORS["bg_card"],
            text_color=COLORS["text_muted"],
            border_width=0,
            width=50,
            height=22,
            command=self._clear_log,
        )
        self._clear_btn.pack(side="right")

        # Conversation log widget
        self.conv_log = ConversationLog(parent, colors=COLORS)

        # Real-time transcript label
        self._transcript_var = ctk.StringVar(value="")
        self._transcript_label = ctk.CTkLabel(
            parent,
            textvariable=self._transcript_var,
            font=("Courier New", 11, "italic"),
            text_color=COLORS["accent_cyan"],
            anchor="w",
            wraplength=500,
        )
        self._transcript_label.pack(fill="x", padx=14, pady=(4, 0))

        # Text input row (fallback)
        input_row = ctk.CTkFrame(parent, fg_color="transparent")
        input_row.pack(fill="x", padx=12, pady=10)

        self._text_input = ctk.CTkEntry(
            input_row,
            placeholder_text="Type a command or press Ctrl+Space to speak …",
            font=FONT_MONO,
            fg_color=COLORS["bg_card"],
            border_color=COLORS["accent_glow"],
            border_width=1,
            text_color=COLORS["text_primary"],
            corner_radius=8,
            height=38,
        )
        self._text_input.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self._text_input.bind("<Return>", lambda _: self._send_text_command())

        send_btn = ctk.CTkButton(
            input_row,
            text="Send",
            font=FONT_UI,
            fg_color=COLORS["accent_glow"],
            hover_color=COLORS["accent_blue"],
            text_color=COLORS["text_primary"],
            corner_radius=8,
            width=70,
            height=38,
            command=self._send_text_command,
        )
        send_btn.pack(side="right")

    def _build_bottom_bar(self) -> None:
        """Build the waveform + status bar at the bottom of the window."""
        bar = ctk.CTkFrame(
            self.root,
            fg_color=COLORS["bg_panel"],
            corner_radius=0,
            height=50,
            border_color=COLORS["border"],
            border_width=1,
        )
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)

        # Waveform canvas
        self.wave_canvas = ctk.CTkCanvas(
            bar,
            height=40,
            bg=COLORS["bg_panel"],
            highlightthickness=0,
        )
        self.wave_canvas.pack(fill="x", padx=10, pady=5)

        self.wave_anim = WaveformAnimator(self.wave_canvas, colors=COLORS)
        self.wave_anim.start()

        # Status text
        self._status_var = ctk.StringVar(value="Ready. Say 'Hey Jarvis' or press Ctrl+Space.")
        status_lbl = ctk.CTkLabel(
            bar,
            textvariable=self._status_var,
            font=FONT_MONO_SM,
            text_color=COLORS["text_muted"],
            anchor="w",
        )
        # Overlaid on the right side
        status_lbl.place(relx=0.0, rely=0.5, anchor="w", x=12)

    # ── Queue polling ─────────────────────────────────────────────────────────

    def _poll_queues(self) -> None:
        """
        Drain both voice and response queues.
        Reschedules itself every QUEUE_POLL_MS milliseconds.
        """
        # Voice events
        try:
            while True:
                event = self.voice_q.get_nowait()
                self._handle_voice_event(event)
        except queue.Empty:
            pass

        # Response events
        try:
            while True:
                event = self.response_q.get_nowait()
                self._handle_response_event(event)
        except queue.Empty:
            pass

        if not self.stop_event.is_set():
            self.root.after(QUEUE_POLL_MS, self._poll_queues)

    def _handle_voice_event(self, event: dict) -> None:
        """
        Process a single voice event from the VoiceEngine.

        Args:
            event: Dict with key "type" and event-specific fields.
        """
        etype = event.get("type")

        if etype == "state":
            self._set_state(event.get("state", "idle"))
        elif etype == "wake_word":
            self._set_state("listening")
            self._status_var.set("Wake word detected — listening …")
        elif etype == "transcript":
            text = event.get("text", "")
            self._transcript_var.set(f"🎤 {text}")
            self._status_var.set(f"Processing: {text[:60]}…" if len(text) > 60 else f"Processing: {text}")
            # Route to brain (non-blocking)
            self.brain.process(text)
        elif etype == "error":
            msg = event.get("message", "Unknown error")
            log.warning("Voice error: %s", msg)
            self._status_var.set(f"Voice error: {msg}")
            self.conv_log.add_error(msg)

    def _handle_response_event(self, event: dict) -> None:
        """
        Display a Brain response in the conversation log.

        Args:
            event: Dict with "command", "response", "timestamp" fields.
        """
        cmd = event.get("command", "")
        resp = event.get("response", "")
        ts = event.get("timestamp", datetime.now().strftime("%H:%M:%S"))

        # Clear real-time transcript
        self._transcript_var.set("")

        # Add to conversation log
        self.conv_log.add_exchange(command=cmd, response=resp, timestamp=ts)

        # Speak the response
        if resp:
            self.voice.speak(resp)

        # Show toast for completions
        short_resp = resp[:80] + "…" if len(resp) > 80 else resp
        if hasattr(self, "_toast"):
            self._toast.show(short_resp)

        self._status_var.set("Ready. Say 'Hey Jarvis' or press Ctrl+Space.")

    # ── Stats refresh ─────────────────────────────────────────────────────────

    def _refresh_stats(self) -> None:
        """Periodically update the system stats panel."""
        uptime = datetime.now() - self._start_time
        uptime_str = str(uptime).split(".")[0]  # Drop microseconds
        self.stats_panel.refresh(uptime=uptime_str)
        self.root.after(STATS_POLL_MS, self._refresh_stats)

    # ── State management ──────────────────────────────────────────────────────

    def _set_state(self, state: str) -> None:
        """
        Update the orb, mic label, and wave animation for the new state.

        Args:
            state: One of "idle", "listening", "speaking".
        """
        self._current_state = state

        if state == "idle":
            self._state_label.configure(text="IDLE", text_color=COLORS["text_muted"])
            self._mic_label.configure(text="● IDLE", text_color=COLORS["text_muted"])
            self.wave_anim.set_active(False)
            self.orb_anim.set_state("idle")
        elif state == "listening":
            self._state_label.configure(text="LISTENING", text_color=COLORS["accent_cyan"])
            self._mic_label.configure(text="● LISTENING", text_color=COLORS["accent_cyan"])
            self.wave_anim.set_active(True)
            self.orb_anim.set_state("listening")
            self._status_var.set("Listening …")
        elif state == "speaking":
            self._state_label.configure(text="SPEAKING", text_color=COLORS["speaking"])
            self._mic_label.configure(text="● SPEAKING", text_color=COLORS["speaking"])
            self.wave_anim.set_active(True)
            self.orb_anim.set_state("speaking")

    # ── User actions ──────────────────────────────────────────────────────────

    def _push_to_talk(self) -> None:
        """Trigger the VoiceEngine's push-to-talk mode."""
        if self._current_state == "idle":
            self.voice.push_to_talk()

    def _send_text_command(self) -> None:
        """Send the typed text command to the Brain."""
        text = self._text_input.get().strip()
        if not text:
            return
        self._text_input.delete(0, "end")
        self._transcript_var.set(f"⌨ {text}")
        self._status_var.set(f"Processing: {text[:60]}")
        self.brain.process(text)

    def _clear_log(self) -> None:
        """Clear the conversation log display."""
        self.conv_log.clear()

    # ── Window lifecycle ──────────────────────────────────────────────────────

    def _on_close(self) -> None:
        """Handle window close — signal all threads to stop."""
        log.info("Window close requested")
        self.stop_event.set()
        if hasattr(self, "orb_anim"):
            self.orb_anim.stop()
        if hasattr(self, "wave_anim"):
            self.wave_anim.stop()
        self.root.destroy()

    def run(self) -> None:
        """Start the Tk mainloop (blocks until window is closed)."""
        log.info("Entering Tk mainloop")
        # Toast overlay (initialised here so root exists)
        self._toast = ToastOverlay(self.root, colors=COLORS)
        self.root.mainloop()
