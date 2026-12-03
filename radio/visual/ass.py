"""visual.json -> ASS subtitle script (all text layers, positioned on a 1920x1080 canvas).

Layout numbers live in the theme pack (theme.yaml) so a new look is a new theme, not new code.
"""
from __future__ import annotations

from ..schemas import Plan, SongsFile, Visual


def ts(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def ass_color(hex_rgb: str, alpha: int = 0) -> str:
    h = hex_rgb.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def esc(text: str) -> str:
    return (text or "").replace("\\", "＼").replace("{", "｛").replace("}", "｝").replace("\n", " ")


def fit(text: str, max_chars: int) -> str:
    return text if len(text) <= max_chars else text[: max_chars - 1] + "…"


def build_ass(vis: Visual, plan: Plan, songs: SongsFile, theme: dict) -> str:
    W, H = 1920, 1080
    font = theme.get("font", "WenQuanYi Zen Hei")
    accent = vis.palette[1] if len(vis.palette) > 1 else "#D6964F"
    fg, dim = "#F4EFE6", "#A9A39A"
    L = theme.get("layout", {})
    styles = {
        # name: (size, color, bold, alignment, outline, shadow, back alpha)
        "Title": (54, fg, 1, 7, 0, 0),
        "Question": (30, dim, 0, 7, 0, 0),
        "Chapter": (28, dim, 0, 7, 0, 0),
        "ChapterOn": (30, accent, 1, 7, 0, 0),
        "HostSub": (44, fg, 0, 2, 0, 0),
        "Lyric": (58, fg, 1, 2, 0, 2),
        "LyricTr": (36, dim, 0, 2, 0, 1),
        "CardIdx": (40, accent, 1, 4, 0, 0),
        "CardTitle": (84, fg, 1, 4, 0, 2),
        "CardMeta": (38, dim, 0, 4, 0, 0),
        "NowTitle": (36, fg, 1, 7, 0, 0),
        "NowMeta": (26, dim, 0, 7, 0, 0),
        "Fact": (30, "#141414", 1, 7, 0, 0),
    }
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2",
             "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
             "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
             "MarginL, MarginR, MarginV, Encoding"]
    for name, (size, col, bold, align, outline, shadow) in styles.items():
        # the fact tag is an opaque box in the accent colour (BorderStyle 3 uses OutlineColour as the box)
        bstyle, ocol = (3, ass_color(accent)) if name == "Fact" else (1, "&H00000000")
        outline = 12 if name == "Fact" else outline
        lines.append(f"Style: {name},{font},{size},{ass_color(col)},{ass_color(col)},{ocol},&H80000000,"
                     f"{-1 if bold else 0},0,0,0,100,100,0,0,{bstyle},{outline},{shadow},{align},0,0,0,1")
    lines += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]

    def dlg(a, b, style, text, layer=0):
        lines.append(f"Dialogue: {layer},{ts(a)},{ts(b)},{style},,0,0,0,,{text}")

    by_song = {s.id: s for s in songs.songs}
    end = vis.duration
    tx, ty = L.get("title_xy", [110, 80])
    # 3 programme info, always on
    dlg(0, end, "Title", f"{{\\pos({tx},{ty})}}{esc(fit(plan.title, 26))}")
    if plan.question:
        dlg(0, end, "Question", f"{{\\pos({tx},{ty + 72})}}{esc(fit(plan.question, 36))}")
    # chapter list with the active one highlighted
    cy0 = ty + 150
    titles = {s.id: s.title for s in plan.sections}
    order = [s.id for s in plan.sections]
    for e in [e for e in vis.events if e.layer == "chapter"]:
        for i, sid in enumerate(order):
            style = "ChapterOn" if sid == e.active else "Chapter"
            mark = "▸ " if sid == e.active else "   "
            dlg(e.start, e.end, style, f"{{\\pos({tx},{cy0 + i * 44})}}{mark}{esc(fit(titles[sid], 18))}")
    nx, ny = L.get("now_playing_xy", [310, 890])
    for e in vis.events:
        s = by_song.get(e.song) if e.song else None
        if e.layer == "host_sub":
            dlg(e.start, e.end, "HostSub", f"{{\\pos(960,{L.get('sub_y', 1030)})\\fad(120,120)}}{esc(e.text)}", 3)
        elif e.layer == "lyric":
            lx, y = L.get("lyric_xy", [600, 640])  # centred in the left column, clear of the emblem
            dlg(e.start, e.end, "Lyric", f"{{\\pos({lx},{y})\\fad(200,200)}}{esc(fit(e.text, 18))}", 2)
            if e.translation:
                dlg(e.start, e.end, "LyricTr", f"{{\\pos({lx},{y + 64})\\fad(200,200)}}{esc(fit(e.translation, 28))}", 2)
        elif e.layer == "song_card" and s:
            cx, cy = L.get("song_card_xy", [110, 560])
            meta = " · ".join(x for x in [s.artist, str(s.year) if s.year else "", s.album or ""] if x)
            fad = "\\fad(300,400)"
            dlg(e.start, e.end, "CardIdx", f"{{\\pos({cx},{cy - 90}){fad}}}{e.index}", 4)
            dlg(e.start, e.end, "CardTitle", f"{{\\pos({cx},{cy}){fad}}}{esc(fit(s.title, 18))}", 4)
            dlg(e.start, e.end, "CardMeta", f"{{\\pos({cx},{cy + 80}){fad}}}{esc(fit(meta, 40))}", 4)
        elif e.layer == "now_playing" and s:
            meta = " · ".join(x for x in [s.artist, s.album or "", str(s.year) if s.year else ""] if x)
            dlg(e.start, e.end, "NowTitle", f"{{\\pos({nx},{ny})\\fad(300,300)}}{esc(fit(s.title, 20))}", 1)
            dlg(e.start, e.end, "NowMeta", f"{{\\pos({nx},{ny + 50})\\fad(300,300)}}{esc(fit(meta, 34))}", 1)
            # progress bar: a thin box whose clip grows over the song
            x0, x1, y = nx, nx + 720, ny + 100
            dur_ms = int((e.end - e.start) * 1000)
            bar = (f"{{\\pos(0,0)\\an7\\bord0\\shad0\\1c{ass_color(accent)}\\clip({x0},{y},{x0},{y + 6})"
                   f"\\t(0,{dur_ms},\\clip({x0},{y},{x1},{y + 6}))}}"
                   f"{{\\p1}}m {x0} {y} l {x1} {y} {x1} {y + 6} {x0} {y + 6}{{\\p0}}")
            back = (f"{{\\pos(0,0)\\an7\\bord0\\shad0\\1c&H505050&\\1a&H60&}}"
                    f"{{\\p1}}m {x0} {y} l {x1} {y} {x1} {y + 6} {x0} {y + 6}{{\\p0}}")
            dlg(e.start, e.end, "NowMeta", back, 1)
            dlg(e.start, e.end, "NowMeta", bar, 2)
        elif e.layer == "fact_tag":
            fx, fy = L.get("fact_xy", [110, 420])
            txt = esc(fit(e.text or "", 30))
            box = f"{{\\pos({fx},{fy})\\fad(250,250)}}{txt}"
            dlg(e.start, e.end, "Fact", box, 3)
    return "\n".join(lines) + "\n"
