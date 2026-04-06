# ⚡ JARVIS — AI Voice Automation Agent

> A fully offline-capable, futuristic AI desktop assistant with voice control,
> task automation, and an Iron-Man-inspired HUD interface.

---

## ✨ Features

| Category | Capabilities |
|---|---|
| 🎤 Voice Engine | Wake-word detection, Google STT / Whisper offline, pyttsx3 TTS |
| 🧠 Brain | Regex intent router + optional Ollama LLM fallback |
| 🖥️ System | Shutdown, restart, sleep, kill process, CPU/RAM/disk stats |
| 📂 Files | Open, move, copy, delete, rename files & folders, archive |
| 🌐 Browser | Google/YouTube search, open URLs, weather |
| 🎵 Media | Volume, mute, screenshot, play/pause, next/prev track |
| 📱 Apps | Launch/close 30+ common applications |
| ⏰ Schedule | Reminders, countdown timers, clock alarms with TTS alerts |
| 💾 Memory | Persistent conversation history + user preferences (JSON) |
| 🎨 GUI | Dark-mode 3-panel HUD with animated orb, waveform, live stats |

---

## 🚀 Quick Start

### 1. Prerequisites

- **Python 3.10+** — [Download](https://www.python.org/downloads/)
- **Git** (optional)
- **Windows** (primary target; macOS/Linux supported with reduced functionality)

### 2. Install Dependencies

```bash
cd jarvis
pip install -r requirements.txt
```

> **Note on PyAudio (Windows):** If `pip install pyaudio` fails, install the wheel directly:
> ```bash
> pip install pipwin
> pipwin install pyaudio
> ```

> **Note on PyAudio (Linux/macOS):**
> ```bash
> sudo apt-get install portaudio19-dev   # Debian/Ubuntu
> brew install portaudio                  # macOS
> pip install pyaudio
> ```

### 3. Configure

Edit `config.yaml` to set your preferences:

```yaml
voice:
  stt_engine: google   # or "whisper" for offline
  wake_word_enabled: true
  tts_rate: 175
  tts_voice_gender: male
```

### 4. Run

```bash
python main.py
```

---

## 🔑 Wake Word Setup

### Option A — Transcript-Based (Default, No Key Required)
JARVIS listens continuously and detects the phrase **"Hey Jarvis"** in the transcribed text.
Works out-of-the-box but requires an internet connection for Google STT.

### Option B — Porcupine (Offline Hardware-Accelerated)

1. Create a free account at [picovoice.ai](https://picovoice.ai/)
2. Copy your **Access Key** from the Picovoice Console
3. Uncomment `pvporcupine` in `requirements.txt` and run `pip install pvporcupine`
4. Add your key to `config.yaml`:
   ```yaml
   voice:
     porcupine_access_key: "YOUR_KEY_HERE"
   ```

### Option C — Fully Offline with Whisper STT

1. Uncomment `faster-whisper` in `requirements.txt`
2. Install: `pip install faster-whisper`
3. Set in `config.yaml`:
   ```yaml
   voice:
     stt_engine: whisper
     whisper_model: base   # or tiny/small/medium
   ```

---

## 🤖 Optional: Local LLM (Ollama)

For handling complex or ambiguous commands that don't match preset intents:

1. [Install Ollama](https://ollama.ai/)
2. Pull a model: `ollama pull llama3`
3. Enable in `config.yaml`:
   ```yaml
   brain:
     llm_enabled: true
     ollama_model: llama3
   ```

---

## ⌨️ Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+Space` | Push-to-talk (one-shot listen) |
| `Enter` (text field) | Submit typed command |

---

## 📋 Voice Command Reference

| Command | Category | Example |
|---|---|---|
| `Hey Jarvis, open Chrome` | Apps | Launch Google Chrome |
| `Hey Jarvis, close Spotify` | Apps | Kill Spotify process |
| `Hey Jarvis, search YouTube for lo-fi beats` | Browser | YouTube search |
| `Hey Jarvis, open GitHub` | Browser | Open github.com |
| `Hey Jarvis, weather in London` | Browser | Open weather page |
| `Hey Jarvis, what's the CPU usage` | System | CPU stats |
| `Hey Jarvis, how much RAM am I using` | System | RAM stats |
| `Hey Jarvis, disk usage` | System | Disk stats |
| `Hey Jarvis, list running processes` | System | Top processes |
| `Hey Jarvis, shutdown in 5 minutes` | System | Schedule shutdown |
| `Hey Jarvis, restart` | System | Restart computer |
| `Hey Jarvis, sleep` | System | Sleep/hibernate |
| `Hey Jarvis, kill process notepad` | System | Kill a process |
| `Hey Jarvis, take a screenshot` | Media | Save screenshot to Pictures |
| `Hey Jarvis, mute the volume` | Media | Mute system audio |
| `Hey Jarvis, unmute` | Media | Unmute system audio |
| `Hey Jarvis, set volume to 50` | Media | Set volume % |
| `Hey Jarvis, volume up` | Media | Increase by 10% |
| `Hey Jarvis, play` | Media | Play/pause media |
| `Hey Jarvis, set a reminder in 10 minutes to drink water` | Schedule | Timed reminder |
| `Hey Jarvis, set a timer for 25 minutes` | Schedule | Countdown timer |
| `Hey Jarvis, set alarm for 7:30 AM` | Schedule | Clock alarm |
| `Hey Jarvis, open file report.pdf` | Files | Open with default app |
| `Hey Jarvis, move all files in Downloads to Archive` | Files | Archive downloads |
| `Hey Jarvis, create folder Projects` | Files | New desktop folder |
| `Hey Jarvis, list files in Documents` | Files | Directory listing |

---

## 🗂️ Project Structure

```
jarvis/
├── main.py              ← Entry point
├── config.yaml          ← All settings
├── requirements.txt
├── README.md
├── core/
│   ├── voice.py         ← STT + TTS engine
│   ├── brain.py         ← Intent parser + command router
│   ├── memory.py        ← Conversation history + preferences
│   └── tasks/
│       ├── system.py    ← CPU/RAM/shutdown/kill
│       ├── files.py     ← File operations
│       ├── browser.py   ← Web search + URLs
│       ├── media.py     ← Volume + screenshots
│       ├── apps.py      ← Launch/close apps
│       └── schedule.py  ← Timers + reminders
├── gui/
│   ├── app.py           ← Main CustomTkinter window
│   ├── widgets.py       ← Conversation log, stats panel, toast
│   └── animations.py    ← Orb + waveform animations
├── data/                ← (auto-created) history.jsonl, prefs.json
└── logs/                ← (auto-created) jarvis.log
```

---

## 🔧 Troubleshooting

| Issue | Fix |
|---|---|
| `No module named 'customtkinter'` | `pip install customtkinter` |
| `PyAudio install fails` | Use `pipwin install pyaudio` on Windows |
| `pyttsx3 no voice` | Ensure Windows TTS voices are installed (Settings → Time & Language → Speech) |
| `pvporcupine InvalidArgumentError` | Check your Porcupine access key in config.yaml |
| `Microphone not detected` | Check default recording device in Windows Sound settings |
| `LLM not responding` | Ensure Ollama is running: `ollama serve` |
| CPU usage shown as 0% | Run JARVIS for a few seconds — psutil needs an interval to measure |

---

## 📄 License

MIT — free for personal and commercial use.

---

> *"Sometimes you gotta run before you can walk."* — Tony Stark
