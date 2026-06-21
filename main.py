"""
CineFlow — AI subtitle generator with trending social-media templates.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

import whisper
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="CineFlow")

# When running as a .app bundle, desktop.py sets CINEFLOW_DATA to a
# user-writable directory; otherwise use the project folder.
_bundle = Path(os.environ.get("CINEFLOW_DATA", Path(__file__).parent))
BASE         = Path(__file__).parent   # code / assets live here
UPLOAD_DIR   = _bundle / "uploads"
OUTPUT_DIR   = _bundle / "outputs"
STATIC_DIR   = BASE    / "static"
FONT_DIR     = BASE    / "fonts"
HISTORY_FILE = _bundle / "history.json"
MAX_HISTORY  = 30

for d in [UPLOAD_DIR, OUTPUT_DIR, STATIC_DIR]:
    d.mkdir(exist_ok=True)

_model = None
def get_model():
    global _model
    if _model is None:
        _model = whisper.load_model("medium")
    return _model


# ── fonts ─────────────────────────────────────────────────────────────────────

SYS = Path("/System/Library/Fonts/Supplemental")
FONTS = {
    "montserrat-black": FONT_DIR / "Montserrat-Black.ttf",
    "montserrat-bold":  FONT_DIR / "Montserrat-Bold.ttf",
    "impact":           SYS / "Impact.ttf",
    "arial-black":      SYS / "Arial Black.ttf",
    "arial-bold":       SYS / "Arial Bold.ttf",
    "arial":            SYS / "Arial.ttf",
}

TEMPLATE_FONT = {
    "hormozi":   "montserrat-black",
    "mrbeast":   "impact",
    "gradient":  "montserrat-bold",
    "pop":       "montserrat-black",
    "neon":      "impact",
    "classic":   "arial-bold",
    "cinematic": "montserrat-bold",
    "minimal":   "arial",
    "karaoke":   "montserrat-black",
}

def get_font(template: str, size: int, font_override: str = ""):
    from PIL import ImageFont
    key  = font_override if font_override and font_override in FONTS else TEMPLATE_FONT.get(template, "arial-bold")
    path = FONTS.get(key, SYS / "Arial Bold.ttf")
    try:
        return ImageFont.truetype(str(path), size)
    except Exception:
        return ImageFont.load_default()


# ── colour helpers ────────────────────────────────────────────────────────────

def hex_rgba(hex_color: str, alpha: int = 255) -> tuple:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


# ── text wrapping ─────────────────────────────────────────────────────────────

def wrap_text(text: str, font, max_px: int, draw, max_lines: int = 2) -> list:
    """Wrap text so no line exceeds max_px. Hard-caps at max_lines lines."""
    result = []
    for paragraph in text.replace(r"\N", "\n").split("\n"):
        if len(result) >= max_lines:
            break
        words = paragraph.split()
        if not words:
            continue
        line = words[0]
        for word in words[1:]:
            if len(result) >= max_lines:
                break
            test = line + " " + word
            bb = draw.textbbox((0, 0), test, font=font)
            if bb[2] - bb[0] <= max_px:
                line = test
            else:
                result.append(line)
                line = word
                if len(result) >= max_lines:
                    break
        if len(result) < max_lines:
            result.append(line)
    return (result or [""])[:max_lines]


def _measure_font(template: str, w: int, h: int,
                  font_family: str = "", font_size_scale: float = 1.0):
    """Return (font, max_px) for use in split_long_events."""
    base = {
        "hormozi": int(h*0.060), "mrbeast": int(h*0.072), "gradient": int(h*0.054),
        "pop": int(h*0.060), "neon": int(h*0.058), "classic": int(h*0.052),
        "cinematic": int(h*0.046), "minimal": int(h*0.034), "karaoke": int(h*0.060),
    }.get(template, int(h*0.052))
    size = max(12, int(base * font_size_scale))
    return get_font(template, size, font_override=font_family), int(w * 0.82)


def split_long_events(events: list, w: int, h: int, template: str,
                      font_family: str = "", font_size_scale: float = 1.0,
                      max_lines: int = 2) -> list:
    """
    Split SRT events pixel-accurately so each chunk fits within max_lines.
    Uses PIL font measurement — no character-count heuristics.
    """
    from PIL import Image, ImageDraw
    font, max_px = _measure_font(template, w, h, font_family, font_size_scale)
    img  = Image.new("RGBA", (1, 1))
    draw = ImageDraw.Draw(img)

    def words_for_chunk(words: list) -> list:
        """Return the max prefix of words that fits in max_lines."""
        chunk: list[str] = []
        lines_used = 0
        cur_line_words: list[str] = []
        cur_w = 0
        for word in words:
            bb  = draw.textbbox((0, 0), word, font=font)
            ww  = bb[2] - bb[0]
            sep = draw.textbbox((0, 0), " ", font=font)[2] if cur_line_words else 0
            if cur_w + sep + ww <= max_px:
                cur_line_words.append(word)
                cur_w += sep + ww
            else:
                lines_used += 1
                if lines_used >= max_lines:
                    break
                chunk.extend(cur_line_words)
                cur_line_words = [word]
                cur_w = ww
        if lines_used < max_lines:
            chunk.extend(cur_line_words)
        return chunk if chunk else [words[0]]   # always take at least one word

    result = []
    for start_ms, end_ms, text in events:
        all_words = text.split()
        # Check if it already fits
        test_lines = wrap_text(text, font, max_px, draw, max_lines=max_lines)
        # wrap_text hard-caps; we need to know if any words were dropped
        covered = " ".join(w for ln in test_lines for w in ln.split())
        if covered.lower() == text.lower() or len(all_words) <= max_lines * 4:
            # Quick check: re-wrap without cap to see actual line count
            from PIL import Image as _I, ImageDraw as _D
            _img = _I.new("RGBA", (1, 1)); _d = _D.ImageDraw(_img)
            full_lines = wrap_text(text, font, max_px, _d, max_lines=999)
            if len(full_lines) <= max_lines:
                result.append((start_ms, end_ms, text))
                continue

        # Split into pixel-accurate chunks
        remaining = list(all_words)
        chunks: list[list[str]] = []
        while remaining:
            chunk = words_for_chunk(remaining)
            chunks.append(chunk)
            remaining = remaining[len(chunk):]
            if len(chunks) > 50:   # safety
                break

        dur = end_ms - start_ms
        total_w = sum(len(c) for c in chunks)
        t = start_ms
        for i, chunk in enumerate(chunks):
            chunk_text = " ".join(chunk)
            chunk_end  = end_ms if i == len(chunks) - 1 else t + int(dur * len(chunk) / max(total_w, 1))
            result.append((t, chunk_end, chunk_text))
            t = chunk_end

    return result


# ── gradient helper ───────────────────────────────────────────────────────────

def draw_gradient_rect(draw, x1, y1, x2, y2, c1: tuple, c2: tuple,
                       radius: int = 16, direction: str = "h"):
    """Draw a rounded-rect with a linear gradient c1→c2."""
    from PIL import Image, ImageDraw
    w = x2 - x1
    h = y2 - y1
    if w <= 0 or h <= 0:
        return
    steps = w if direction == "h" else h
    for i in range(steps):
        t = i / max(steps - 1, 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        a = int(c1[3] + (c2[3] - c1[3]) * t)
        if direction == "h":
            draw.line([(x1 + i, y1), (x1 + i, y2)], fill=(r, g, b, a))
        else:
            draw.line([(x1, y1 + i), (x2, y1 + i)], fill=(r, g, b, a))
    # Round corners by masking
    # (simple pill: draw four corner-covering rects in transparent then re-draw rounded)


def draw_rounded_rect(img, x1, y1, x2, y2, radius: int, fill: tuple):
    from PIL import Image, ImageDraw
    mask = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=fill)
    img.alpha_composite(mask)


# ── outline text helper ───────────────────────────────────────────────────────

def draw_outlined_text(draw, x, y, text, font, fill, stroke_fill, stroke_width):
    """Draw text with pixel-accurate stroke via offset drawing."""
    r = stroke_width
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            if dx or dy:
                draw.text((x + dx, y + dy), text, font=font, fill=stroke_fill)
    draw.text((x, y), text, font=font, fill=fill)


# ── main frame renderer ───────────────────────────────────────────────────────

def apply_text_transform(text: str, transform: str, template: str) -> str:
    if transform == "uppercase" or template == "mrbeast":
        return text.upper()
    if transform == "lowercase":
        return text.lower()
    if transform == "titlecase":
        return text.title()
    return text


def render_frame(
    w: int, h: int,
    text: str,
    template: str,
    text_color:      str = "#FFFFFF",
    outline_color:   str = "#000000",
    bg_color:        str = "#000000",
    highlight_color: str = "#FFD93D",
    font_family:     str = "",           # override; "" = use template default
    font_size_scale: float = 1.0,        # multiplier on template base size
    text_transform:  str = "none",       # none / uppercase / lowercase / titlecase
    text_position:   str = "bottom",     # bottom / center / top
    outline_width:   int = -1,           # -1 = template default
    max_lines:       int = 2,
    # For word-hl / karaoke templates:
    words_in_sub: list | None = None,
    active_word_idx: int       = -1,
) -> "Image":
    from PIL import Image, ImageDraw

    base_size = {
        "hormozi":   int(h * 0.060),
        "mrbeast":   int(h * 0.072),
        "gradient":  int(h * 0.054),
        "pop":       int(h * 0.060),
        "neon":      int(h * 0.058),
        "classic":   int(h * 0.052),
        "cinematic": int(h * 0.046),
        "minimal":   int(h * 0.034),
        "karaoke":   int(h * 0.060),
    }.get(template, int(h * 0.052))
    font_size = max(12, int(base_size * font_size_scale))

    font  = get_font(template, font_size, font_override=font_family)
    max_w = int(w * 0.82)
    img   = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw  = ImageDraw.Draw(img)

    def calc_y0(total_h):
        margin = int(h * 0.08)
        if text_position == "top":
            return margin
        if text_position == "center" or template == "mrbeast":
            return (h - total_h) // 2
        return h - total_h - margin   # bottom (default)

    # ── word-hl / karaoke: per-word rendering ──────────────────────────────
    if template in ("hormozi", "karaoke") and words_in_sub:
        _render_word_hl(img, draw, w, h, words_in_sub, active_word_idx,
                        font, font_size, template, text_color,
                        outline_color, bg_color, highlight_color, max_w,
                        calc_y0=calc_y0)
        return img

    # ── standard rendering (all other templates) ───────────────────────────
    display = apply_text_transform(text, text_transform, template)
    lines   = wrap_text(display, font, max_w, draw, max_lines=max_lines)

    line_hh = []
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        line_hh.append(bb[3] - bb[1])

    gap      = int(font_size * 0.22)
    total_h  = sum(line_hh) + gap * (len(lines) - 1)
    line_ww  = []
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        line_ww.append(bb[2] - bb[0])
    max_lw = max(line_ww) if line_ww else 1

    y0 = calc_y0(total_h)

    tc = hex_rgba(text_color)
    oc = hex_rgba(outline_color)
    bc = hex_rgba(bg_color)

    # ── background boxes ────────────────────────────────────────────────────
    px, py = int(font_size * 0.65), int(font_size * 0.38)
    if template == "cinematic":
        x1 = (w - max_lw) // 2 - px
        y1 = y0 - py
        x2 = (w + max_lw) // 2 + px
        y2 = y0 + total_h + py
        draw_rounded_rect(img, x1, y1, x2, y2, radius=10,
                          fill=(*bc[:3], 175))
        draw = ImageDraw.Draw(img)

    elif template == "gradient":
        c1 = hex_rgba(bg_color,      alpha=230)
        c2 = hex_rgba(outline_color, alpha=230)
        x1 = (w - max_lw) // 2 - px
        y1 = y0 - py
        x2 = (w + max_lw) // 2 + px
        y2 = y0 + total_h + py
        # gradient layer
        grad_img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        grad_draw = ImageDraw.Draw(grad_img)
        for i in range(x2 - x1):
            t = i / max(x2 - x1 - 1, 1)
            r2 = int(c1[0] + (c2[0] - c1[0]) * t)
            g2 = int(c1[1] + (c2[1] - c1[1]) * t)
            b2 = int(c1[2] + (c2[2] - c1[2]) * t)
            a2 = int(c1[3] + (c2[3] - c1[3]) * t)
            grad_draw.line([(x1 + i, y1), (x1 + i, y2)], fill=(r2, g2, b2, a2))
        # round mask
        mask = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(mask).rounded_rectangle([x1, y1, x2, y2], radius=14,
                                               fill=(255, 255, 255, 255))
        grad_img.putalpha(Image.alpha_composite(
            Image.new("RGBA", (w, h), (0, 0, 0, 0)), mask).split()[3])
        img.alpha_composite(grad_img)
        draw = ImageDraw.Draw(img)

    # ── draw lines ───────────────────────────────────────────────────────────
    # Outline width: user override or template default
    DEFAULT_OUTLINE = {
        "classic": 3, "neon": 0, "mrbeast": 6, "gradient": 2,
        "cinematic": 2, "pop": 3, "minimal": 0, "hormozi": 0, "karaoke": 2,
    }
    stroke = outline_width if outline_width >= 0 else DEFAULT_OUTLINE.get(template, 3)

    y = y0
    for ln, lw, lh in zip(lines, line_ww, line_hh):
        x = (w - lw) // 2

        if template == "neon":
            for radius, alpha in [(8, 40), (5, 70), (3, 100)]:
                glow = (*hex_rgba(outline_color)[:3], alpha)
                for dx in range(-radius, radius + 1, 2):
                    for dy in range(-radius, radius + 1, 2):
                        draw.text((x + dx, y + dy), ln, font=font, fill=glow)
            draw.text((x, y), ln, font=font, fill=tc)

        elif template == "minimal" and stroke == 0:
            draw.text((x + 1, y + 2), ln, font=font,
                      fill=(*hex_rgba(outline_color)[:3], 110))
            draw.text((x, y), ln, font=font, fill=tc)

        else:
            draw_outlined_text(draw, x, y, ln, font, tc, oc, stroke_width=stroke)

        y += lh + gap

    return img


def _render_word_hl(img, draw, w, h, words_in_sub, active_idx,
                    font, font_size, template,
                    text_color, outline_color, bg_color, highlight_color, max_w,
                    calc_y0=None):
    """Render word-by-word highlight / karaoke frame."""
    from PIL import Image, ImageDraw

    if calc_y0 is None:
        def calc_y0(total_h):
            return h - total_h - int(h * 0.08)

    tc  = hex_rgba(text_color)
    oc  = hex_rgba(outline_color)
    hlc = hex_rgba(highlight_color)
    dim = (*hex_rgba(text_color)[:3], 130)    # dimmed for non-active karaoke words

    gap = int(font_size * 0.22)
    word_gap = int(font_size * 0.28)          # space between words

    # Lay out words into wrapped lines
    lines_of_words = []
    cur_line = []
    cur_w = 0
    for i, word in enumerate(words_in_sub):
        bb = draw.textbbox((0, 0), word, font=font)
        ww = bb[2] - bb[0]
        space_w = draw.textbbox((0, 0), " ", font=font)[2]
        needed  = ww + (space_w if cur_line else 0)
        if cur_w + needed > max_w and cur_line:
            lines_of_words.append(cur_line)
            cur_line = [(i, word, ww)]
            cur_w = ww
        else:
            cur_line.append((i, word, ww))
            cur_w += needed
    if cur_line:
        lines_of_words.append(cur_line)

    # Compute line heights
    line_heights = []
    for line in lines_of_words:
        max_h = max(draw.textbbox((0, 0), w, font=font)[3] -
                    draw.textbbox((0, 0), w, font=font)[1]
                    for _, w, _ in line)
        line_heights.append(max_h)

    total_h = sum(line_heights) + gap * (len(lines_of_words) - 1)

    y0 = calc_y0(total_h)

    if template == "hormozi":
        # compute bounding box of all lines
        all_line_widths = []
        for line in lines_of_words:
            lw = sum(draw.textbbox((0, 0), word, font=font)[2] -
                     draw.textbbox((0, 0), word, font=font)[0]
                     for _, word, _ in line) + word_gap * (len(line) - 1)
            all_line_widths.append(lw)
        pill_w = max(all_line_widths) if all_line_widths else 1
        px = int(font_size * 0.7)
        py = int(font_size * 0.45)
        x1 = (w - pill_w) // 2 - px
        y1 = y0 - py
        x2 = (w + pill_w) // 2 + px
        y2 = y0 + total_h + py
        draw_rounded_rect(img, x1, y1, x2, y2, radius=14,
                          fill=(*hex_rgba(bg_color)[:3], 210))
        draw = ImageDraw.Draw(img)

    # Draw each word
    y = y0
    space_w = draw.textbbox((0, 0), " ", font=font)[2]
    for line, lh in zip(lines_of_words, line_heights):
        line_total_w = sum(ww for _, _, ww in line) + word_gap * (len(line) - 1)
        x = (w - line_total_w) // 2

        for idx, word, ww in line:
            is_active = (idx == active_idx)
            if template == "hormozi":
                color = hlc if is_active else tc
                stroke = 0 if not is_active else 0
                if is_active:
                    draw_outlined_text(draw, x, y, word, font, hlc, oc, stroke_width=0)
                else:
                    draw.text((x, y), word, font=font, fill=tc)
            elif template == "karaoke":
                color = tc if is_active else dim
                draw_outlined_text(draw, x, y, word, font, color, oc, stroke_width=2)

            x += ww + word_gap

        y += lh + gap


# ── pop animation ─────────────────────────────────────────────────────────────

def scale_frame(frame, factor: float):
    """Return frame scaled by factor, centred on transparent canvas."""
    from PIL import Image
    w, h = frame.size
    sw = max(2, int(w * factor)) & ~1
    sh = max(2, int(h * factor)) & ~1
    scaled = frame.resize((sw, sh), Image.LANCZOS)
    out    = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(scaled, ((w - sw) // 2, (h - sh) // 2))
    return out


# ── SRT helpers ───────────────────────────────────────────────────────────────

def parse_srt(srt: str) -> list:
    def ts_ms(t: str) -> int:
        t = t.strip().replace(",", ".")
        h, m, rest = t.split(":")
        s, ms = rest.split(".")
        return int(h)*3_600_000 + int(m)*60_000 + int(s)*1_000 + int(ms[:3])

    events = []
    for block in re.split(r'\n\s*\n', srt.strip()):
        lines = block.strip().splitlines()
        ts    = next((l for l in lines if '-->' in l), None)
        if not ts:
            continue
        i    = lines.index(ts)
        s, e = ts.split('-->')
        text = "\n".join(l.strip() for l in lines[i+1:] if l.strip())
        if text:
            events.append((ts_ms(s), ts_ms(e), text))
    return sorted(events, key=lambda x: x[0])


def fmt_srt(seconds: float) -> str:
    h  = int(seconds // 3600)
    m  = int((seconds % 3600) // 60)
    s  = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# ── ffprobe ───────────────────────────────────────────────────────────────────

def probe_duration(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True)
    try:    return float(r.stdout.strip())
    except: return 60.0


def probe_fps(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "quiet", "-select_streams", "v:0",
         "-show_entries", "stream=r_frame_rate",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True)
    s = r.stdout.strip()
    if '/' in s:
        n, d = s.split('/')
        return round(int(n) / int(d), 3)
    try:    return float(s)
    except: return 30.0


def probe_dims(path: Path) -> tuple:
    r = subprocess.run(
        ["ffprobe", "-v", "quiet", "-select_streams", "v:0",
         "-show_entries", "stream=width,height",
         "-of", "default=noprint_wrappers=1", str(path)],
        capture_output=True, text=True)
    sw = sh = None
    for line in r.stdout.splitlines():
        if line.startswith("width="):  sw = int(line.split("=")[1])
        if line.startswith("height="): sh = int(line.split("=")[1])
    return sw, sh


# ── history ───────────────────────────────────────────────────────────────────

def load_history() -> list:
    if not HISTORY_FILE.exists():
        return []
    try:
        return json.loads(HISTORY_FILE.read_text())
    except Exception:
        return []


def save_history(job_id: str, name: str, srt: str, words: list, video_file: str = ""):
    history = load_history()
    preview = srt.strip().split("\n")
    preview = next((l for l in preview if l and not l[0].isdigit() and '-->' not in l), "")
    entry = {
        "id":         job_id,
        "name":       name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "preview":    preview[:90],
        "srt":        srt,
        "words":      words,
        "video_file": video_file,
    }
    # Remove existing entry with same id, prepend new
    history = [h for h in history if h["id"] != job_id]
    history.insert(0, entry)
    history = history[:MAX_HISTORY]
    HISTORY_FILE.write_text(json.dumps(history, ensure_ascii=False))


# ── overlay builder ───────────────────────────────────────────────────────────

RATIOS = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1":  (1080, 1080),
    "4:5":  (1080, 1350),
}


def build_overlay_video(
    events: list,
    words:  list,
    total_dur_ms: int,
    w: int, h: int,
    template: str,
    text_color:      str,
    outline_color:   str,
    bg_color:        str,
    highlight_color: str,
    out_path: Path,
    fps: float,
    output_type: str,
    font_family:     str   = "",
    font_size_scale: float = 1.0,
    text_transform:  str   = "none",
    text_position:   str   = "bottom",
    outline_width:   int   = -1,
    max_lines:       int   = 2,
) -> None:
    from PIL import Image

    tmpdir = Path(tempfile.mkdtemp(prefix="substudio_"))
    try:
        # Build the timeline (list of frames for ffconcat)
        timeline = []   # [(start_ms, end_ms, frame_Image)]

        blank = Image.new("RGBA", (w, h), (0, 0, 0, 0))

        is_word_hl = template in ("hormozi", "karaoke") and words
        is_pop     = template == "pop"

        # Split ALL events (including word-hl) using pixel-accurate PIL measurement
        events = split_long_events(events, w, h, template,
                                   font_family=font_family,
                                   font_size_scale=font_size_scale,
                                   max_lines=max_lines)

        # Shared kwargs for render_frame calls
        rfkw = dict(
            font_family=font_family, font_size_scale=font_size_scale,
            text_transform=text_transform, text_position=text_position,
            outline_width=outline_width, max_lines=max_lines,
        )

        if is_word_hl:
            # Build micro-segments: one per word within each subtitle
            prev = 0
            for sub_start, sub_end, sub_text in sorted(events, key=lambda x: x[0]):
                if sub_start > prev:
                    timeline.append((prev, sub_start, blank))

                # words within this subtitle
                sub_words = [wd for wd in words
                             if sub_start - 200 <= wd["start_ms"] < sub_end]
                word_texts = sub_text.split()

                if not sub_words:
                    frm = render_frame(w, h, sub_text, template,
                                       text_color, outline_color, bg_color,
                                       highlight_color,
                                       words_in_sub=word_texts,
                                       active_word_idx=0, **rfkw)
                    timeline.append((sub_start, sub_end, frm))
                    prev = sub_end
                    continue

                for i, wd in enumerate(sub_words):
                    seg_s = wd["start_ms"]
                    seg_e = sub_words[i+1]["start_ms"] if i < len(sub_words)-1 else sub_end
                    seg_e = min(seg_e, sub_end)
                    if seg_e <= seg_s:
                        seg_e = seg_s + 200
                    frm = render_frame(w, h, sub_text, template,
                                       text_color, outline_color, bg_color,
                                       highlight_color,
                                       words_in_sub=word_texts,
                                       active_word_idx=i, **rfkw)
                    timeline.append((seg_s, seg_e, frm))
                prev = sub_end

            if prev < total_dur_ms:
                timeline.append((prev, total_dur_ms, blank))

        else:
            # Standard mode: one frame per subtitle, blanks in gaps
            prev = 0
            for sub_start, sub_end, sub_text in sorted(events, key=lambda x: x[0]):
                if sub_start > prev:
                    timeline.append((prev, sub_start, blank))
                frm = render_frame(w, h, sub_text, template,
                                   text_color, outline_color, bg_color,
                                   highlight_color, **rfkw)
                if is_pop:
                    # Bounce-in: 3 micro-frames at start
                    ANIM = [(0.65, 55), (0.85, 55), (1.06, 55)]
                    t = sub_start
                    for factor, dur_ms in ANIM:
                        if t + dur_ms >= sub_end:
                            break
                        timeline.append((t, t + dur_ms, scale_frame(frm, factor)))
                        t += dur_ms
                    timeline.append((t, sub_end, frm))
                else:
                    timeline.append((sub_start, sub_end, frm))
                prev = sub_end
            if prev < total_dur_ms:
                timeline.append((prev, total_dur_ms, blank))

        # Write PNGs + concat manifest
        concat_lines = ["ffconcat version 1.0"]
        blank_path   = tmpdir / "blank.png"
        blank.save(blank_path)
        prev_path    = str(blank_path)

        for i, (s_ms, e_ms, frm) in enumerate(timeline):
            dur = (e_ms - s_ms) / 1000.0
            if dur <= 0:
                continue
            if frm is blank:
                fpath = blank_path
            else:
                fpath = tmpdir / f"f{i:05d}.png"
                frm.save(fpath)
            concat_lines.append(f"file '{fpath}'")
            concat_lines.append(f"duration {dur:.6f}")
            prev_path = str(fpath)

        concat_lines.append(f"file '{prev_path}'")   # ffconcat trailing file
        concat_path = tmpdir / "concat.txt"
        concat_path.write_text("\n".join(concat_lines))

        if output_type == "webm":
            enc = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0"]
        elif output_type == "mov":
            enc = ["-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le"]
        else:
            enc = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0"]

        cmd = ["ffmpeg", "-y",
               "-f", "concat", "-safe", "0", "-i", str(concat_path),
               *enc, str(out_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr[-700:])

    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# ── routes ────────────────────────────────────────────────────────────────────

@app.get("/api/history")
async def get_history():
    return JSONResponse([
        {"id": h["id"], "name": h["name"],
         "created_at": h["created_at"], "preview": h["preview"]}
        for h in load_history()
    ])


@app.get("/api/history/{hid}")
async def load_history_item(hid: str):
    for h in load_history():
        if h["id"] == hid:
            vf = h.get("video_file", "")
            video_exists = bool(vf) and (UPLOAD_DIR / vf).exists()
            return JSONResponse({
                "srt":          h["srt"],
                "words":        h.get("words", []),
                "video_file":   vf if video_exists else "",
                "video_exists": video_exists,
            })
    raise HTTPException(404, "History item not found.")


@app.delete("/api/history/{hid}")
async def delete_history_item(hid: str):
    history = [h for h in load_history() if h["id"] != hid]
    HISTORY_FILE.write_text(json.dumps(history, ensure_ascii=False))
    return JSONResponse({"ok": True})


@app.post("/api/transcribe")
async def transcribe(video: UploadFile = File(...)):
    job_id    = uuid.uuid4().hex
    safe_name = re.sub(r"[^\w.\-]", "_", video.filename or "video.mp4")
    vid_path  = UPLOAD_DIR / f"{job_id}_{safe_name}"

    with open(vid_path, "wb") as f:
        while chunk := await video.read(2 * 1024 * 1024):
            f.write(chunk)

    result = get_model().transcribe(str(vid_path), language="en",
                                    word_timestamps=True)

    # Build SRT
    srt = ""
    for i, seg in enumerate(result["segments"], 1):
        srt += f"{i}\n{fmt_srt(seg['start'])} --> {fmt_srt(seg['end'])}\n{seg['text'].strip()}\n\n"

    # Build word list
    words = []
    for seg in result["segments"]:
        for wd in seg.get("words", []):
            words.append({
                "word":     wd["word"].strip(),
                "start_ms": int(wd["start"] * 1000),
                "end_ms":   int(wd["end"]   * 1000),
            })

    # Save words file for render
    (UPLOAD_DIR / f"{job_id}_words.json").write_text(
        json.dumps(words, ensure_ascii=False))

    # Save to history
    save_history(job_id, video.filename or "video.mp4", srt, words, video_file=vid_path.name)

    return JSONResponse({"job_id": job_id, "video_file": vid_path.name, "srt": srt})


@app.get("/api/fonts/{filename}")
async def serve_font(filename: str):
    safe = re.sub(r"[^\w.\-]", "", filename)
    path = FONT_DIR / safe
    if not path.exists():
        raise HTTPException(404, "Font not found.")
    return FileResponse(path)


@app.post("/api/render")
async def render(
    video_file:      str   = Form(...),
    job_id:          str   = Form(""),
    srt:             str   = Form(...),
    ratio:           str   = Form("16:9"),
    template:        str   = Form("classic"),
    text_color:      str   = Form("#FFFFFF"),
    outline_color:   str   = Form("#000000"),
    bg_color:        str   = Form("#000000"),
    highlight_color: str   = Form("#FFD93D"),
    font_family:     str   = Form(""),
    font_size_scale: float = Form(1.0),
    text_transform:  str   = Form("none"),
    text_position:   str   = Form("bottom"),
    outline_width:   int   = Form(-1),
    max_lines:       int   = Form(2),
    output_type:     str   = Form("mp4"),
):
    vid_path = UPLOAD_DIR / video_file
    if not vid_path.exists():
        raise HTTPException(404, "Video not found — please re-upload.")

    w, h    = RATIOS.get(ratio, (1920, 1080))
    rnd_id  = uuid.uuid4().hex
    events  = parse_srt(srt)
    dur_s   = probe_duration(vid_path)
    dur_ms  = int(dur_s * 1000)
    fps     = probe_fps(vid_path)

    # Load word timestamps if available
    words = []
    words_file = UPLOAD_DIR / f"{job_id}_words.json"
    if words_file.exists():
        try:
            words = json.loads(words_file.read_text())
        except Exception:
            pass

    typo_kw = dict(
        font_family=font_family, font_size_scale=font_size_scale,
        text_transform=text_transform, text_position=text_position,
        outline_width=outline_width, max_lines=max_lines,
    )

    try:
        if output_type in ("webm", "mov"):
            out_name = f"{rnd_id}_overlay.{output_type}"
            out_path = OUTPUT_DIR / out_name
            build_overlay_video(events, words, dur_ms, w, h, template,
                                text_color, outline_color, bg_color,
                                highlight_color, out_path, fps, output_type,
                                **typo_kw)

        else:
            out_name = f"{rnd_id}_subtitled.mp4"
            out_path = OUTPUT_DIR / out_name

            overlay_path = OUTPUT_DIR / f"{rnd_id}_tmp.webm"
            build_overlay_video(events, words, dur_ms, w, h, template,
                                text_color, outline_color, bg_color,
                                highlight_color, overlay_path, fps, "webm",
                                **typo_kw)

            src_w, src_h = probe_dims(vid_path)
            if src_w and src_h:
                ratio_s  = min(w / src_w, h / src_h)
                sc_w = int(src_w * ratio_s) & ~1
                sc_h = int(src_h * ratio_s) & ~1
                pad_x = (w - sc_w) // 2
                pad_y = (h - sc_h) // 2
                sf = f"scale={sc_w}:{sc_h},pad={w}:{h}:{pad_x}:{pad_y}:black"
            else:
                sf = f"scale={w}:{h}"

            fc  = f"[0:v]{sf}[base];[base][1:v]overlay=0:0,format=yuv420p[out]"
            cmd = ["ffmpeg", "-y",
                   "-i", str(vid_path), "-i", str(overlay_path),
                   "-filter_complex", fc,
                   "-map", "[out]", "-map", "0:a?",
                   "-c:v", "libx264", "-crf", "18", "-preset", "fast",
                   "-c:a", "aac", "-b:a", "192k",
                   str(out_path)]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            overlay_path.unlink(missing_ok=True)
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr[-600:])

    except RuntimeError as e:
        raise HTTPException(500, f"Render failed:\n{e}")

    return JSONResponse({"download_url": f"/api/download/{out_name}",
                         "filename": out_name})


@app.get("/api/download/{filename}")
async def download(filename: str):
    safe = re.sub(r"[^\w.\-]", "", filename)
    path = OUTPUT_DIR / safe
    if not path.exists():
        raise HTTPException(404, "File not found.")
    return FileResponse(path, filename=safe)


app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
