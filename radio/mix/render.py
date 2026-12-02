"""Renderer: timeline.json -> audio (integration-plan §5.8 ④).

Knows nothing about show types or "talk breaks"; only tracks, clips, automation.
Renders in blocks so a 40-minute episode never holds more than one block + the sources in memory.
Every source is first loudness-matched to `loudness.source_lufs`, then clip gain + automation apply,
then the whole mix gets a two-pass EBU R128 normalization (ffmpeg loudnorm).
Automation on the same track combines by taking the lowest gain at each instant.
"""
from __future__ import annotations

import json
import re
import subprocess
from collections import OrderedDict
from pathlib import Path

import numpy as np

from ..audio import db_to_gain, decode, lufs
from ..schemas import Automation, Clip, Timeline


class SourceCache:
    def __init__(self, sr: int, target_lufs: float, max_items: int = 6):
        self.sr, self.target = sr, target_lufs
        self.data: OrderedDict[str, np.ndarray] = OrderedDict()
        self.gain_db: dict[str, float] = {}
        self.max_items = max_items

    def get(self, path: str) -> np.ndarray:
        if path in self.data:
            self.data.move_to_end(path)
            return self.data[path]
        arr = decode(Path(path), self.sr)
        if path not in self.gain_db:
            measured = lufs(arr, self.sr)
            self.gain_db[path] = 0.0 if measured <= -60 else float(np.clip(self.target - measured, -30, 30))
        self.data[path] = arr
        if len(self.data) > self.max_items:
            self.data.popitem(last=False)
        return arr


def _clip_samples(clip: Clip, src: np.ndarray, sr: int, t0: int, t1: int) -> tuple[int, np.ndarray]:
    """Samples of `clip` that fall in [t0, t1) of the output; returns (out_offset, data)."""
    c0 = int(round(clip.start * sr))
    n = int(round(clip.length() * sr))
    a, b = max(t0, c0), min(t1, c0 + n)
    if a >= b:
        return 0, np.zeros((0, 2), np.float32)
    s_in = int(round(clip.src_in * sr))
    s_out = int(round((clip.src_out if clip.src_out is not None else len(src) / sr) * sr))
    s_out = min(s_out, len(src))
    local = np.arange(a - c0, b - c0)
    if clip.loop:
        span = max(1, s_out - s_in)
        idx = s_in + (local % span)
    else:
        idx = s_in + local
    valid = idx < len(src)
    data = np.zeros((len(local), 2), np.float32)
    data[valid] = src[idx[valid]]
    # fades (clip-local time)
    lt = local / sr
    env = np.ones(len(local), np.float32)
    if clip.fade_in > 0:
        env *= np.clip(lt / clip.fade_in, 0, 1)
    if clip.fade_out > 0:
        env *= np.clip((n / sr - lt) / clip.fade_out, 0, 1)
    return a - t0, data * env[:, None]


def automation_gain(autos: list[Automation], times: np.ndarray) -> np.ndarray:
    g = np.zeros(len(times))
    for au in autos:
        pts = np.array(au.points, dtype=float)
        g = np.minimum(g, np.interp(times, pts[:, 0], pts[:, 1], left=pts[0, 1], right=pts[-1, 1]))
    return g


def render(tl: Timeline, out_wav: Path, cfg: dict, block_s: float = 30.0) -> dict:
    sr = tl.sample_rate
    cache = SourceCache(sr, float(cfg["loudness"]["source_lufs"]))
    track_gain = {"voice": float(cfg.get("voice_gain_db", 0.0))}
    autos_by_track: dict[str, list[Automation]] = {}
    for a in tl.automation:
        autos_by_track.setdefault(a.track, []).append(a)
    total = int(np.ceil(tl.duration * sr))
    raw = Path(out_wav).with_suffix(".premaster.f32")
    clips = sorted(tl.clips, key=lambda c: c.start)
    peak = 0.0
    with open(raw, "wb") as fh:
        for t0 in range(0, total, int(block_s * sr)):
            t1 = min(total, t0 + int(block_s * sr))
            out = np.zeros((t1 - t0, 2), np.float32)
            times = np.arange(t0, t1) / sr
            for clip in clips:
                if clip.start * sr >= t1 or clip.end * sr <= t0:
                    continue
                src = cache.get(clip.source)
                off, data = _clip_samples(clip, src, sr, t0, t1)
                if not len(data):
                    continue
                gain = cache.gain_db[clip.source] + clip.gain_db + track_gain.get(clip.track, 0.0)
                data = data * float(db_to_gain(gain))
                autos = autos_by_track.get(clip.track)
                if autos:
                    env = db_to_gain(automation_gain(autos, times[off:off + len(data)]))
                    data = data * env[:, None].astype(np.float32)
                out[off:off + len(data)] += data
            peak = max(peak, float(np.abs(out).max(initial=0)))
            fh.write(out.astype(np.float32).tobytes())
    stats = loudnorm_two_pass(raw, Path(out_wav), sr, cfg["loudness"])
    raw.unlink(missing_ok=True)
    stats["premaster_peak"] = round(peak, 3)
    return stats


def _loudnorm_measure(raw: Path, sr: int, ln: dict) -> dict:
    f = f"loudnorm=I={ln['target_lufs']}:TP={ln['true_peak_db']}:LRA=11:print_format=json"
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ac", "2", "-ar", str(sr), "-i", str(raw),
                           "-af", f, "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.S)
    if not m:
        raise RuntimeError("loudnorm measurement failed:\n" + proc.stderr[-2000:])
    return json.loads(m.group(0))


def loudnorm_two_pass(raw: Path, out: Path, sr: int, ln: dict) -> dict:
    m = _loudnorm_measure(raw, sr, ln)
    f = (f"loudnorm=I={ln['target_lufs']}:TP={ln['true_peak_db']}:LRA=11:"
         f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
         f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true:print_format=json")
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-y", "-f", "f32le", "-ac", "2", "-ar", str(sr), "-i", str(raw),
                           "-af", f, "-ar", str(sr), "-c:a", "pcm_s16le", str(out)], capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-2000:])
    m2 = re.search(r"\{[^{}]*\"output_i\"[^{}]*\}", proc.stderr, re.S)
    second = json.loads(m2.group(0)) if m2 else {}
    return {"input_lufs": float(m["input_i"]), "output_lufs": float(second.get("output_i", "nan")),
            "output_tp": float(second.get("output_tp", "nan")), "normalization": second.get("normalization_type")}


def encode_mp3(wav: Path, mp3: Path, bitrate: str = "192k") -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-c:a", "libmp3lame", "-b:a", bitrate, str(mp3)],
                   check=True)
    return mp3
