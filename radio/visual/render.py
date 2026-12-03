"""S9.5 renderer: background + emblem + covers + waveform + ASS text -> mp4. ffmpeg only, no AI services.

The emblem (radio / turntable) is a one-time asset in the theme pack; until Suri picks one,
a drawn placeholder is used (video-visual-design §7).
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ..schemas import SongsFile, Visual


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def make_background(palette: list[str], out: Path, size=(1920, 1080), emblem: Path | None = None,
                    emblem_box=(1180, 250, 1780, 750)) -> Path:
    W, H = 1920, 1080  # always compose on the design canvas, then scale (keeps the layout identical)
    c0 = np.array(hex_rgb(palette[0]), float)
    c1 = np.array(hex_rgb(palette[2] if len(palette) > 2 else palette[-1]), float) * 0.35 + c0 * 0.65
    yy, xx = np.mgrid[0:H, 0:W]
    t = ((xx / W) * 0.6 + (yy / H) * 0.4)[..., None]
    img = c0 * (1 - t) + c1 * t
    # soft light
    cx, cy = W * 0.72, H * 0.35
    glow = np.exp(-(((xx - cx) / (W * 0.35)) ** 2 + ((yy - cy) / (H * 0.45)) ** 2))[..., None]
    img = img + glow * 28
    rng = np.random.default_rng(1)
    img = img + rng.normal(0, 5, img.shape[:2])[..., None]  # grain
    bg = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    if emblem and Path(emblem).exists():
        em = Image.open(emblem).convert("RGBA")
        em.thumbnail((emblem_box[2] - emblem_box[0], emblem_box[3] - emblem_box[1]))
        bg.paste(em, (emblem_box[0], emblem_box[1]), em)
    else:
        _placeholder_radio(bg, emblem_box, palette)
    bg = bg.resize(size)
    bg.save(out)
    return out


def _placeholder_radio(img: Image.Image, box, palette):
    d = ImageDraw.Draw(img, "RGBA")
    x0, y0, x1, y1 = box
    accent = hex_rgb(palette[1] if len(palette) > 1 else "#D6964F")
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([x0 + 18, y0 + 28, x1 + 18, y1 + 28], 48, fill=(0, 0, 0, 110))
    img.paste(shadow.filter(ImageFilter.GaussianBlur(18)), (0, 0), shadow.filter(ImageFilter.GaussianBlur(18)))
    d.rounded_rectangle([x0, y0, x1, y1], 48, fill=accent + (255,))
    d.rounded_rectangle([x0 + 40, y0 + 60, x1 - 40, y0 + 230], 18, fill=(20, 22, 26, 255))  # screen (waveform)
    for i in range(9):  # speaker grille
        y = y0 + 280 + i * 22
        d.line([x0 + 50, y, x0 + 330, y], fill=(30, 30, 30, 160), width=6)
    for k, cx in enumerate((x1 - 170, x1 - 80)):
        d.ellipse([cx - 38, y1 - 170, cx + 38, y1 - 94], fill=(240, 235, 225, 255))
        d.ellipse([cx - 8, y1 - 160, cx + 8, y1 - 144], fill=(40, 40, 40, 255))
    d.rounded_rectangle([x0 + 150, y0 - 40, x0 + 170, y0 + 4], 6, fill=(200, 200, 200, 255))  # antenna


def overlay_layout(W: int, H: int) -> dict:
    """Overlay boxes designed on the 1920x1080 canvas, mapped to the real output size."""
    kx, ky = W / 1920, H / 1080
    X = lambda v: int(round(v * kx))  # noqa: E731
    Y = lambda v: int(round(v * ky))  # noqa: E731
    S = lambda v: max(2, int(round(v * min(kx, ky))) // 2 * 2)  # noqa: E731 - sizes keep aspect, even
    return {"wave": (X(1260), Y(325), S(440), S(150)),  # x, y, w, h
            "now_playing": (X(110), Y(880), S(170)),    # x, y, size
            "talk_cover": (X(110), Y(560), S(300))}


def _ff_path(p: Path) -> str:
    """Quote a path for a filtergraph option. Escapes the ':' after a Windows drive letter."""
    s = Path(p).resolve().as_posix().replace("'", r"'\''").replace(":", r"\:")
    return f"'{s}'"


def render_video(vis: Visual, songs: SongsFile, audio: Path, ass_path: Path, out: Path, work: Path,
                 theme_dir: Path | None, scale: float | None = None) -> Path:
    scale = float(scale if scale is not None else os.environ.get("RADIO_VIDEO_SCALE", 1.0))
    W, H = int(vis.resolution[0] * scale) // 2 * 2, int(vis.resolution[1] * scale) // 2 * 2
    L = overlay_layout(W, H)
    work.mkdir(parents=True, exist_ok=True)
    emblem = (theme_dir / "emblem.png") if theme_dir else None
    bg = make_background(vis.palette, work / "bg.png", (W, H), emblem)
    by_song = {s.id: s for s in songs.songs}
    inputs = ["-loop", "1", "-framerate", str(vis.fps), "-i", str(bg), "-i", str(audio)]
    filters = []
    filters.append(f"[1:a]showwaves=s={L["wave"][2]}x{L["wave"][3]}:mode=cline:colors=0xF4EFE6:rate={vis.fps},"
                   f"format=rgba[wav]")
    filters.append(f"[0:v][wav]overlay={L["wave"][0]}:{L["wave"][1]}[v0]")
    cur, n_in, k = "v0", 2, 0
    cover_events = [e for e in vis.events if e.layer in ("now_playing", "talk_cover") and e.song]
    cover_inputs: dict[str, int] = {}
    for e in cover_events:
        s = by_song.get(e.song)
        if not s or not s.cover_path or not Path(s.cover_path).exists():
            continue
        if s.id not in cover_inputs:
            inputs += ["-i", s.cover_path]
            cover_inputs[s.id] = n_in
            n_in += 1
        idx = cover_inputs[s.id]
        if e.layer == "now_playing":
            x, y, size = L["now_playing"]
        else:
            x, y, size = L["talk_cover"]
        k += 1
        filters.append(f"[{idx}:v]scale={size}:{size}[c{k}]")
        filters.append(f"[{cur}][c{k}]overlay={x}:{y}:enable='between(t,{e.start:.2f},{e.end:.2f})'[v{k}]")
        cur = f"v{k}"
    fontsdir = theme_dir / "fonts" if theme_dir and (theme_dir / "fonts").exists() else None
    ass_arg = f"ass=filename={_ff_path(ass_path)}" + (f":fontsdir={_ff_path(fontsdir)}" if fontsdir else "")
    filters.append(f"[{cur}]{ass_arg}[vout]")
    script = work / "filter.txt"
    script.write_text(";\n".join(filters), encoding="utf-8")
    cmd = ["ffmpeg", "-hide_banner", "-v", "error", "-y", *inputs, "-filter_complex_script", str(script),
           "-map", "[vout]", "-map", "1:a", "-t", f"{vis.duration:.2f}", "-r", str(vis.fps),
           "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "23", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-3000:])
    return out
