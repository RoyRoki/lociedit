#!/bin/bash
# ── Build LociEdit.app ────────────────────────────────────────────────────────
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

echo ""
echo "  🎬  Building LociEdit.app"
echo "  ──────────────────────────────────────────"

source venv/bin/activate

# Install platformdirs (needed by desktop.py inside bundle)
pip install -q platformdirs

echo "  Running PyInstaller..."
pyinstaller LociEdit.spec --noconfirm --clean

echo ""
echo "  ✅  Done!"
echo "  App → dist/LociEdit.app"
echo ""
echo "  To install: drag 'dist/LociEdit.app' to your Applications folder."
echo ""
