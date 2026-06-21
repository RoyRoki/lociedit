#!/bin/bash
# ── CineFlow — double-click launcher (no terminal) ───────────────────────────
# Place this file anywhere. macOS will run it directly.
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
source venv/bin/activate
exec python desktop.py
