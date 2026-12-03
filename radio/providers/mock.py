"""Offline providers: let the whole pipeline run with no network and no API keys.

Used by tests and `radio demo`. Output is deterministic (seeded by text/title hashes).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Optional

import numpy as np

from ..audio import SR, write_wav
from ..schemas import LyricLine, SongRef
from .base import AudioCandidate, LLMResult, MetaMatch, TTSResult


def _seed(*parts) -> int:
    return int(hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


# ---------------------------------------------------------------- LLM
class MockLLM:
    """Role-aware canned answers built from the `context` the stage passes in."""

    def __init__(self, name: str, cfg: dict):
        self.name, self.cfg = name, cfg

    def complete(self, *, system, user, model, max_tokens, json_mode, options) -> LLMResult:
        role, ctx = options.get("role"), options.get("context") or {}
        fn = getattr(self, f"_{role}", None)
        if fn is None:
            raise RuntimeError(f"mock LLM has no behaviour for role {role}")
        out = fn(ctx)
        text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        return LLMResult(text=text, input_tokens=len(system + user) // 2, output_tokens=len(text) // 2,
                         model="mock")

    def _planner(self, ctx: dict):
        inp = ctx["input"]
        exclude = {(s["title"], s["artist"]) for s in ctx.get("exclude", [])}
        songs = [s for s in inp.get("seed_songs", []) if (s["title"], s["artist"]) not in exclude]
        k = 0
        while len(songs) < inp.get("n_songs", 6):
            k += 1
            cand = {"title": f"示例歌曲 {k}", "artist": f"示例歌手 {k % 3 + 1}", "year": 1990 + k}
            if (cand["title"], cand["artist"]) not in exclude:
                songs.append(cand)
        songs = songs[: inp.get("n_songs", 6)]
        n = len(songs)
        sections = [{"id": "sec_01", "title": "从哪里开始"}, {"id": "sec_02", "title": "中间发生了什么"},
                    {"id": "sec_03", "title": "后来"}]
        sec_of = lambda i: sections[min(2, i * 3 // max(n, 1))]["id"]  # noqa: E731
        tracks = [dict(s, id=f"trk_{i + 1:02d}", why="示例", section=sec_of(i)) for i, s in enumerate(songs)]
        segs = [{"id": "seg_00", "type": "cold_open", "after_track": None, "before_track": 0,
                 "target_sec": 25, "section": sec_of(0), "brief": "开场：提出本期的问题"}]
        # vary lengths so several placement strategies get exercised
        pattern = [(5, "bridge"), (0, "silence"), (40, "talk"), (12, "bridge"), (24, "bridge"), (5, "back_announce")]
        for i in range(n - 1):
            sec, typ = pattern[i % len(pattern)]
            segs.append({"id": f"seg_{i + 1:02d}", "type": typ, "after_track": i, "before_track": i + 1,
                         "target_sec": sec, "section": sec_of(i + 1), "brief": ""})
        segs.append({"id": f"seg_{n:02d}", "type": "sign_off", "after_track": n - 1, "before_track": None,
                     "target_sec": 12, "section": sec_of(n - 1), "brief": "收尾"})
        return {"title": f"{inp.get('topic') or '示例节目'}", "question": "这些歌之间到底有什么关系？",
                "sections": sections, "tracks": tracks, "segments": segs, "claims_to_verify": []}

    def _writer(self, ctx: dict):
        if "case" in ctx and "batch_from" in ctx:  # batched regress: two segments a call, four in all
            k = ctx["batch_from"]
            out = "".join(f"【第{i}段｜分批】\n这是 {ctx['case']} 分批写的第 {i} 段。\n\n" for i in range(k, k + 2))
            return out + ("【全文完】" if k + 1 >= 4 else "")
        if "case" in ctx:  # `radio regress`: free text in the skill's own layout
            return (f"【第1段｜开场｜无 → 第一首】\n这里是回归测试 {ctx['case']} 的第 {ctx.get('sample', 0) + 1} 份。\n\n"
                    "【第2段｜第一首 → 第二首】\n刚才那首歌放完了。下一首。\n")
        plan, songs, brief = ctx["plan"], ctx["songs"], ctx.get("brief", {})
        only = set(ctx.get("only_segments") or [])
        out = []
        for sp in plan["segments"]:
            if only and sp["id"] not in only:
                continue
            if sp["type"] == "silence":
                out.append({**sp, "text": "", "card_refs": []})
                continue
            nxt = songs[sp["before_track"]] if sp.get("before_track") is not None else None
            prv = songs[sp["after_track"]] if sp.get("after_track") is not None else None
            target = int(sp.get("target_sec", 10) * 4.2)
            refs = []
            fact = ""
            if nxt and brief.get(nxt["id"]):
                fact = brief[nxt["id"]][0]["text"] + "。"
                refs.append(brief[nxt["id"]][0]["id"])
            intro = f"接下来是{nxt['artist']}的《{nxt['title']}》。" if nxt else ""
            back = f"刚才这首是{prv['artist']}的《{prv['title']}》。" if prv else ""
            filler = "这一段先把时间线理清楚，谁在什么时候写了什么，后来又被谁唱出来。"
            if target <= 40:  # short: just the essentials
                text = (back if sp["type"] in ("back_announce", "sign_off") else intro) or back
                refs = []
            else:
                # medium bridges: short back-announce, long pause, then the rest -> the mixer can split
                # them over the previous outro and the next intro
                medium = target < 90
                head = back + ("[pause:2]" if medium else "[pause:0.4]")
                body = fact
                while len(head + body + intro) < target - len(filler) // 2:
                    body = filler + body
                text = head + body + intro
            out.append({**sp, "text": text, "card_refs": refs, "placement_hint": None})
        return {"segments": out}

    def _extractor(self, ctx: dict):
        # two_step mode: the mock "draft" is already the JSON the original role would return
        return getattr(self, f"_{ctx['convert_from']}")(ctx)

    def _checker(self, ctx: dict):
        # flags sentences containing the test marker 【空话】 so tests can drive the rewrite loop
        text = (ctx.get("segment") or {}).get("text", "")
        bad = [s for s in re.split(r"(?<=[。！？])", text) if "空话" in s]
        return {"issues": [{"sentence": s, "kind": "generic", "detail": "换成别的歌也成立"} for s in bad]}

    def _judge(self, ctx: dict):
        labels = sorted(ctx.get("labels", []))
        return {"perspective": ctx["perspective"], "ranking": labels, "reasons": "mock",
                "versions": [{"label": x, "scores": {"D1": 3}, "notes": ""} for x in labels]}

    def _translator(self, ctx: dict):
        return {"lines": [f"（译）{t}" for t in ctx.get("lines", [])]}


# ---------------------------------------------------------------- TTS
class MockTTS:
    """Speech-shaped noise bursts; duration = chars / cps."""
    marker_kind = "plain"

    def __init__(self, name: str, cfg: dict):
        self.name, self.cfg = name, cfg

    def synthesize(self, text: str, out_path: Path, voice: dict) -> TTSResult:
        cps = float(self.cfg.get("chars_per_sec", 4.2))
        n_chars = max(1, len([c for c in text if not c.isspace()]))
        dur = max(0.6, n_chars / cps)
        rng = np.random.default_rng(_seed(text))
        t = np.arange(int(dur * SR)) / SR
        syll = 0.5 + 0.5 * np.sin(2 * math.pi * 4.0 * t) ** 2  # ~4 syllables/s
        f0 = 140 + 20 * np.sin(2 * math.pi * 0.3 * t)
        voice_sig = 0.25 * syll * np.sin(2 * math.pi * np.cumsum(f0) / SR)
        voice_sig += 0.02 * rng.standard_normal(len(t)) * syll
        out_path = Path(out_path).with_suffix(".wav")
        write_wav(out_path, voice_sig.astype(np.float32))
        return TTSResult(out_path, len(t) / SR, n_chars)


# ---------------------------------------------------------------- music
def _song_shape(title: str, artist: str) -> dict:
    r = np.random.default_rng(_seed(title, artist))
    intro = float(r.uniform(6, 18))
    outro = float(r.uniform(6, 16))
    vocal = float(r.uniform(28, 48))
    return {"intro": round(intro, 2), "vocal": round(vocal, 2), "outro": round(outro, 2),
            "duration": round(intro + vocal + outro, 2), "key": float(r.uniform(110, 220))}


class MockMusicMeta:
    name = "mock"

    def __init__(self, cfg: dict, episode=None):
        self.cfg = cfg
        self.missing = set(cfg.get("missing", []))  # titles that "don't exist" (tests the replace loop)

    def lookup(self, ref: SongRef) -> Optional[MetaMatch]:
        if ref.title in self.missing:
            return None
        shape = _song_shape(ref.title, ref.artist)
        return MetaMatch(title=ref.title, artist=ref.artist, album=ref.album or f"{ref.title}（专辑）",
                         earliest_year=ref.year or 2000 + _seed(ref.title) % 20,
                         album_year=ref.year or 2000 + _seed(ref.title) % 20, duration=shape["duration"],
                         recording_mbid=f"mock-{_seed(ref.title, ref.artist):08x}", score=1.0)


class MockMusicSource:
    name = "mock"

    def __init__(self, cfg: dict, episode=None):
        self.cfg = cfg

    def candidates(self, ref: SongRef, expected_duration):
        shape = _song_shape(ref.title, ref.artist)
        return [AudioCandidate(url=f"mock://{ref.artist}/{ref.title}", title=f"{ref.artist} - {ref.title}",
                               channel=f"{ref.artist} - Topic", duration=shape["duration"], score=1.0)]

    def download(self, cand: AudioCandidate, out_dir: Path) -> Path:
        artist, title = cand.url[len("mock://"):].split("/", 1)
        shape = _song_shape(title, artist)
        out = Path(out_dir) / f"mock_{_seed(title, artist):08x}.wav"
        if out.exists():
            return out
        n = int(shape["duration"] * SR)
        t = np.arange(n) / SR
        k = shape["key"]
        pad = 0.12 * (np.sin(2 * math.pi * k * t) + 0.6 * np.sin(2 * math.pi * k * 1.5 * t)
                      + 0.4 * np.sin(2 * math.pi * k * 2 * t))
        beat = 0.08 * (np.sin(2 * math.pi * 2 * t) > 0.95)  # click track ~120 bpm
        lead = np.zeros(n)
        a, b = shape["intro"], shape["intro"] + shape["vocal"]
        m = (t >= a) & (t < b)
        lead[m] = 0.18 * np.sin(2 * math.pi * (k * 2 + 30 * np.sin(2 * math.pi * 0.5 * t[m])) * t[m])
        sig = pad + beat + lead
        fade = np.minimum(1, np.minimum(t / 1.0, (shape["duration"] - t) / 2.0))
        write_wav(out, (sig * fade).astype(np.float32))
        return out


class MockLyrics:
    name = "mock"

    def __init__(self, cfg: dict, episode=None):
        self.cfg = cfg

    def synced(self, title: str, artist: str, duration) -> list[LyricLine]:
        shape = _song_shape(title, artist)
        lines, t, i = [], shape["intro"], 1
        while t < shape["intro"] + shape["vocal"] - 1:
            lines.append(LyricLine(t=round(t, 2), text=f"{title} 第{i}句歌词"))
            t += 4.0
            i += 1
        return lines


class NoLyrics:
    name = "none"

    def __init__(self, cfg: dict, episode=None):
        pass

    def synced(self, title, artist, duration):
        return []


class MockCover:
    name = "mock"

    def __init__(self, cfg: dict, episode=None):
        self.cfg = cfg

    def cover(self, match: MetaMatch, out_dir: Path) -> Optional[Path]:
        from PIL import Image, ImageDraw

        out = Path(out_dir) / f"cover_{_seed(match.title, match.artist):08x}.png"
        if out.exists():
            return out
        r = np.random.default_rng(_seed(match.title, match.artist))
        c1, c2 = tuple(int(x) for x in r.integers(30, 220, 3)), tuple(int(x) for x in r.integers(30, 220, 3))
        img = Image.new("RGB", (500, 500), c1)
        d = ImageDraw.Draw(img)
        for i in range(6):
            x = int(r.integers(0, 400))
            d.ellipse([x, x // 2, x + 160, x // 2 + 160], fill=c2)
        img.save(out)
        return out


class NoCover:
    name = "none"

    def __init__(self, cfg: dict, episode=None):
        pass

    def cover(self, match, out_dir):
        return None
