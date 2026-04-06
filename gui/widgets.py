"""
JARVIS GUI — Custom Widgets
────────────────────────────
ConversationLog  → Scrollable chat-style transcript widget
SystemStatsPanel → Live CPU / RAM / disk / clock / uptime display
ToastOverlay     → Fade-in / fade-out notification toast
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from typing import Optional

import customtkinter as ctk  # type: ignore
import tkinter as tk

log = logging.getLogger(__name__)

# Optional psutil for live stats
try:
    import psutil  # type: ignore
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False


# ────────────────────────────────────────────────────────────────────────────
# ConversationLog
# ────────────────────────────────────────────────────────────────────────────

class ConversationLog:
    """
    Scrollable conversation panel.  Each exchange has a user command
    bubble and a JARVIS response bubble, styled with distinct colors.
    """

    def __init__(self, parent: ctk.CTkFrame, colors: dict) -> None:
        """
        Args:
            parent: Parent frame where the log is placed.
            colors: Design token dict from app.py.
        """
        self.colors = colors

        # Outer scrollable frame
        self._scroll_frame = ctk.CTkScrollableFrame(
            parent,
            fg_color=colors["bg_deep"],
            corner_radius=0,
            scrollbar_button_color=colors["bg_card"],
            scrollbar_button_hover_color=colors["accent_glow"],
        )
        self._scroll_frame.pack(fill="both", expand=True, padx=8, pady=(0, 4))

        # Keep track of message frames for clearing
        self._rows: list[ctk.CTkFrame] = []

        # Welcome message
        self._add_system_message(
            "JARVIS online. Say 'Hey Jarvis' to activate, "
            "or type a command below."
        )

    # ── Public methods ────────────────────────────────────────────────────────

    def add_exchange(self, command: str, response: str, timestamp: str) -> None:
        """
        Add a user command + JARVIS response pair.

        Args:
            command: User's spoken / typed command.
            response: JARVIS response text.
            timestamp: HH:MM:SS string.
        """
        self._add_user_bubble(command, timestamp)
        self._add_jarvis_bubble(response, timestamp)
        self._scroll_to_bottom()

    def add_error(self, message: str) -> None:
        """
        Display an error message in the log.

        Args:
            message: Error description.
        """
        row = ctk.CTkFrame(
            self._scroll_frame,
            fg_color=self.colors["bg_card"],
            corner_radius=6,
            border_color=self.colors["danger"],
            border_width=1,
        )
        row.pack(fill="x", padx=6, pady=3)
        ctk.CTkLabel(
            row,
            text=f"⚠  {message}",
            font=("Courier New", 10),
            text_color=self.colors["danger"],
            anchor="w",
            wraplength=500,
        ).pack(fill="x", padx=10, pady=6)
        self._rows.append(row)
        self._scroll_to_bottom()

    def clear(self) -> None:
        """Remove all conversation entries."""
        for row in self._rows:
            row.destroy()
        self._rows.clear()
        self._add_system_message("Log cleared.")

    # ── Builder helpers ───────────────────────────────────────────────────────

    def _add_user_bubble(self, text: str, timestamp: str) -> None:
        """
        Add a right-aligned user command bubble.

        Args:
            text: Command text.
            timestamp: Time string.
        """
        outer = ctk.CTkFrame(self._scroll_frame, fg_color="transparent")
        outer.pack(fill="x", padx=6, pady=(6, 2))

        bubble = ctk.CTkFrame(
            outer,
            fg_color=self.colors["bg_card"],
            corner_radius=10,
            border_color=self.colors["accent_glow"],
            border_width=1,
        )
        bubble.pack(side="right", anchor="e", padx=(60, 0))

        header = ctk.CTkFrame(bubble, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(6, 0))
        ctk.CTkLabel(
            header,
            text="YOU",
            font=("Courier New", 8, "bold"),
            text_color=self.colors["accent_blue"],
        ).pack(side="left")
        ctk.CTkLabel(
            header,
            text=timestamp,
            font=("Courier New", 8),
            text_color=self.colors["text_muted"],
        ).pack(side="right")

        ctk.CTkLabel(
            bubble,
            text=text,
            font=("Courier New", 11),
            text_color=self.colors["text_primary"],
            anchor="w",
            wraplength=420,
            justify="left",
        ).pack(fill="x", padx=10, pady=(2, 8))

        self._rows.append(outer)

    def _add_jarvis_bubble(self, text: str, timestamp: str) -> None:
        """
        Add a left-aligned JARVIS response bubble.

        Args:
            text: Response text.
            timestamp: Time string.
        """
        outer = ctk.CTkFrame(self._scroll_frame, fg_color="transparent")
        outer.pack(fill="x", padx=6, pady=(2, 6))

        bubble = ctk.CTkFrame(
            outer,
            fg_color="#090F28",
            corner_radius=10,
            border_color=self.colors["accent_cyan"],
            border_width=1,
        )
        bubble.pack(side="left", anchor="w", padx=(0, 60))

        header = ctk.CTkFrame(bubble, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(6, 0))
        ctk.CTkLabel(
            header,
            text="⚡ JARVIS",
            font=("Courier New", 8, "bold"),
            text_color=self.colors["accent_cyan"],
        ).pack(side="left")
        ctk.CTkLabel(
            header,
            text=timestamp,
            font=("Courier New", 8),
            text_color=self.colors["text_muted"],
        ).pack(side="right")

        ctk.CTkLabel(
            bubble,
            text=text,
            font=("Courier New", 11),
            text_color=self.colors["text_primary"],
            anchor="w",
            wraplength=420,
            justify="left",
        ).pack(fill="x", padx=10, pady=(2, 8))

        self._rows.append(outer)

    def _add_system_message(self, text: str) -> None:
        """
        Add a centred system announcement.

        Args:
            text: Announcement text.
        """
        row = ctk.CTkFrame(self._scroll_frame, fg_color="transparent")
        row.pack(fill="x", padx=6, pady=4)
        ctk.CTkLabel(
            row,
            text=f"── {text} ──",
            font=("Courier New", 9, "italic"),
            text_color=self.colors["text_muted"],
        ).pack(anchor="center")
        self._rows.append(row)

    def _scroll_to_bottom(self) -> None:
        """Force the scrollable frame to show the latest entry."""
        try:
            self._scroll_frame._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass


# ────────────────────────────────────────────────────────────────────────────
# SystemStatsPanel
# ────────────────────────────────────────────────────────────────────────────

class SystemStatsPanel:
    """
    Panel displaying live CPU, RAM, disk usage, uptime, and clock.
    Refreshed by the GUI's stats polling loop.
    """

    def __init__(self, parent: ctk.CTkFrame, colors: dict) -> None:
        """
        Args:
            parent: Parent frame for the stats panel.
            colors: Design token dict.
        """
        self.colors = colors
        self._vars: dict[str, ctk.StringVar] = {}

        ctk.CTkLabel(
            parent,
            text="SYS MONITOR",
            font=("Courier New", 9),
            text_color=colors["text_muted"],
        ).pack(pady=(14, 6))

        # Build each stat row
        stat_defs = [
            ("CLOCK", "clock", "🕐"),
            ("UPTIME", "uptime", "⏱"),
            ("CPU", "cpu", "🔲"),
            ("RAM", "ram", "💾"),
            ("DISK C:", "disk", "💿"),
            ("PROCESSES", "procs", "⚙"),
        ]
        for label, key, icon in stat_defs:
            self._build_stat_row(parent, label=label, key=key, icon=icon)

        # CPU bar
        self._cpu_bar_label = ctk.CTkLabel(
            parent,
            text="CPU",
            font=("Courier New", 8),
            text_color=colors["text_muted"],
        )
        self._cpu_bar_label.pack(anchor="w", padx=16, pady=(8, 2))

        self._cpu_bar = ctk.CTkProgressBar(
            parent,
            progress_color=colors["accent_cyan"],
            fg_color=colors["bg_card"],
            height=6,
            corner_radius=3,
        )
        self._cpu_bar.pack(fill="x", padx=16, pady=(0, 4))
        self._cpu_bar.set(0)

        # RAM bar
        self._ram_bar_label = ctk.CTkLabel(
            parent,
            text="RAM",
            font=("Courier New", 8),
            text_color=colors["text_muted"],
        )
        self._ram_bar_label.pack(anchor="w", padx=16, pady=(4, 2))

        self._ram_bar = ctk.CTkProgressBar(
            parent,
            progress_color=colors["accent_blue"],
            fg_color=colors["bg_card"],
            height=6,
            corner_radius=3,
        )
        self._ram_bar.pack(fill="x", padx=16, pady=(0, 4))
        self._ram_bar.set(0)

        # Initial refresh
        self.refresh(uptime="00:00:00")

    def _build_stat_row(
        self, parent: ctk.CTkFrame, label: str, key: str, icon: str
    ) -> None:
        """
        Create a label + value row for a single stat.

        Args:
            parent: Parent frame.
            label: Left-side label text.
            key: Key used in self._vars dict.
            icon: Unicode icon for the stat.
        """
        row = ctk.CTkFrame(
            parent,
            fg_color=self.colors["bg_card"],
            corner_radius=6,
        )
        row.pack(fill="x", padx=12, pady=3)

        ctk.CTkLabel(
            row,
            text=f"{icon} {label}",
            font=("Courier New", 8),
            text_color=self.colors["text_muted"],
            width=80,
            anchor="w",
        ).pack(side="left", padx=8, pady=5)

        var = ctk.StringVar(value="—")
        self._vars[key] = var

        ctk.CTkLabel(
            row,
            textvariable=var,
            font=("Courier New", 9, "bold"),
            text_color=self.colors["text_primary"],
            anchor="e",
        ).pack(side="right", padx=8, pady=5)

    def refresh(self, uptime: str) -> None:
        """
        Fetch current system stats and update all label variables.

        Args:
            uptime: Pre-computed uptime string from main app.
        """
        # Clock
        self._vars["clock"].set(datetime.now().strftime("%H:%M:%S"))
        self._vars["uptime"].set(uptime)

        if not PSUTIL_AVAILABLE:
            for key in ("cpu", "ram", "disk", "procs"):
                self._vars[key].set("N/A")
            return

        # CPU
        try:
            cpu = psutil.cpu_percent(interval=None)
            self._vars["cpu"].set(f"{cpu:.0f}%")
            self._cpu_bar.set(cpu / 100.0)
            # Colour-code bar: green < 60%, yellow < 85%, red >= 85%
            if cpu >= 85:
                self._cpu_bar.configure(progress_color=self.colors["danger"])
            elif cpu >= 60:
                self._cpu_bar.configure(progress_color=self.colors["warning"])
            else:
                self._cpu_bar.configure(progress_color=self.colors["accent_cyan"])
        except Exception:
            self._vars["cpu"].set("ERR")

        # RAM
        try:
            vm = psutil.virtual_memory()
            self._vars["ram"].set(f"{vm.percent:.0f}%")
            self._ram_bar.set(vm.percent / 100.0)
            if vm.percent >= 85:
                self._ram_bar.configure(progress_color=self.colors["danger"])
            elif vm.percent >= 70:
                self._ram_bar.configure(progress_color=self.colors["warning"])
            else:
                self._ram_bar.configure(progress_color=self.colors["accent_blue"])
        except Exception:
            self._vars["ram"].set("ERR")

        # Disk
        try:
            disk_part = "C:\\" if sys.platform == "win32" else "/"
            disk = psutil.disk_usage(disk_part)
            self._vars["disk"].set(f"{disk.percent:.0f}%")
        except Exception:
            self._vars["disk"].set("ERR")

        # Process count
        try:
            self._vars["procs"].set(str(len(psutil.pids())))
        except Exception:
            self._vars["procs"].set("ERR")


# ────────────────────────────────────────────────────────────────────────────
# ToastOverlay
# ────────────────────────────────────────────────────────────────────────────

class ToastOverlay:
    """
    Non-blocking, fade-in/fade-out notification toast anchored to the
    bottom-right of the root window.
    """

    FADE_STEPS = 20
    FADE_MS = 20       # ms per step
    HOLD_MS = 2500     # How long to display at full opacity

    def __init__(self, root: ctk.CTk, colors: dict) -> None:
        """
        Args:
            root: The root Tk / CTk window.
            colors: Design token dict.
        """
        self.root = root
        self.colors = colors
        self._toast_win: Optional[tk.Toplevel] = None
        self._after_id: Optional[str] = None

    def show(self, message: str) -> None:
        """
        Display a toast notification with the given message.
        Cancels any existing toast first.

        Args:
            message: Text to display in the toast.
        """
        self._cancel_existing()
        self._create_toast(message)

    # ── Internal ──────────────────────────────────────────────────────────────

    def _create_toast(self, message: str) -> None:
        """
        Build and animate the toast window.

        Args:
            message: Notification text.
        """
        tw = tk.Toplevel(self.root)
        self._toast_win = tw
        tw.overrideredirect(True)              # No title bar
        tw.attributes("-topmost", True)
        tw.attributes("-alpha", 0.0)           # Start transparent

        frame = tk.Frame(
            tw,
            bg="#0C1632",
            relief="flat",
            bd=0,
        )
        frame.pack(fill="both", expand=True)

        # Coloured left border strip
        tk.Frame(frame, bg=self.colors["accent_cyan"], width=4).pack(
            side="left", fill="y"
        )

        tk.Label(
            frame,
            text=f"⚡  {message}",
            bg="#0C1632",
            fg=self.colors["text_primary"],
            font=("Courier New", 10),
            wraplength=280,
            justify="left",
            padx=10,
            pady=10,
        ).pack(side="left", padx=4)

        # Position: bottom-right of root window
        self.root.update_idletasks()
        rw = self.root.winfo_width()
        rh = self.root.winfo_height()
        rx = self.root.winfo_rootx()
        ry = self.root.winfo_rooty()

        tw.update_idletasks()
        tw_w = tw.winfo_reqwidth()
        tw_h = tw.winfo_reqheight()
        x = rx + rw - tw_w - 20
        y = ry + rh - tw_h - 60
        tw.geometry(f"+{x}+{y}")

        # Fade in
        self._fade(tw, 0.0, 1.0, self.FADE_STEPS, self.FADE_MS, on_done=self._hold)

    def _fade(
        self,
        win: tk.Toplevel,
        from_alpha: float,
        to_alpha: float,
        steps: int,
        step_ms: int,
        on_done: Optional[callable] = None,
    ) -> None:
        """
        Animate transparency from *from_alpha* to *to_alpha* over N steps.

        Args:
            win: Toplevel window to animate.
            from_alpha: Starting alpha (0.0 – 1.0).
            to_alpha: Target alpha.
            steps: Number of animation steps.
            step_ms: Milliseconds per step.
            on_done: Optional callback when animation completes.
        """
        delta = (to_alpha - from_alpha) / max(1, steps)
        current = from_alpha

        def _step(remaining: int, alpha: float) -> None:
            if not win.winfo_exists():
                return
            alpha = max(0.0, min(1.0, alpha))
            win.attributes("-alpha", alpha)
            if remaining > 0:
                self._after_id = self.root.after(
                    step_ms, _step, remaining - 1, alpha + delta
                )
            elif on_done:
                on_done()

        _step(steps, current)

    def _hold(self) -> None:
        """Hold the toast at full opacity, then start fade-out."""
        if self._toast_win and self._toast_win.winfo_exists():
            self._after_id = self.root.after(self.HOLD_MS, self._start_fade_out)

    def _start_fade_out(self) -> None:
        """Begin fade-out animation."""
        if self._toast_win and self._toast_win.winfo_exists():
            self._fade(
                self._toast_win, 1.0, 0.0, self.FADE_STEPS, self.FADE_MS, on_done=self._destroy
            )

    def _destroy(self) -> None:
        """Destroy the toast window after fade-out."""
        if self._toast_win:
            try:
                self._toast_win.destroy()
            except Exception:
                pass
            self._toast_win = None

    def _cancel_existing(self) -> None:
        """Cancel any in-progress toast animation."""
        if self._after_id:
            try:
                self.root.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        self._destroy()
