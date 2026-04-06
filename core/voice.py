"""
JARVIS Voice Engine
───────────────────
• Wake-word detection  → pvporcupine (offline) or keyword fallback
• Speech-to-Text       → faster-whisper (offline) OR Google STT (online)
• Text-to-Speech       → pyttsx3 (offline)

Runs in a dedicated daemon thread.
All state changes are pushed to voice_event_queue as typed dicts:
  {"type": "wake_word"}
  {"type": "transcript", "text": "..."}
  {"type": "state", "state": "idle" | "listening" | "speaking"}
  {"type": "error", "message": "..."}
"""

from __future__ import annotations

import io
import logging
import queue
import struct
import threading
import time
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

# ── Optional heavy imports — guarded so the app boots even if unavailable ────
try:
    import pvporcupine  # type: ignore
    PORCUPINE_AVAILABLE = True
except ImportError:
    PORCUPINE_AVAILABLE = False
    log.warning("pvporcupine not installed — keyword fallback will be used")

try:
    import pyaudio  # type: ignore
    PYAUDIO_AVAILABLE = True
except ImportError:
    PYAUDIO_AVAILABLE = False
    log.warning("pyaudio not installed — microphone input unavailable")

try:
    import speech_recognition as sr  # type: ignore
    SR_AVAILABLE = True
except ImportError:
    SR_AVAILABLE = False
    log.warning("speech_recognition not installed")

try:
    from faster_whisper import WhisperModel  # type: ignore
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False
    log.warning("faster-whisper not installed — falling back to Google STT")

try:
    import pyttsx3  # type: ignore
    PYTTSX3_AVAILABLE = True
except ImportError:
    PYTTSX3_AVAILABLE = False
    log.warning("pyttsx3 not installed — TTS unavailable")


# ────────────────────────────────────────────────────────────────────────────

