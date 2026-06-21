# 🎬 LociEdit — Local AI Video Editing

**Free. Open Source. No Cloud. No Subscription.**

LociEdit is a full end-to-end AI video editing suite that runs entirely on your machine. No data leaves your computer. No accounts. No internet required after setup.

> Built for creators who want the power of AI editing tools without giving up their privacy or paying monthly fees.

---

## ✨ Features

### Subtitles & Captions
- 🎙️ **AI Transcription** — Whisper-powered, runs 100% locally (medium model, ~word-level accuracy)
- 🎨 **9 Trending Templates** — Hormozi word-highlight, MrBeast, Gradient Pill, Pop Bounce, Karaoke, Neon, Cinematic, Classic, Minimal
- 🔤 **Full Typography Control** — Font family, size, transform, position, outline thickness, max lines
- 📱 **4 Video Ratios** — 16:9 YouTube, 9:16 TikTok/Reels, 1:1 Square, 4:5 Instagram
- 📂 **SRT History** — Reuse past subtitles with new styles, no re-transcription needed
- 📦 **3 Export Formats** — MP4 burned-in, WebM transparent overlay, ProRes MOV (Final Cut / Premiere)

### Coming Soon
- ✂️ Auto-cut silence / filler words
- 🎵 AI background music matching
- 🎨 Color grading & LUT presets
- 🔊 Voice enhancement & noise removal
- 📝 Transcript-based editing
- 🤖 AI voiceover (TTS)
- 🎯 Auto chapter & highlight detection
- 🖼️ B-roll suggestions

---

## 🖥️ Desktop App (macOS)

LociEdit runs as a native macOS desktop application — no browser, no terminal, no cloud.

### Download
→ [Download LociEdit for macOS (Apple Silicon)](https://github.com/RoyRoki/lociedit/releases/latest)

### Requirements
- macOS 13 Ventura or later
- FFmpeg installed: `brew install ffmpeg`
- 4 GB RAM minimum (8 GB recommended for Whisper)

---

## 🛠️ Run from Source

```bash
# 1. Clone
git clone https://github.com/RoyRoki/lociedit.git
cd lociedit

# 2. Create virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Install FFmpeg (macOS)
brew install ffmpeg

# 5. Run as desktop app
python desktop.py

# OR run in browser (dev mode)
./start.sh
# Open http://localhost:8000
```

---

## 📦 Build the .app Bundle

```bash
./build_app.sh
# Output: dist/LociEdit.app
# Drag to /Applications to install
```

---

## 🏗️ Architecture

```
lociedit/
├── main.py          # FastAPI backend — transcription, rendering, history API
├── desktop.py       # PyWebView launcher — wraps the web UI in a native window
├── static/
│   └── index.html   # Full UI — 4-step wizard, template cards, typography controls
├── fonts/           # Bundled fonts (Montserrat Black, Montserrat Bold)
├── uploads/         # Temporary video uploads (local only)
├── outputs/         # Rendered outputs (local only)
└── history.json     # Local SRT history (no cloud sync)
```

**Tech Stack:**
| Layer | Technology |
|---|---|
| AI Transcription | OpenAI Whisper (local, offline) |
| Backend API | Python FastAPI + Uvicorn |
| Subtitle Rendering | Pillow (PIL) — pixel-accurate PNG frames |
| Video Processing | FFmpeg (overlay, encode, probe) |
| Desktop Window | PyWebView (WKWebView on macOS) |
| Frontend | Vanilla HTML/CSS/JS — zero framework, zero build step |
| App Bundle | PyInstaller |

---

## 🤝 Contributing

We welcome all contributions! See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

**Good first issues:**
- Add new subtitle templates
- Add Windows / Linux support
- Improve word-timestamp accuracy
- Add silence detection / auto-cut feature
- Create onboarding tutorial

---

## 📋 Roadmap

See [GitHub Projects](https://github.com/RoyRoki/lociedit/projects) for the full roadmap.

---

## 📄 License

MIT License — free to use, modify, and distribute. See [LICENSE](LICENSE).

---

## 👨‍💻 Author

**Roki Roy** — [@RoyRoki](https://github.com/RoyRoki)  
rokiroydev@gmail.com

---

<p align="center">
  <strong>LociEdit — Edit smarter. Stay local. Stay free.</strong>
</p>
