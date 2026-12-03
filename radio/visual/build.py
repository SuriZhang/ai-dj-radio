"""S8.5: timeline + script + songs + plan -> visual.json (what shows when; no styling).

Rules from video-visual-design §4.2, enforced here:
- lyrics and host subtitles never overlap (host talk wins)
- at most two moving text blocks at a time (song card + lyric are never both shown: lyric starts after card)
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

import numpy as np

from ..schemas import Brief, Plan, Script, SongsFile, Timeline, Visual, VisualEvent

DEFAULT_PALETTE = ["#1C2834", "#D6964F", "#54A0E6"]
SUB_MAX_CHARS = 24


def split_subtitle(text: str, limit: int = SUB_MAX_CHARS) -> list[str]:
    parts = [p for p in re.split(r"(?<=[。！？!?；;，,])", text) if p.strip()]
    out, buf = [], ""
    for p in parts:
        while len(p) > limit:
            if buf:
                out.append(buf)
                buf = ""
            out.append(p[:limit])
            p = p[limit:]
        if len(buf) + len(p) > limit and buf:
            out.append(buf)
            buf = ""
        buf += p
    if buf:
        out.append(buf)
    return [o.strip() for o in out if o.strip()]


def palette_from_covers(paths: list[str], k: int = 3) -> list[str]:
    from PIL import Image

    px = []
    for p in paths:
        if p and Path(p).exists():
            img = Image.open(p).convert("RGB").resize((48, 48))
            px.append(np.asarray(img).reshape(-1, 3))
    if not px:
        return DEFAULT_PALETTE
    data = np.concatenate(px).astype(float)
    rng = np.random.default_rng(0)
    centers = data[rng.choice(len(data), k, replace=False)]
    for _ in range(12):
        lab = ((data[:, None] - centers[None]) ** 2).sum(-1).argmin(1)
        centers = np.array([data[lab == i].mean(0) if (lab == i).any() else centers[i] for i in range(k)])
    # darkest -> background, then accents by saturation
    centers = sorted(centers, key=lambda c: c.sum())
    bg = centers[0] * 0.45  # keep the background dark so text stays readable
    return ["#%02X%02X%02X" % tuple(int(x) for x in c) for c in [bg] + list(centers[1:])]


def build_visual(tl: Timeline, script: Script, songs: SongsFile, plan: Plan, brief: Optional[Brief],
                 vcfg: dict) -> Visual:
    ev: list[VisualEvent] = []
    by_song = {s.id: s for s in songs.songs}
    order = [s.id for s in songs.songs]
    seg_by_id = {s.id: s for s in script.segments}
    brief_items = {i.id: i for items in (brief.items_by_track.values() if brief else []) for i in items}
    dur = tl.duration

    # chapters
    secs = sorted([m for m in tl.markers if m.kind == "section_start"], key=lambda m: m.t)
    for i, m in enumerate(secs):
        end = secs[i + 1].t if i + 1 < len(secs) else dur
        ev.append(VisualEvent(layer="chapter", start=0.0 if i == 0 else m.t, end=end, active=m.ref))

    # songs: card + now playing
    card_sec = float(vcfg.get("song_card_sec", 4))
    song_spans = {}
    for m in tl.markers:
        if m.kind == "song_start":
            s = by_song[m.ref]
            end = m.t + s.analysis.duration
            song_spans[m.ref] = (m.t, end)
            ev.append(VisualEvent(layer="song_card", start=m.t, end=min(end, m.t + card_sec), song=m.ref,
                                  index=f"{order.index(m.ref) + 1:02d} / {len(order):02d}"))
            ev.append(VisualEvent(layer="now_playing", start=m.t + card_sec * 0.5, end=end, song=m.ref))

    # host subtitles (from our own script text + actual clip timing: zero typos, no ASR)
    talk_spans: list[tuple[float, float]] = []
    seg_spans: dict[str, list[float]] = {}
    for c in tl.clips:
        if c.track != "voice":
            continue
        text = c.meta.get("text", "")
        lines = split_subtitle(text)
        total = sum(len(x) for x in lines) or 1
        t = c.start
        for ln in lines:
            d = c.length() * len(ln) / total
            ev.append(VisualEvent(layer="host_sub", start=round(t, 2), end=round(t + d, 2), text=ln,
                                  segment=c.meta.get("segment")))
            t += d
        talk_spans.append((c.start, c.end))
        sp = seg_spans.setdefault(c.meta.get("segment"), [c.start, c.end])
        sp[0], sp[1] = min(sp[0], c.start), max(sp[1], c.end)

    # fact tags + cover of the song being talked about
    for sid, (a, b) in seg_spans.items():
        seg = seg_by_id.get(sid)
        if not seg:
            continue
        for ref in seg.card_refs[:1]:
            if ref in brief_items:
                ev.append(VisualEvent(layer="fact_tag", start=a, end=b, card=ref, text=brief_items[ref].text))
        idx = seg.before_track if seg.before_track is not None else seg.after_track
        if idx is not None and 0 <= idx < len(order):
            sid_song = order[idx]
            playing = song_spans.get(sid_song)
            # only when that song isn't already on screen as "now playing"
            if not playing or b <= playing[0] or a >= playing[1]:
                ev.append(VisualEvent(layer="talk_cover", start=a, end=b, song=sid_song))

    # lyrics, yielding to host talk and to the song card
    lyr_cfg = vcfg.get("lyrics", {"enabled": True})
    if lyr_cfg.get("enabled", True):
        for sid, (s0, s1) in song_spans.items():
            lines = by_song[sid].lyrics
            for i, ln in enumerate(lines):
                a = s0 + ln.t
                b = min(s0 + (lines[i + 1].t if i + 1 < len(lines) else ln.t + 5.0), s0 + ln.t + 7.0, s1)
                a = max(a, s0 + card_sec)
                for ta, tb in talk_spans:
                    if ta < b and tb > a:  # overlap: drop the part under talk
                        if ta <= a:
                            a = tb
                        else:
                            b = ta
                if b - a >= 0.8:
                    ev.append(VisualEvent(layer="lyric", start=round(a, 2), end=round(b, 2), text=ln.text,
                                          translation=ln.translation, song=sid))

    palette = vcfg.get("palette", "from_covers")
    if palette == "from_covers":
        palette = palette_from_covers([s.cover_path for s in songs.songs])
    ev.sort(key=lambda e: (e.start, e.layer))
    return Visual(theme=vcfg.get("theme_pack", ""), resolution=tuple(vcfg.get("resolution", [1920, 1080])),
                  fps=int(vcfg.get("fps", 25)), palette=list(palette), duration=dur, events=ev)
