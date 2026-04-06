"""
JARVIS — AI Voice Automation Agent
Entry point: boots the GUI, initialises all subsystems,
and wires together threads via thread-safe queues.
"""

from __future__ import annotations

import logging
import queue
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

# ── Ensure the project root is on sys.path ──────────────────────────────────
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# ── Local imports ────────────────────────────────────────────────────────────
from core.memory import Memory
from core.brain import Brain
from core.voice import VoiceEngine
from gui.app import JarvisApp
import yaml


# ────────────────────────────────────────────────────────────────────────────
# Logging setup
# ────────────────────────────────────────────────────────────────────────────

def setup_logging(log_dir: Path, log_level: str = "INFO") -> logging.Logger:
    """
    Configure the root logger with both a rotating file handler
    and a coloured stream handler.

    Args:
        log_dir: Directory where jarvis.log will be written.
        log_level: One of DEBUG / INFO / WARNING / ERROR.

    Returns:
        Configured root logger instance.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "jarvis.log"

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Rotating file handler — max 5 MB × 3 backups
    file_handler = RotatingFileHandler(
        log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)

    # Console handler
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(fmt)

    root = logging.getLogger()
    root.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    root.addHandler(file_handler)
    root.addHandler(stream_handler)

    return root


# ────────────────────────────────────────────────────────────────────────────
# Config loader
# ────────────────────────────────────────────────────────────────────────────

def load_config(config_path: Path) -> dict:
    """
    Load config.yaml.  Falls back to an empty dict so the app
    can still boot with sensible defaults if the file is missing.

    Args:
        config_path: Absolute path to config.yaml.

    Returns:
        Parsed configuration dictionary.
    """
    if not config_path.exists():
        logging.warning("config.yaml not found at %s — using defaults", config_path)
        return {}
    with config_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


# ────────────────────────────────────────────────────────────────────────────
# Application bootstrap
# ────────────────────────────────────────────────────────────────────────────

class JarvisBootstrap:
    """
    Orchestrates startup of every JARVIS subsystem in the correct order,
    injects shared queues, and tears everything down gracefully on exit.
    """

    def __init__(self) -> None:
        self.config: dict = {}
        self.logger: logging.Logger | None = None

        # Thread-safe event queues that cross subsystem boundaries
        self.voice_event_queue: queue.Queue = queue.Queue(maxsize=100)
        self.response_queue: queue.Queue = queue.Queue(maxsize=100)

        # Subsystem references
        self.memory: Memory | None = None
        self.brain: Brain | None = None
        self.voice: VoiceEngine | None = None
        self.app: JarvisApp | None = None

        self._stop_event = threading.Event()

    # ── Initialisation ───────────────────────────────────────────────────────

    def boot(self) -> None:
        """Full startup sequence — call once from the main thread."""
        config_path = ROOT / "config.yaml"
        self.config = load_config(config_path)

        log_dir = ROOT / self.config.get("logging", {}).get("dir", "logs")
        log_level = self.config.get("logging", {}).get("level", "INFO")
        self.logger = setup_logging(log_dir, log_level)
        self.logger.info("═" * 60)
        self.logger.info("  JARVIS starting up …")
        self.logger.info("═" * 60)

        # 1. Memory / persistence
        self.memory = Memory(config=self.config)

        # 2. Brain (command router)
        self.brain = Brain(
            config=self.config,
            memory=self.memory,
            response_queue=self.response_queue,
        )

        # 3. Voice engine (runs in its own daemon thread)
        self.voice = VoiceEngine(
            config=self.config,
            voice_event_queue=self.voice_event_queue,
            stop_event=self._stop_event,
        )

        # 4. GUI (must run on the main thread)
        self.app = JarvisApp(
            config=self.config,
            voice_event_queue=self.voice_event_queue,
            response_queue=self.response_queue,
            brain=self.brain,
            voice=self.voice,
            stop_event=self._stop_event,
        )

        # Start voice engine thread AFTER GUI is created so the queue is ready
        voice_thread = threading.Thread(
            target=self.voice.run,
            name="VoiceEngine",
            daemon=True,
        )
        voice_thread.start()
        self.logger.info("VoiceEngine thread started (id=%s)", voice_thread.ident)

        # Hand control to Tk mainloop (blocks until window is closed)
        self.app.run()

    # ── Shutdown ─────────────────────────────────────────────────────────────

    def shutdown(self) -> None:
        """Signal all threads to stop and flush persistent state."""
        self.logger.info("JARVIS shutting down …")
        self._stop_event.set()
        if self.memory:
            self.memory.flush()
        self.logger.info("Goodbye.")


# ────────────────────────────────────────────────────────────────────────────
# Entry point
# ────────────────────────────────────────────────────────────────────────────

def main() -> None:
    """Main entry point — instantiates bootstrap and handles top-level errors."""
    bootstrap = JarvisBootstrap()
    try:
        bootstrap.boot()
    except KeyboardInterrupt:
        pass
    except Exception as exc:  # noqa: BLE001
        logging.critical("Fatal error during startup: %s", exc, exc_info=True)
        sys.exit(1)
    finally:
        bootstrap.shutdown()


if __name__ == "__main__":
    main()
