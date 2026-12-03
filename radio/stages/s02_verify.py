"""S2 song verification: lock identity + earliest year, find playable audio, lyrics, cover, analysis.

Failing tracks go back to the planner for replacement (max `retries.song_replace_rounds`).
Backends come from providers.yaml `music:` (mock offline; musicbrainz / ytdlp / lrclib / coverartarchive).
"""
from __future__ import annotations

from ..audio import probe_duration
from ..mix.analysis import analyze
from ..schemas import Plan, PlanTrack, SongRef, SongsFile, VerifiedSong
from . import s01_plan

MAX_DURATION_DIFF_S = 5.0


def verify_track(ep, trk: PlanTrack) -> tuple[VerifiedSong | None, str]:
    meta, source = ep.providers.music("meta"), ep.providers.music("source")
    lyr, cov = ep.providers.music("lyrics"), ep.providers.music("cover")
    ref = SongRef(title=trk.title, artist=trk.artist, album=trk.album, year=trk.year)
    match = meta.lookup(ref)
    if match is None:
        return None, "not found in music metadata (does the song exist?)"
    cands = sorted(source.candidates(ref, match.duration), key=lambda c: -c.score)
    if match.duration:
        cands = [c for c in cands if abs(c.duration - match.duration) <= MAX_DURATION_DIFF_S]
    if not cands:
        return None, "no playable audio matching the recording length"
    audio_dir = ep.library / "audio_cache"
    audio_dir.mkdir(parents=True, exist_ok=True)
    path = source.download(cands[0], audio_dir)
    # look lyrics up by the length of the audio we will actually play (LRC timings are per edit)
    dur = probe_duration(path)
    lyrics = lyr.synced(match.title, match.artist, dur)
    cover_dir = ep.library / "cover_cache"
    cover_dir.mkdir(parents=True, exist_ok=True)
    cover = cov.cover(match, cover_dir)
    is_inst = getattr(lyr, "is_instrumental", None)
    analysis = analyze(path, lyrics, instrumental=bool(is_inst and is_inst(match.title, match.artist, dur)))
    return VerifiedSong(
        id=trk.id, title=match.title, artist=match.artist, album=match.album or trk.album,
        year=match.earliest_year or trk.year, album_year=match.album_year, recording_mbid=match.recording_mbid, isrc=match.isrc,
        audio_path=str(path), source_url=cands[0].url, cover_path=str(cover) if cover else None,
        lyrics=lyrics, analysis=analysis, section=trk.section), ""


def run(ep) -> None:
    plan = ep.read("plan.json", Plan)
    rounds = int(ep.show.retries.get("song_replace_rounds", 2))
    verified: dict[str, VerifiedSong] = {}
    rejected_all: list[dict] = []
    for rnd in range(rounds + 1):
        rejected = []
        for trk in plan.tracks:
            key = f"{trk.title}|{trk.artist}"
            if trk.id in verified and f"{verified[trk.id].title}|{verified[trk.id].artist}" == key:
                continue
            song, why = verify_track(ep, trk)
            if song is None:
                ep.log.warning(f"[S2] reject {trk.artist} - {trk.title}: {why}")
                rejected.append({"title": trk.title, "artist": trk.artist, "reason": why})
            else:
                verified[trk.id] = song
        rejected_all += rejected
        if not rejected:
            break
        if rnd == rounds:
            raise RuntimeError(f"songs still failing after {rounds} replacement rounds: {rejected}")
        plan = s01_plan.replace_tracks(ep, plan, rejected_all)
        ep.write("plan.json", plan)
        verified = {k: v for k, v in verified.items() if any(t.id == k for t in plan.tracks)}
    # verified year overrides the planner's memory (re-computes "X 年前" downstream)
    for trk in plan.tracks:
        trk.year = verified[trk.id].year
    ep.write("plan.json", plan)
    ep.write("songs.json", SongsFile(songs=[verified[t.id] for t in plan.tracks], rejected=rejected_all))
