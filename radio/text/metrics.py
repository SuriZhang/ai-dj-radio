"""Countable signals for host scripts (ported from radio-host-research/experiments/metrics.py).

Only an aid: these numbers never replace the listener and director reviews.
Works on the skill's own layout (segments start with 【第N段…】) or on a list of segment texts.
"""
from __future__ import annotations

import collections
import re

MARKERS = {
    "升华/泛化": ["每一个", "每个人", "愿你", "愿每", "总会", "都会好", "终将", "人生", "生活总", "也许", "或许"],
    "替听众设想处境": ["你一定", "此刻的你", "你现在是不是", "你是不是也", "正在路上的你", "屏幕前", "收音机前的你"],
    "模板称呼/套话": ["亲爱的", "宝贝", "朋友们", "听众朋友", "你知道吗", "嗯……", "温暖", "治愈", "陪伴"],
    "自问自答": ["？那", "吗？其实", "呢？其实"],
    "TTS不友好": ["哈，", "嗯", "……", "（", "("],
    "模板句型": ["我不问", "只问一件", "帮我问问", "告诉我一声"],
}


def split_segments(text: str) -> list[str]:
    parts = re.split(r"【第\s*\d+\s*段[^】]*】", text)
    return [p.strip() for p in parts[1:] if p.strip()]


def _ngrams(s: str, n: int = 6) -> set[str]:
    s = re.sub(r"[\s，。！？、“”‘’：；…—《》（）()\-]", "", s)
    return {s[i:i + n] for i in range(len(s) - n + 1)}


def report(text_or_segments, chars_per_sec: float = 4.2) -> dict:
    segs = split_segments(text_or_segments) if isinstance(text_or_segments, str) else list(text_or_segments)
    full = "\n".join(segs)
    lens = [len(re.sub(r"\s", "", s)) for s in segs]
    counts = collections.Counter(g for s in segs for g in _ngrams(s))
    repeated = sorted(g for g, c in counts.items() if c >= 3)
    markers = {k: {w: full.count(w) for w in ws if full.count(w)} for k, ws in MARKERS.items()}
    return {
        "segments": len(segs),
        "chars": sum(lens),
        "chars_per_segment": lens,
        "mean_sec": round(sum(lens) / max(1, len(lens)) / chars_per_sec, 1),
        "markers": {k: sum(v.values()) for k, v in markers.items()},
        "marker_hits": markers,
        "repeated_6grams": len(repeated),
        "repeated_examples": repeated[:12],
        "openings": [s[:10].replace("\n", " ") for s in segs],
        "endings": [s[-14:].replace("\n", " ") for s in segs],
    }
