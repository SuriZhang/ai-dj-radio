"""S6 text checks: code rules first, then the `checker` model on segments that passed the rules.

Errors send just that segment back to the writer (max `retries.segment_rewrite_rounds`);
if it still fails, the segment becomes silence so the episode still ships without a human.

The model check (integration plan §5.6) asks a second model, ideally from another vendor than the
writer, three things per segment: is every fact in the brief or the verified song data (unsupported),
was a card fact paraphrased into something else (distorted), and would the sentence still hold for
another song in this episode (generic, the substitution test).
"""
from __future__ import annotations

import hashlib
import json
import re

from ..providers.markers import SOUNDS, strip_markers, tokenize, unknown_brackets
from ..schemas import Brief, CheckIssue, Checks, ModelCheck, Script, SongsFile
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


CHECKER_SYSTEM = """你是电台节目的事实和文字审校。节目是知识型音乐节目，主持人的稿子只能用资料卡和核实过的歌曲信息。
对给你的这一段稿子，逐句找三类问题：
1. unsupported：关于真实世界的事实（人名、年份、数字、事件、谁写了什么、谁说过什么、排名和“第一个”“最”），
   在资料卡和歌曲信息里都找不到。歌名、歌手、专辑、年份这类歌曲信息（songs_around 和 other_songs_this_episode 里的都算）有依据。
2. distorted：引用了资料卡，但转述改了意思：加了卡上没有的因果、比较、程度，或者把“可能”说成“确定”。
3. generic：把这句里的歌名换成本期另一首歌，这句话照样成立的空泛评价（“旋律很动人”“唱出了很多人的心声”）。
   报歌名、串场、提问、主持人自己的感受和生活小事都不算问题，不要报。
没有问题就返回空列表。宁可漏报，不要把正常的话报成问题。"""


def _song_brief(s) -> dict:
    return {"id": s.id, "title": s.title, "artist": s.artist, "album": s.album, "year": s.year,
            "album_year": s.album_year}


def model_check_segment(ep, seg, brief: Brief, songs, cache: dict | None = None) -> list[CheckIssue]:
    """Checker-model issues for one segment (rule checks should already have passed)."""
    cfg = ep.show.text.get("model_checks", {})
    plain = strip_markers(seg.text)
    if seg.type == "silence" or len(plain) < int(cfg.get("min_chars", 20)):
        return []
    near = [s for i, s in enumerate(songs) if i in (seg.after_track, seg.before_track)]
    cards = [c.model_dump() for s in near for c in brief.items_by_track.get(s.id, [])]
    cited = {r for r in seg.card_refs}
    cards += [c.model_dump() for items in brief.items_by_track.values() for c in items
              if c.id in cited and c.model_dump() not in cards]
    payload = {"segment": {"id": seg.id, "type": seg.type, "text": plain, "card_refs": seg.card_refs},
               "cards": cards, "songs_around": [_song_brief(s) for s in near],
               "other_songs_this_episode": [_song_brief(s) for s in songs if s not in near]}
    key = hashlib.sha1(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if cache is not None and key in cache:
        result = cache[key]
    else:
        user = "# 要检查的稿子和资料\n" + json.dumps(payload, ensure_ascii=False, indent=1)
        result = ep.providers.llm("checker").complete_json(CHECKER_SYSTEM, user, ModelCheck, stage="S6",
                                                           context=payload)
        if cache is not None:
            cache[key] = result
    sev = {"unsupported": cfg.get("unsupported", "error"), "distorted": cfg.get("distorted", "error"),
           "generic": cfg.get("generic", "error")}
    return [CheckIssue(segment=seg.id, check=f"model:{i.kind}", severity=sev[i.kind],
                       message=f"「{i.sentence}」{i.detail}") for i in result.issues]


def run_checks(ep, script: Script, cache: dict | None = None) -> Checks:
    brief = ep.read("brief.json", Brief)
    brief_ids = {i.id for items in brief.items_by_track.values() for i in items}
    songs = ep.read("songs.json", SongsFile).songs
    years = {y for s in songs for y in (s.year, s.album_year) if y}
    use_model = ep.show.text.get("model_checks", {}).get("enabled", True)
    issues = []
    for seg in script.segments:
        rule = check_segment(seg, brief_ids, years, ep.show.text)
        issues += rule
        # rules first: the model only sees segments the cheap checks already passed
        if use_model and not any(i.severity == "error" for i in rule):
            issues += model_check_segment(ep, seg, brief, songs, cache)
    return Checks(issues=issues, passed=not any(i.severity == "error" for i in issues))


def run(ep) -> None:
    script = ep.read("script.json", Script)
    rounds = int(ep.show.retries.get("segment_rewrite_rounds", 2))
    cache: dict = {}  # unchanged segments are not re-checked between rewrite rounds
    checks = run_checks(ep, script, cache)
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
        checks = run_checks(ep, script, cache)
    dropped = []
    for seg in script.segments:
        if any(i.segment == seg.id and i.severity == "error" for i in checks.issues):
            ep.log.warning(f"[S6] {seg.id} still failing after {rounds} rewrites; turning it into silence")
            seg.type, seg.text, seg.card_refs = "silence", "", []
            dropped.append(seg.id)
    ep.write("script.json", script)
    out = run_checks(ep, script, cache)
    data = out.model_dump()
    data.update({"rewrites": history, "dropped_to_silence": dropped})
    ep.write("checks.json", data)
