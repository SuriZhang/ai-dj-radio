"""S9 audio checks on the finished mix. ASR read-back against the script arrives in M5."""
from __future__ import annotations

import re
import subprocess

from ..mix.render import automation_gain
from ..schemas import EpisodeInput, Timeline

import numpy as np


def silences(wav, min_s: float = 3.0, db: float = -50) -> list[tuple[float, float]]:
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af", f"silencedetect=n={db}dB:d={min_s}",
                           "-f", "null", "-"], capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", proc.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", proc.stderr)]
    return list(zip(starts, ends))


def unplanned_silences(tl: Timeline, found: list[tuple[float, float]], edge: float = 0.5
                       ) -> list[tuple[float, float]]:
    """Detected silences during which the timeline has a clip that should be audible."""
    return [(a, b) for a, b in found
            if any(c.start < b - edge and c.end > a + edge for c in tl.clips)]


def voice_over_music_issues(tl: Timeline, min_duck_db: float = 8.0) -> list[str]:
    music = [c for c in tl.clips if c.track == "music"]
    autos = [a for a in tl.automation if a.track == "music"]
    out = []
    for v in (c for c in tl.clips if c.track == "voice"):
        ts = np.linspace(v.start + 0.2, v.end - 0.2, 8)
        for t in ts:
            if any(m.start + m.fade_in <= t <= m.end - m.fade_out for m in music):
                g = automation_gain(autos, np.array([t]))[0] if autos else 0.0
                if -g < min_duck_db:
                    out.append(f"{v.id} at {t:.1f}s: music only {g:.1f} dB under voice")
                    break
    return out


def run(ep) -> None:
    tl = ep.read("timeline.json", Timeline)
    stats = ep.read_json("mix/render_stats.json")
    inp = ep.read("input.json", EpisodeInput)
    ln = ep.show.mix["loudness"]
    issues = []
    lo, hi = inp.target_minutes
    minutes = tl.duration / 60
    if not lo <= minutes <= hi:
        issues.append({"check": "duration", "severity": "warn", "message": f"{minutes:.1f} min, target {lo}-{hi}"})
    if abs(stats["output_lufs"] - ln["target_lufs"]) > 1.0:
        issues.append({"check": "loudness", "severity": "error",
                       "message": f"{stats['output_lufs']} LUFS, target {ln['target_lufs']}±1"})
    if stats.get("output_tp", -99) > ln["true_peak_db"] + 0.5:
        issues.append({"check": "true_peak", "severity": "error", "message": f"true peak {stats['output_tp']} dBTP"})
    # silences we did not plan: something on the timeline should be sounding there
    # (a dry talk with a written [pause:4] has no clip in the gap, so it is not flagged)
    for a, b in unplanned_silences(tl, silences(ep.p("mix/episode.wav"))):
        if a > 1.0 and b < tl.duration - 1.0:
            issues.append({"check": "silence", "severity": "error", "message": f"{b - a:.1f}s silence at {a:.1f}s"})
    for msg in voice_over_music_issues(tl):
        issues.append({"check": "voice_clarity", "severity": "error", "message": msg})
    errors = [i for i in issues if i["severity"] == "error"]
    report = {
        "duration_min": round(minutes, 2), "loudness": stats, "issues": issues, "passed": not errors,
        "strategies": sorted({p["strategy"] for p in tl.placements}),
        "todo": "M5: ASR read-back of each TTS chunk vs script, pronunciation dictionary"}
    ep.write("mix/audio_checks.last.json", report)  # kept even when the stage fails, for debugging
    ep.write("audio_checks.json", report)
    for i in issues:
        ep.log.warning(f"[S9] {i['severity']}: {i['check']} {i['message']}")
    if errors:
        # never render or package audio the checks rejected
        raise RuntimeError(f"{len(errors)} audio check error(s): "
                           + "; ".join(f"{i['check']}: {i['message']}" for i in errors[:5]))