class VoiceEngine:
    """
    Long-running voice pipeline.  Call ``run()`` in a daemon thread.
    Use ``speak(text)`` from any thread — it's thread-safe.
    Use ``push_to_talk()`` to trigger a one-shot listen cycle.
    """

    # Supported wake-word phrases (keyword-fallback list for when pvporcupine
    # is not available — we simply watch the transcript for these strings)
    KEYWORD_FALLBACKS = ("hey jarvis", "ok jarvis", "jarvis")

    def __init__(
        self,
        config: dict,
        voice_event_queue: queue.Queue,
        stop_event: threading.Event,
    ) -> None:
        """
        Args:
            config: Full config.yaml dict.
            voice_event_queue: Queue shared with the GUI for state events.
            stop_event: Signals the thread to exit.
        """
        self.config = config
        self.q = voice_event_queue
        self.stop_event = stop_event

        vcfg = config.get("voice", {})
        self.stt_engine: str = vcfg.get("stt_engine", "google")  # google | whisper
        self.wake_word_enabled: bool = vcfg.get("wake_word_enabled", True)
        self.whisper_model_size: str = vcfg.get("whisper_model", "base")
        self.tts_rate: int = vcfg.get("tts_rate", 175)
        self.tts_voice_gender: str = vcfg.get("tts_voice_gender", "male")
        self.porcupine_access_key: str = vcfg.get("porcupine_access_key", "")

        # Internal flags
        self._push_to_talk = threading.Event()
        self._speak_lock = threading.Lock()

        # Lazy-initialised objects
        self._porcupine: Any = None
        self._whisper: Any = None
        self._tts_engine: Any = None
        self._py_audio: Any = None
        self._sr_recogniser: Any = None

        self._init_tts()
        self._init_stt()

    # ── Initialisation helpers ───────────────────────────────────────────────

    def _init_tts(self) -> None:
        """Initialise pyttsx3 TTS engine with config settings."""
        if not PYTTSX3_AVAILABLE:
            log.error("pyttsx3 unavailable — TTS disabled")
            return
        try:
            self._tts_engine = pyttsx3.init()
            self._tts_engine.setProperty("rate", self.tts_rate)
            # Select voice by gender preference
            voices = self._tts_engine.getProperty("voices")
            chosen = None
            for v in voices:
                name_lower = v.name.lower()
                if self.tts_voice_gender == "female" and "zira" in name_lower:
                    chosen = v.id
                    break
                if self.tts_voice_gender == "male" and "david" in name_lower:
                    chosen = v.id
                    break
            if chosen:
                self._tts_engine.setProperty("voice", chosen)
            log.info("TTS engine initialised (rate=%d, gender=%s)", self.tts_rate, self.tts_voice_gender)
        except Exception as exc:
            log.error("TTS init failed: %s", exc)

    def _init_stt(self) -> None:
        """Initialise the configured STT back-end."""
        if self.stt_engine == "whisper" and WHISPER_AVAILABLE:
            try:
                self._whisper = WhisperModel(
                    self.whisper_model_size, device="cpu", compute_type="int8"
                )
                log.info("Whisper STT ready (model=%s)", self.whisper_model_size)
            except Exception as exc:
                log.error("Whisper init failed: %s — falling back to Google STT", exc)
                self.stt_engine = "google"

        if self.stt_engine == "google" and SR_AVAILABLE:
            self._sr_recogniser = sr.Recognizer()
            self._sr_recogniser.pause_threshold = 0.8
            log.info("Google/SpeechRecognition STT ready")

    def _init_porcupine(self) -> bool:
        """
        Attempt to initialise pvporcupine wake-word engine.

        Returns:
            True if successfully initialised, False otherwise.
        """
        if not PORCUPINE_AVAILABLE or not self.porcupine_access_key:
            log.info("Porcupine disabled — using transcript-based wake word detection")
            return False
        try:
            self._porcupine = pvporcupine.create(
                access_key=self.porcupine_access_key,
                keywords=["jarvis"],
            )
            log.info("Porcupine wake-word engine ready")
            return True
        except Exception as exc:
            log.error("Porcupine init failed: %s", exc)
            return False

    # ── Main loop ────────────────────────────────────────────────────────────

    def run(self) -> None:
        """
        Main voice pipeline loop.
        Runs until stop_event is set.
        In wake-word mode: wait → wake → listen → emit transcript.
        In push-to-talk mode: wait for signal → listen → emit transcript.
        """
        log.info("VoiceEngine loop starting")
        self._emit_state("idle")

        use_porcupine = self._init_porcupine()

        while not self.stop_event.is_set():
            try:
                if self._push_to_talk.is_set():
                    self._push_to_talk.clear()
                    self._listen_and_transcribe(source="push_to_talk")
                elif self.wake_word_enabled:
                    if use_porcupine:
                        self._porcupine_loop()
                    else:
                        self._keyword_fallback_loop()
                else:
                    # Continuous listening mode (no wake word)
                    self._listen_and_transcribe(source="continuous")
            except Exception as exc:  # noqa: BLE001
                log.error("VoiceEngine loop error: %s", exc, exc_info=True)
                self._emit_error(str(exc))
                time.sleep(1)  # Brief pause before retrying

        log.info("VoiceEngine loop exited")
        self._cleanup()

    # ── Wake-word detection paths ────────────────────────────────────────────

    def _porcupine_loop(self) -> None:
        """
        Use pvporcupine to listen for the hardware-accelerated wake word.
        Blocks until wake word is detected or stop_event fires.
        """
        if not PYAUDIO_AVAILABLE:
            time.sleep(0.5)
            return

        pa = pyaudio.PyAudio()
        stream = pa.open(
            rate=self._porcupine.sample_rate,
            channels=1,
            format=pyaudio.paInt16,
            input=True,
            frames_per_buffer=self._porcupine.frame_length,
        )
        log.debug("Porcupine stream open — listening for wake word")
        try:
            while not self.stop_event.is_set() and not self._push_to_talk.is_set():
                pcm = stream.read(self._porcupine.frame_length, exception_on_overflow=False)
                pcm_unpacked = struct.unpack_from("h" * self._porcupine.frame_length, pcm)
                idx = self._porcupine.process(pcm_unpacked)
                if idx >= 0:
                    log.info("Wake word detected via Porcupine")
                    self._emit("wake_word", {})
                    stream.stop_stream()
                    stream.close()
                    pa.terminate()
                    self._listen_and_transcribe(source="wake_word")
                    return
        finally:
            try:
                stream.stop_stream()
                stream.close()
                pa.terminate()
            except Exception:
                pass

    def _keyword_fallback_loop(self) -> None:
        """
        Keyword-fallback wake word: transcribe ambient audio with a short
        timeout and check if the transcript contains a wake-word phrase.
        """
        if not SR_AVAILABLE or not PYAUDIO_AVAILABLE:
            time.sleep(0.5)
            return

        with sr.Microphone() as source:
            self._sr_recogniser.adjust_for_ambient_noise(source, duration=0.3)
            try:
                audio = self._sr_recogniser.listen(source, timeout=5, phrase_time_limit=4)
                text = self._transcribe_audio(audio).lower().strip()
                log.debug("Ambient transcript: %s", text)
                for kw in self.KEYWORD_FALLBACKS:
                    if kw in text:
                        log.info("Wake word detected in transcript: '%s'", kw)
                        self._emit("wake_word", {})
                        # Strip the wake phrase before routing
                        command_text = text.replace(kw, "").strip()
                        if command_text:
                            self._emit("transcript", {"text": command_text})
                        else:
                            self._listen_and_transcribe(source="wake_word")
                        return
            except sr.WaitTimeoutError:
                pass  # Normal — nobody spoke
            except sr.UnknownValueError:
                pass  # Could not understand audio — fine
            except Exception as exc:
                log.debug("Keyword fallback error: %s", exc)

    # ── Active listening ─────────────────────────────────────────────────────

    def _listen_and_transcribe(self, source: str = "push_to_talk") -> None:
        """
        Capture a command utterance and push the transcript to the queue.

        Args:
            source: Human-readable label for logging ("wake_word", "push_to_talk", etc.)
        """
        if not SR_AVAILABLE or not PYAUDIO_AVAILABLE:
            log.warning("Cannot listen — SR or PyAudio unavailable")
            return

        self._emit_state("listening")
        log.info("Listening for command [%s] …", source)

        try:
            with sr.Microphone() as mic:
                self._sr_recogniser.adjust_for_ambient_noise(mic, duration=0.2)
                audio = self._sr_recogniser.listen(
                    mic,
                    timeout=self.config.get("voice", {}).get("listen_timeout", 8),
                    phrase_time_limit=self.config.get("voice", {}).get("phrase_time_limit", 12),
                )

            text = self._transcribe_audio(audio).strip()
            if text:
                log.info("Transcript [%s]: %s", source, text)
                self._emit("transcript", {"text": text})
            else:
                log.info("Empty transcript — ignoring")
        except sr.WaitTimeoutError:
            log.info("Listen timeout — no speech detected")
            self._emit_state("idle")
        except sr.UnknownValueError:
            log.info("Could not understand audio")
            self._emit_state("idle")
        except Exception as exc:
            log.error("Listen error: %s", exc)
            self._emit_error(str(exc))
        finally:
            self._emit_state("idle")

    def _transcribe_audio(self, audio: Any) -> str:
        """
        Route audio through the configured STT back-end.

        Args:
            audio: SpeechRecognition AudioData object.

        Returns:
            Transcribed text string (may be empty on failure).
        """
        if self.stt_engine == "whisper" and self._whisper:
            # Convert AudioData → raw WAV bytes → BytesIO for faster-whisper
            wav_bytes = audio.get_wav_data()
            segments, _ = self._whisper.transcribe(
                io.BytesIO(wav_bytes), beam_size=1, language="en"
            )
            return " ".join(seg.text for seg in segments)

        # Default: Google Speech Recognition (requires internet)
        try:
            return self._sr_recogniser.recognize_google(audio)
        except sr.RequestError as exc:
            log.error("Google STT API error: %s", exc)
            return ""

    # ── TTS — thread-safe speak ──────────────────────────────────────────────

    def speak(self, text: str) -> None:
        """
        Speak *text* aloud via pyttsx3.
        Thread-safe — uses an internal lock so simultaneous speak() calls
        are serialised rather than corrupting the TTS engine state.

        Args:
            text: The string to synthesise and play.
        """
        if not self._tts_engine:
            log.warning("TTS engine not available — cannot speak: %s", text)
            return

        def _do_speak() -> None:
            with self._speak_lock:
                self._emit_state("speaking")
                try:
                    self._tts_engine.say(text)
                    self._tts_engine.runAndWait()
                except Exception as exc:
                    log.error("TTS error: %s", exc)
                finally:
                    self._emit_state("idle")

        # Run TTS in a short-lived thread so the caller doesn't block
        t = threading.Thread(target=_do_speak, daemon=True)
        t.start()

    # ── Push-to-talk trigger ─────────────────────────────────────────────────

    def push_to_talk(self) -> None:
        """
        Signal the voice loop to perform one listen-transcribe cycle
        immediately, bypassing wake-word detection.
        Thread-safe (sets an Event).
        """
        log.info("Push-to-talk triggered")
        self._push_to_talk.set()

    # ── Event helpers ────────────────────────────────────────────────────────

    def _emit(self, event_type: str, payload: dict) -> None:
        """Put an event dict onto the shared GUI queue (non-blocking)."""
        try:
            self.q.put_nowait({"type": event_type, **payload})
        except queue.Full:
            log.warning("voice_event_queue full — dropping event '%s'", event_type)

    def _emit_state(self, state: str) -> None:
        self._emit("state", {"state": state})

    def _emit_error(self, message: str) -> None:
        self._emit("error", {"message": message})

    # ── Cleanup ──────────────────────────────────────────────────────────────

    def _cleanup(self) -> None:
        """Release hardware resources on shutdown."""
        if self._porcupine:
            try:
                self._porcupine.delete()
            except Exception:
                pass
        if self._py_audio:
            try:
                self._py_audio.terminate()
            except Exception:
                pass
        log.info("VoiceEngine cleaned up")
