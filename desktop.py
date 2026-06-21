"""
CineFlow — Desktop launcher
Starts the FastAPI server on a free port, then opens a native macOS window.
"""
import os
import sys
import socket
import threading
import time
import urllib.request
from pathlib import Path

# ── resolve base directory (works both normally and inside PyInstaller bundle) ─
if getattr(sys, "frozen", False):
    # Running from a PyInstaller .app bundle
    BUNDLE = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    # User data lives in ~/Library/Application Support so it survives app updates
    import platformdirs  # type: ignore
    DATA = Path(platformdirs.user_data_dir("CineFlow", "CineFlow"))
else:
    BUNDLE = Path(__file__).resolve().parent
    DATA   = BUNDLE

# The server code always boots from DATA (so uploads/outputs land there)
os.chdir(BUNDLE)
sys.path.insert(0, str(BUNDLE))

# Override the paths main.py uses BEFORE importing it
os.environ["CINEFLOW_DATA"] = str(DATA)
DATA.mkdir(parents=True, exist_ok=True)
(DATA / "uploads").mkdir(exist_ok=True)
(DATA / "outputs").mkdir(exist_ok=True)


# ── helpers ─────────────────────────────────────────────────────────────────────

def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_server(url: str, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url + "/api/history", timeout=1)
            return True
        except Exception:
            time.sleep(0.25)
    return False


def run_server(port: int):
    import uvicorn
    from main import app  # noqa: F401 — imported here so paths are set first
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="error")


# ── main ─────────────────────────────────────────────────────────────────────────

def main():
    port = free_port()
    url  = f"http://127.0.0.1:{port}"

    # Start FastAPI server in a background daemon thread
    threading.Thread(target=run_server, args=(port,), daemon=True).start()

    # Block until server responds (shows a native loading state)
    if not wait_for_server(url):
        import webview  # noqa: F401
        webview.create_window("CineFlow — Error",
                              html="<h2 style='font-family:sans-serif;color:red;"
                                   "padding:40px'>Server failed to start.</h2>",
                              width=480, height=200)
        webview.start()
        sys.exit(1)

    import webview

    # macOS: disable the default pywebview HTTP server (we have our own)
    window = webview.create_window(
        title   = "🎬 CineFlow — Local AI Editor",
        url     = url,
        width   = 1280,
        height  = 840,
        min_size= (960, 640),
        resizable = True,
        text_select = True,
        background_color = "#07070e",
    )

    webview.start(
        debug        = False,
        http_server  = False,
        # On macOS, gui="cocoa" uses the system WebKit (WKWebView) — fast & native
    )


if __name__ == "__main__":
    main()
