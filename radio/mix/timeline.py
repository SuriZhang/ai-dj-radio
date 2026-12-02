"""Build timeline.json from songs + voice blocks + show mix config (integration-plan §5.8 ①).

Songs always play in full (Suri, 12-01): no strategy trims a song.
"""
from __future__ import annotations

from typing import Optional

from ..schemas import Automation, Clip, Marker, Timeline, VerifiedSong
from .placement import GapContext, GapLayout, Span, VoiceBlock, choose


def _resolve(span_anchor: str, off: float, prev_end: float, next_start: float) -> float:
    return (prev_end if span_anchor == "prev_end" else next_start) + off


def duck_automation(track: str, a: float, b: float, cfg: dict, reason: str) -> Automation:
    d = cfg["duck"]
    depth, att, rel = float(d["depth_db"]), d["attack_ms"] / 1000, d["release_ms"] / 1000
    a = max(0.0, a)
    return Automation(track=track, points=[(a, 0.0), (a + att, depth), (max(b, a + att), depth),
                                           (max(b, a + att) + rel, 0.0)], reason=reason)


def build_timeline(songs: list[VerifiedSong], blocks: list[VoiceBlock], cfg: dict,
                   sections: Optional[dict[str, str]] = None, sample_rate: int = 44100) -> Timeline:
    """blocks[g] is the voice for gap g: g=0 before the first song, g=len(songs) after the last."""
    assert len(blocks) == len(songs) + 1, "need one voice block per gap (n_songs + 1)"
    clips: list[Clip] = []
    autos: list[Automation] = []
    markers: list[Marker] = []
    placements: list[dict] = []
    song_clips: list[Clip] = []
    src_lufs = float(cfg["loudness"]["source_lufs"])
    prev_end = 0.0
    for g, block in enumerate(blocks):
        prev = songs[g - 1] if g > 0 else None
        nxt = songs[g] if g < len(songs) else None
        ctx = GapContext(prev.analysis if prev else None, nxt.analysis if nxt else None, cfg)
        lay: GapLayout = choose(block, ctx)
        next_start = max(0.0, prev_end + lay.gap)
        placements.append({"gap": g, "strategy": lay.strategy, "voice_sec": round(block.duration, 2),
                           "segments": sorted({p.segment for p in block.pieces}), "note": lay.note,
                           "after": prev.id if prev else None, "before": nxt.id if nxt else None})
        if prev is not None and song_clips:
            song_clips[-1].fade_out = max(song_clips[-1].fade_out, lay.prev_fade_out)
        # voice
        seen_segments: set[str] = set()
        for placed in lay.voices:
            base = _resolve(placed.anchor, placed.offset, prev_end, next_start)
            for piece, off in zip(placed.block.pieces, placed.block.offsets()):
                t0 = max(0.0, base + off)
                clips.append(Clip(id=f"v_{piece.segment}_{piece.index}", track="voice", source=piece.path,
                                  src_in=0.0, src_out=piece.duration, start=round(t0, 3),
                                  meta={"segment": piece.segment, "chunk": piece.index, "text": piece.text,
                                        "strategy": lay.strategy}))
                if piece.segment not in seen_segments:
                    seen_segments.add(piece.segment)
                    markers.append(Marker(t=round(t0, 3), kind="segment_start", ref=piece.segment))
                    if sections and sections.get(piece.segment):
                        markers.append(Marker(t=round(t0, 3), kind="section_candidate",
                                              ref=sections[piece.segment]))
        # ducks
        for span in lay.ducks:
            a = _resolve(span.anchor_a, span.off_a, prev_end, next_start)
            b = _resolve(span.anchor_b, span.off_b, prev_end, next_start)
            autos.append(duck_automation("music", a, b, cfg, f"{lay.strategy} gap {g}"))
        # bed
        if lay.bed is not None:
            clips.append(_bed_clip(lay.bed, lay.bed_src, prev, nxt, prev_end, next_start, cfg, g, src_lufs))
        # next song
        if nxt is not None:
            c = Clip(id=f"m_{nxt.id}", track="music", source=nxt.audio_path, src_in=0.0,
                     src_out=nxt.analysis.duration, start=round(next_start, 3), fade_in=lay.next_fade_in,
                     meta={"song": nxt.id})
            song_clips.append(c)
            clips.append(c)
            markers.append(Marker(t=c.start, kind="song_start", ref=nxt.id, label=f"{nxt.artist} - {nxt.title}"))
            markers.append(Marker(t=round(c.end, 3), kind="song_end", ref=nxt.id))
            if sections and sections.get(nxt.id):
                markers.append(Marker(t=c.start, kind="section_candidate", ref=sections[nxt.id]))
            prev_end = c.end
    end = max([c.end for c in clips] + [0.0]) + 1.0
    markers = _finalize_sections(markers)
    markers.sort(key=lambda m: (m.t, m.kind))
    return Timeline(sample_rate=sample_rate, duration=round(end, 3), clips=clips, automation=autos,
                    markers=markers, placements=placements)


def _bed_clip(span: Span, bed_src, prev, nxt, prev_end, next_start, cfg, g, src_lufs) -> Clip:
    a = _resolve(span.anchor_a, span.off_a, prev_end, next_start)
    b = _resolve(span.anchor_b, span.off_b, prev_end, next_start)
    which, src_in, loop_end = bed_src  # chosen by placement: a vocal-free stretch only
    src = nxt if which == "next" else prev
    fade = float(cfg["bed"].get("fade_s", 1.5))
    return Clip(id=f"bed_{g}", track="bed", source=src.audio_path, src_in=src_in, src_out=round(loop_end, 3),
                start=round(a, 3), loop=True, duration=round(max(0.5, b - a), 3),
                gain_db=float(cfg["bed"]["level_lufs"]) - src_lufs, fade_in=fade, fade_out=fade,
                meta={"bed_from": src.id})


def _finalize_sections(markers: list[Marker]) -> list[Marker]:
    """Section starts at the earliest thing belonging to it."""
    first: dict[str, float] = {}
    rest = []
    for m in markers:
        if m.kind == "section_candidate":
            first[m.ref] = min(first.get(m.ref, m.t), m.t)
        else:
            rest.append(m)
    rest += [Marker(t=t, kind="section_start", ref=ref) for ref, t in first.items()]
    return rest
