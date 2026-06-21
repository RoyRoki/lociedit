#!/bin/bash
# ── Build CineFlow.app ────────────────────────────────────────────────────────
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

echo ""
echo "  🎬  Building CineFlow.app"
echo "  ──────────────────────────────────────────"

source venv/bin/activate

# Install platformdirs (needed by desktop.py inside bundle)
pip install -q platformdirs

echo "  Running PyInstaller..."
pyinstaller CineFlow.spec --noconfirm --clean

echo ""
echo "  ✅  Done!"
echo "  App → dist/CineFlow.app"
echo ""
echo "  To install: drag 'dist/CineFlow.app' to your Applications folder."
echo ""
