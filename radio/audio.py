"""Small audio helpers on numpy + ffmpeg (pydub needs audioop, removed in Python 3.13)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

SR = 44100


def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def decode(path: Path, sr: int = SR) -> np.ndarray:
    """Decode any file ffmpeg reads to float32 stereo, shape (n, 2)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def write_wav(path: Path, data: np.ndarray, sr: int = SR) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = np.asarray(data, dtype=np.float32)
    if data.ndim == 1:
        data = np.stack([data, data], axis=1)
    proc = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(sr), "-i", "-",
                           "-c:a", "pcm_s16le", str(path)], input=data.tobytes(), capture_output=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode())
    return path


def lufs(data: np.ndarray, sr: int = SR) -> float:
    import pyloudnorm as pyln

    if len(data) < sr * 0.5:
        return -70.0
    v = pyln.Meter(sr).integrated_loudness(data.astype(np.float64))
    return float(v) if np.isfinite(v) else -70.0


def db_to_gain(db):
    return np.power(10.0, np.asarray(db) / 20.0)


def rms_envelope(mono: np.ndarray, sr: int = SR, win_s: float = 0.1) -> np.ndarray:
    hop = int(sr * win_s)
    n = len(mono) // hop
    if n == 0:
        return np.zeros(0)
    frames = mono[: n * hop].reshape(n, hop)
    return 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)
