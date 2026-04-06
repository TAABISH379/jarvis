"""
JARVIS GUI — Canvas Animations
────────────────────────────────
OrbAnimator     → Concentric-ring pulsing orb with state-dependent colors
WaveformAnimator→ Simulated audio waveform bar

Both use root.after() scheduling — never background threads —
keeping all canvas operations on the Tk main thread.
"""

from __future__ import annotations

import logging
import math
import random
import time

import customtkinter as ctk  # type: ignore
import tkinter as tk

log = logging.getLogger(__name__)


# ────────────────────────────────────────────────────────────────────────────
# OrbAnimator
# ────────────────────────────────────────────────────────────────────────────

class OrbAnimator:
    """
    Animated pulsing orb rendered on a tkinter Canvas.

    States:
        idle     → slow, dim blue pulse
        listening→ quick cyan pulse with expanding rings
        speaking → orange pulse with glow rings
    """

    # Animation tick rate (ms)
    TICK_MS = 40  # ~25 fps

    # Per-state visual config
    _STATE_CONFIG = {
        "idle": {
            "core_color": "#003366",
            "ring_colors": ["#002244", "#001133", "#000822"],
            "pulse_speed": 0.015,
            "max_radius": 80,
            "core_radius": 30,
            "glow_intensity": 0.3,
        },
        "listening": {
            "core_color": "#00FFED",
            "ring_colors": ["#005F5A", "#003D3A", "#001F1E"],
            "pulse_speed": 0.06,
            "max_radius": 90,
            "core_radius": 35,
            "glow_intensity": 0.8,
        },
        "speaking": {
            "core_color": "#FF6B00",
            "ring_colors": ["#662B00", "#3D1A00", "#1F0D00"],
            "pulse_speed": 0.05,
            "max_radius": 85,
            "core_radius": 33,
            "glow_intensity": 0.7,
        },
    }

    def __init__(
        self,
        canvas: ctk.CTkCanvas,
        width: int,
        height: int,
        colors: dict,
    ) -> None:
        """
        Args:
            canvas: The CTkCanvas widget to draw on.
            width:  Canvas width in pixels.
            height: Canvas height in pixels.
            colors: App-wide design token dict.
        """
        self.canvas = canvas
        self.cx = width // 2
        self.cy = height // 2
        self.colors = colors

        self._state = "idle"
        self._phase = 0.0        # Animation phase [0, 2π)
        self._ring_phases: list[float] = [0.0, 2.094, 4.189]  # 2π/3 apart
        self._running = False
        self._after_id: str | None = None

    # ── Public API ────────────────────────────────────────────────────────────

    def set_state(self, state: str) -> None:
        """
        Switch the orb to a new visual state.

        Args:
            state: One of "idle", "listening", "speaking".
        """
        if state in self._STATE_CONFIG:
            self._state = state
        else:
            log.warning("Unknown orb state '%s' — defaulting to idle", state)
            self._state = "idle"

    def start(self) -> None:
        """Begin the animation loop."""
        self._running = True
        self._tick()

    def stop(self) -> None:
        """Halt the animation loop."""
        self._running = False
        if self._after_id:
            try:
                self.canvas.after_cancel(self._after_id)
            except Exception:
                pass

    # ── Animation loop ────────────────────────────────────────────────────────

    def _tick(self) -> None:
        """Single animation frame — called via canvas.after()."""
        if not self._running:
            return
        try:
            self._draw_frame()
        except Exception as exc:
            log.debug("Orb draw error: %s", exc)  # Canvas may have been destroyed

        self._after_id = self.canvas.after(self.TICK_MS, self._tick)

    def _draw_frame(self) -> None:
        """Render one frame of the orb animation."""
        cfg = self._STATE_CONFIG[self._state]
        self.canvas.delete("all")

        # Advance phase
        self._phase = (self._phase + cfg["pulse_speed"]) % (2 * math.pi)

        # ── Glow rings (outermost → inward) ──────────────────────────────
        for i, ring_color in enumerate(cfg["ring_colors"]):
            ring_phase = (self._phase + self._ring_phases[i]) % (2 * math.pi)
            # Radius oscillates between core_radius and max_radius
            osc = (math.sin(ring_phase) + 1) / 2  # 0-1
            radius = cfg["core_radius"] + osc * (cfg["max_radius"] - cfg["core_radius"])
            # Opacity encoded in color brightness — we pick pre-defined ring colors
            fade = max(0.05, (1 - i * 0.3) * cfg["glow_intensity"])
            self._draw_ring(radius=int(radius), color=ring_color, width=1 + i)
            # Advance sub-phases for organic flow
            self._ring_phases[i] = (self._ring_phases[i] + cfg["pulse_speed"] * 0.7) % (
                2 * math.pi
            )

        # ── Core orb ──────────────────────────────────────────────────────
        pulse = (math.sin(self._phase * 2) + 1) / 2  # 0-1
        core_r = cfg["core_radius"] + int(pulse * 5)
        # Inner gradient approximation with 3 concentric fills
        for layer in range(3, 0, -1):
            r = core_r - (3 - layer) * 5
            if r > 0:
                color = self._blend_color(
                    cfg["core_color"], self.colors["bg_panel"], (3 - layer) / 3
                )
                self._draw_filled_circle(r, color)

        # Bright centre dot
        self._draw_filled_circle(6, "#FFFFFF" if self._state != "idle" else "#334466")

        # ── Scan-line effect (HUD feel) ───────────────────────────────────
        scan_y = self.cy - cfg["max_radius"] + int(
            (time.time() % 2 / 2) * cfg["max_radius"] * 2
        )
        self.canvas.create_line(
            self.cx - cfg["max_radius"],
            scan_y,
            self.cx + cfg["max_radius"],
            scan_y,
            fill="#002244",
            width=1,
        )

    def _draw_ring(self, radius: int, color: str, width: int = 1) -> None:
        """
        Draw an unfilled circle (ring) centred on the orb.

        Args:
            radius: Circle radius.
            color:  Stroke color.
            width:  Stroke width.
        """
        self.canvas.create_oval(
            self.cx - radius, self.cy - radius,
            self.cx + radius, self.cy + radius,
            outline=color, width=width, fill="",
        )

    def _draw_filled_circle(self, radius: int, color: str) -> None:
        """
        Draw a filled circle centred on the orb.

        Args:
            radius: Circle radius.
            color:  Fill color.
        """
        self.canvas.create_oval(
            self.cx - radius, self.cy - radius,
            self.cx + radius, self.cy + radius,
            fill=color, outline="",
        )

    @staticmethod
    def _blend_color(hex_a: str, hex_b: str, t: float) -> str:
        """
        Linear interpolate between two hex colors.

        Args:
            hex_a: Source color (e.g. "#00FFED").
            hex_b: Target color.
            t:     0.0 = hex_a, 1.0 = hex_b.

        Returns:
            Blended hex color string.
        """
        def _parse(h: str) -> tuple[int, int, int]:
            h = h.lstrip("#")
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

        ra, ga, ba = _parse(hex_a)
        rb, gb, bb = _parse(hex_b)
        r = int(ra + (rb - ra) * t)
        g = int(ga + (gb - ga) * t)
        b = int(ba + (bb - ba) * t)
        return f"#{r:02X}{g:02X}{b:02X}"


