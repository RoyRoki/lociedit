# Contributing to CineFlow

Thank you for your interest in contributing to CineFlow! This document explains how to get involved.

---

## 🏁 Getting Started

### 1. Fork & Clone
```bash
# Fork via GitHub UI, then:
git clone https://github.com/YOUR_USERNAME/cineflow.git
cd cineflow
```

### 2. Set Up Dev Environment
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
brew install ffmpeg   # macOS
```

### 3. Run in Dev Mode
```bash
# Web mode (auto-reload on file changes)
uvicorn main:app --reload --port 8000
# Open http://localhost:8000

# Desktop mode
python desktop.py
```

---

## 📁 Project Structure

```
cineflow/
├── main.py          # Backend: FastAPI routes, Whisper transcription, Pillow rendering
│   ├── /api/transcribe    # POST — upload video → get SRT + word timestamps
│   ├── /api/render        # POST — SRT + style params → rendered video
│   ├── /api/history       # GET/DELETE — local SRT session history
│   └── /api/download/:f   # GET — download rendered file
│
├── desktop.py       # Desktop launcher: starts server, opens PyWebView window
├── static/
│   └── index.html   # Full frontend: 4-step wizard, all UI controls
├── fonts/           # Bundled font files (.ttf)
├── CineFlow.spec    # PyInstaller build config
└── build_app.sh     # One-command .app builder
```

---

## 🧩 How to Add a New Subtitle Template

1. **Backend** (`main.py`):
   - Add font key to `TEMPLATE_FONT` dict
   - Add font size to the dict in `render_frame()`
   - Add rendering logic in the `for ln, lw, lh in zip(...)` block
   - Add default colors to `TPL_DEFAULTS` in the frontend

2. **Frontend** (`static/index.html`):
   - Add a `.tpl-card` div in the template grid with a CSS preview
   - Add an entry to `TPL_DEFAULTS` JS object (text, outline, bg, hl colors)
   - Add to `NEEDS_HL` set if it uses word highlighting

3. **Test** it: run `python desktop.py`, upload a video, pick your template, export.

---

## 🧩 How to Add a New AI Feature

CineFlow is designed to be modular. Each AI feature follows this pattern:

1. Add a new FastAPI route in `main.py` (or a new file for larger features)
2. The route processes the video/audio locally (no network calls)
3. Return results to the frontend via JSON
4. Add UI controls in `static/index.html` (new step or panel)

**AI libraries already available in the venv:**
- `whisper` — speech-to-text
- `torch` — PyTorch (for any ML models)
- `PIL` — image processing
- `ffmpeg` subprocess — video/audio processing

---

## 🐛 Reporting Bugs

Use the GitHub Issues template. Include:
- macOS version
- Steps to reproduce
- Expected vs actual behavior
- Any error output from the terminal

---

## ✅ Pull Request Checklist

- [ ] Code runs without errors (`python -c "import main"`)
- [ ] No new dependencies without updating `requirements.txt`
- [ ] UI changes tested in desktop app + browser
- [ ] PR description explains what changed and why
- [ ] Sensitive data (API keys, personal files) not committed

---

## 💬 Community

- GitHub Discussions: [Ask questions, share ideas](https://github.com/RoyRoki/cineflow/discussions)
- Issues: [Bug reports & feature requests](https://github.com/RoyRoki/cineflow/issues)

---

## 📄 License

By contributing, you agree your contributions are licensed under the MIT License.
