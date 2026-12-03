"""Song analysis for the mixer: where vocals start/end, loudness. Never read on air."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np

from ..audio import SR, decode, lufs, rms_envelope
from ..schemas import LyricLine, SongAnalysis

LAST_LINE_HOLD_S = 4.0  # an LRC line's timestamp is when it starts; assume it lasts ~4 s


def analyze(audio_path: Path, lyrics: list[LyricLine], instrumental: bool = False) -> SongAnalysis:
    data = decode(Path(audio_path))
    dur = len(data) / SR
    loud = lufs(data)
    if instrumental:
        return SongAnalysis(duration=round(dur, 3), lufs=round(loud, 2), instrumental=True)
    if lyrics:
        lines = [ln for ln in lyrics if ln.text.strip()]
        if lines:
            first = lines[0].t
            last_end = min(dur, lines[-1].t + LAST_LINE_HOLD_S)
            # cross-check with energy: if the LRC is from another edit, timestamps lie (video plan §5)
            est = energy_vocal_bounds(data)
            if est[0] is None or abs(est[0] - first) < 6.0:
                return SongAnalysis(duration=round(dur, 3), first_vocal=round(first, 2),
                                    last_vocal_end=round(last_end, 2), lufs=round(loud, 2), vocal_source="lrc")
    first, last_end = energy_vocal_bounds(data)
    return SongAnalysis(duration=round(dur, 3), first_vocal=first, last_vocal_end=last_end, lufs=round(loud, 2),
                        vocal_source="energy" if first is not None else "none")


def energy_vocal_bounds(data: np.ndarray, sr: int = SR) -> tuple[Optional[float], Optional[float]]:
    """Rough fallback without lyrics: mid-band (300–3400 Hz) energy rise over the song's own baseline.

    Conservative by design: it only needs to be good enough to keep talk off the vocals; when unsure
    it returns None and the placement layer falls back to standalone talk. Demucs-based separation
    is the planned upgrade (integration-plan §5.2.4).
    """
    mono = data.mean(axis=1)
    if len(mono) < sr * 10:
        return None, None
    spec_win = int(sr * 0.1)
    n = len(mono) // spec_win
    frames = mono[: n * spec_win].reshape(n, spec_win)
    spec = np.abs(np.fft.rfft(frames * np.hanning(spec_win), axis=1))
    freqs = np.fft.rfftfreq(spec_win, 1 / sr)
    band = spec[:, (freqs > 300) & (freqs < 3400)].sum(axis=1)
    total = spec.sum(axis=1) + 1e-9
    ratio = band / total
    smooth = np.convolve(ratio, np.ones(20) / 20, mode="same")
    base = np.percentile(smooth, 20)
    hi = np.percentile(smooth, 80)
    if hi - base < 0.05:
        return None, None
    thr = base + 0.5 * (hi - base)
    above = np.where(smooth > thr)[0]
    if not len(above):
        return None, None
    first = above[0] * 0.1
    last = (above[-1] + 1) * 0.1
    rms = rms_envelope(mono, sr)
    if len(rms) and first > len(rms) * 0.1 * 0.6:
        return None, None
    return round(float(first), 2), round(float(last), 2)