# ────────────────────────────────────────────────────────────────────────────
# WaveformAnimator
# ────────────────────────────────────────────────────────────────────────────

class WaveformAnimator:
    """
    Simulated audio waveform displayed as vertical bars at the bottom of
    the window.  Activates (shows animated bars) and deactivates (shows
    a flat line) based on voice state.
    """

    TICK_MS = 60        # ~16 fps
    NUM_BARS = 64
    BAR_PADDING = 2

    def __init__(self, canvas: ctk.CTkCanvas, colors: dict) -> None:
        """
        Args:
            canvas: The canvas to draw on.
            colors: Design token dict.
        """
        self.canvas = canvas
        self.colors = colors

        self._active = False
        self._running = False
        self._after_id: str | None = None
        self._targets: list[float] = [0.05] * self.NUM_BARS
        self._current: list[float] = [0.05] * self.NUM_BARS
        self._phase = 0.0

    # ── Public API ────────────────────────────────────────────────────────────

    def set_active(self, active: bool) -> None:
        """
        Turn the waveform animation on or off.

        Args:
            active: True = animated bars, False = flat line.
        """
        self._active = active
        if not active:
            # Gently decay bars to flat
            self._targets = [0.05] * self.NUM_BARS

    def start(self) -> None:
        """Begin the animation loop."""
        self._running = True
        self._tick()

    def stop(self) -> None:
        """Halt the animation loop."""
        self._running = False
        if self._after_id:
            try:
                self.canvas.after_cancel(self._after_id)
            except Exception:
                pass

    # ── Animation loop ────────────────────────────────────────────────────────

    def _tick(self) -> None:
        """Single animation frame."""
        if not self._running:
            return
        try:
            self._update_targets()
            self._draw_frame()
        except Exception as exc:
            log.debug("Waveform draw error: %s", exc)

        self._after_id = self.canvas.after(self.TICK_MS, self._tick)

    def _update_targets(self) -> None:
        """Compute new target bar heights using sinusoidal + noise model."""
        if self._active:
            self._phase += 0.18
            for i in range(self.NUM_BARS):
                # Combine multiple sine frequencies for organic feel
                base = (
                    0.5 * math.sin(self._phase + i * 0.3)
                    + 0.3 * math.sin(self._phase * 1.7 + i * 0.5)
                    + 0.2 * math.sin(self._phase * 0.6 - i * 0.2)
                )
                # Normalise to [0.05, 0.95]
                normalised = (base + 1) / 2 * 0.9 + 0.05
                # Add small random jitter for realism
                self._targets[i] = normalised + random.gauss(0, 0.03)
                self._targets[i] = max(0.05, min(0.95, self._targets[i]))

        # Smooth interpolation: current → target (lerp)
        for i in range(self.NUM_BARS):
            self._current[i] += (self._targets[i] - self._current[i]) * 0.25

    def _draw_frame(self) -> None:
        """Render one frame of the waveform."""
        self.canvas.delete("all")
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if w <= 1 or h <= 1:
            return

        bar_width = (w - self.BAR_PADDING) / self.NUM_BARS
        mid_y = h // 2

        for i, level in enumerate(self._current):
            x0 = i * bar_width + self.BAR_PADDING // 2
            x1 = x0 + bar_width - self.BAR_PADDING
            bar_h = int(level * (h - 4) / 2)

            # Colour gradient based on level
            if level > 0.7:
                color = self.colors["accent_cyan"]
            elif level > 0.4:
                color = self.colors["accent_blue"]
            else:
                color = self.colors["text_muted"]

            # Draw symmetric bar (above and below centre)
            self.canvas.create_rectangle(
                x0, mid_y - bar_h,
                x1, mid_y + bar_h,
                fill=color,
                outline="",
            )
