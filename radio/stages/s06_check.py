"""S6 text checks (rules first; model-based checks are added in M3).

Errors send just that segment back to the writer (max `retries.segment_rewrite_rounds`);
if it still fails, the segment becomes silence so the episode still ships without a human.
"""
from __future__ import annotations

import re

from ..providers.markers import SOUNDS, strip_markers, tokenize, unknown_brackets
from ..schemas import Brief, CheckIssue, Checks, Script, SongsFile
from ..text.lexicon import AI_DISCLOSURE, CLICHES, TTS_UNFRIENDLY
from . import s05_script


def check_segment(seg, brief_ids: set[str], song_years: set[int], cfg: dict) -> list[CheckIssue]:
    out: list[CheckIssue] = []
    add = lambda check, sev, msg: out.append(CheckIssue(segment=seg.id, check=check, severity=sev, message=msg))  # noqa: E731
    if seg.type == "silence":
        if seg.text.strip():
            add("silence", "warn", "silence segment has text; it will be dropped")
        return out
    plain = strip_markers(seg.text)
    if not plain:
        add("empty", "error", "segment has no text")
        return out
    for b in unknown_brackets(seg.text):
        add("markers", "error", f"unknown bracket tag {b} (would be read aloud)")
    sounds = [t for t in tokenize(seg.text) if t.kind == "sound" and t.value in SOUNDS]
    if len(sounds) > int(cfg.get("max_sounds_per_segment", 1)):
        add("markers", "error", f"{len(sounds)} sound tags; max {cfg.get('max_sounds_per_segment', 1)}")
    for w in TTS_UNFRIENDLY:
        if w in plain:
            add("tts", "error", f"TTS-unfriendly text '{w}'")
    for w in AI_DISCLOSURE:
        if w in plain:
            add("persona", "error", f"in-show text mentions '{w}' (AI label belongs only in publish metadata)")
    for ref in seg.card_refs:
        if ref not in brief_ids:
            add("card_refs", "error", f"cites {ref}, which is not in the brief")
    for y in re.findall(r"(?<!\d)(1[89]\d\d|20[0-4]\d)(?=\s*年)(?!代)", plain):
        if int(y) not in song_years and not seg.card_refs:
            add("facts", "warn", f"year {y} has no card_ref")
    hits = [w for w in CLICHES if w in plain]
    per_k = len(hits) / max(1, len(plain)) * 1000
    if per_k > float(cfg.get("max_cliches_per_1k", 1.5)):
        add("cliche", "error", f"template phrases {hits}")
    cps = float(cfg.get("chars_per_sec", 4.2))
    if seg.target_sec:
        est = len(plain) / cps
        lo, hi = 0.5 * seg.target_sec, 1.6 * seg.target_sec + 5
        if not lo <= est <= hi:
            add("duration", "warn", f"~{est:.0f}s at {cps} chars/s vs target {seg.target_sec:.0f}s")
    return out


def run_checks(ep, script: Script) -> Checks:
    brief = ep.read("brief.json", Brief)
    brief_ids = {i.id for items in brief.items_by_track.values() for i in items}
    songs = ep.read("songs.json", SongsFile).songs
    years = {y for s in songs for y in (s.year, s.album_year) if y}
    issues = [i for seg in script.segments for i in check_segment(seg, brief_ids, years, ep.show.text)]
    return Checks(issues=issues, passed=not any(i.severity == "error" for i in issues))


def run(ep) -> None:
    script = ep.read("script.json", Script)
    rounds = int(ep.show.retries.get("segment_rewrite_rounds", 2))
    checks = run_checks(ep, script)
    history = []
    for rnd in range(rounds):
        bad = sorted({i.segment for i in checks.issues if i.severity == "error"})
        if not bad:
            break
        history.append({"round": rnd + 1, "rewrite": bad})
        fb = {sid: [i.message for i in checks.issues if i.segment == sid] for sid in bad}
        new = s05_script.write_segments(ep, s05_script.context(ep), only=bad, feedback=fb)
        by_id = {s.id: s for s in new.segments}
        for idx, seg in enumerate(script.segments):
            if seg.id in by_id:
                n = by_id[seg.id]
                n.after_track, n.before_track, n.type = seg.after_track, seg.before_track, seg.type
                n.section, n.target_sec = seg.section, seg.target_sec
                script.segments[idx] = n
        checks = run_checks(ep, script)
    dropped = []
    for seg in script.segments:
        if any(i.segment == seg.id and i.severity == "error" for i in checks.issues):
            ep.log.warning(f"[S6] {seg.id} still failing after {rounds} rewrites; turning it into silence")
            seg.type, seg.text, seg.card_refs = "silence", "", []
            dropped.append(seg.id)
    ep.write("script.json", script)
    out = run_checks(ep, script)
    data = out.model_dump()
    data.update({"rewrites": history, "dropped_to_silence": dropped})
    ep.write("checks.json", data)
