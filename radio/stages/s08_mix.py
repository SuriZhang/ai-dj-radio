"""S8 timeline + mix: voice blocks per gap -> placement strategies -> timeline.json -> render."""
from __future__ import annotations

from ..mix.placement import VoiceBlock, VoicePiece
from ..mix.render import encode_mp3, render
from ..mix.timeline import build_timeline
from ..schemas import Plan, Script, SongsFile, Timeline, TTSFile


def gap_index(seg, n_songs: int) -> int:
    return seg.before_track if seg.before_track is not None else n_songs


def build_blocks(script: Script, tts: TTSFile, n_songs: int, cfg: dict) -> list[VoiceBlock]:
    voice = {v.segment: v for v in tts.voices}
    blocks = [VoiceBlock([], [], gap_s=float(cfg["voice_gap_s"])) for _ in range(n_songs + 1)]
    for seg in script.segments:
        b = blocks[gap_index(seg, n_songs)]
        b.seg_types.append(seg.type)
        if seg.placement_hint and not b.hint:
            b.hint = seg.placement_hint
        v = voice.get(seg.id)
        if not v:
            continue
        for i, ch in enumerate(v.chunks):
            b.pieces.append(VoicePiece(path=ch.path, duration=ch.duration, segment=seg.id, index=i, text=ch.text,
                                       pause_after=ch.pause_after))
    for b in blocks:
        if not b.seg_types:
            b.seg_types.append("silence")
    return blocks


def timeline_for(ep) -> Timeline:
    songs = ep.read("songs.json", SongsFile).songs
    script = ep.read("script.json", Script)
    tts = ep.read("tts.json", TTSFile)
    cfg = ep.show.mix
    blocks = build_blocks(script, tts, len(songs), cfg)
    sections = {s.id: s.section for s in script.segments if s.section}
    sections.update({s.id: s.section for s in songs if s.section})
    return build_timeline(songs, blocks, cfg, sections)


def chapters(tl: Timeline, plan: Plan) -> list[dict]:
    titles = {s.id: s.title for s in plan.sections}
    out = [{"t": round(m.t, 1), "kind": "section", "id": m.ref, "title": titles.get(m.ref, m.ref)}
           for m in tl.markers if m.kind == "section_start"]
    out += [{"t": round(m.t, 1), "kind": "song", "id": m.ref, "title": m.label}
            for m in tl.markers if m.kind == "song_start"]
    return sorted(out, key=lambda c: c["t"])


def run(ep) -> None:
    tl = timeline_for(ep)
    ep.write("timeline.json", tl)
    mix_dir = ep.p("mix")
    mix_dir.mkdir(exist_ok=True)
    stats = render(tl, mix_dir / "episode.wav", ep.show.mix)
    ep.write("mix/render_stats.json", stats)
    encode_mp3(mix_dir / "episode.wav", ep.p("final.mp3"))
    ep.write("chapters.json", chapters(tl, ep.read("plan.json", Plan)))
    used = sorted({p["strategy"] for p in tl.placements})
    ep.log.info(f"[S8] {tl.duration / 60:.1f} min, strategies used: {used}, loudness {stats}")
