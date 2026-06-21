#!/bin/bash
cd "$(dirname "$0")"
source venv/bin/activate
echo ""
echo "  🎬  LociEdit"
echo "  ──────────────────────────────"
echo "  Open: http://localhost:8000"
echo ""
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
