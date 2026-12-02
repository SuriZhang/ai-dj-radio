"""Loading show.yaml and providers.yaml.

Vendor and model names live only in providers.yaml (and .env for keys). Code refers to roles.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path | None = None) -> None:
    """Minimal .env loader (no dependency). Existing env vars win."""
    path = path or REPO_ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


DEFAULT_MIX: dict[str, Any] = {
    "placement_order": ["over_intro", "split", "over_outro", "standalone_bed"],
    "allowed_placements_by_segment": {
        "cold_open": ["standalone_bed", "over_intro"],
        "bridge": ["over_intro", "split", "over_outro", "standalone_bed"],
        "back_announce": ["over_outro", "standalone_bed"],
        "talk": ["standalone_bed", "standalone_dry"],
        "sign_off": ["over_outro", "standalone_bed"],
        "silence": ["silence"],
    },
    "intro_safety_margin_s": 1.0,
    "outro_lead_s": 0.6,
    "voice_gap_s": 0.4,  # pause between chunks / segments in one voice block
    "standalone_pad_s": 0.8,
    "duck": {"depth_db": -14, "attack_ms": 300, "release_ms": 800},
    "bed": {"source": "neighbor_intro_loop", "level_lufs": -32, "fade_s": 1.5},
    "crossfade_ms": {"default": 1500},
    "song_fade_out_ms": 2000,
    "loudness": {"target_lufs": -16, "true_peak_db": -1, "source_lufs": -16},
    "voice_gain_db": 0.0,
}


class ShowConfig:
    def __init__(self, show_dir: Path):
        self.dir = Path(show_dir)
        raw = load_yaml(self.dir / "show.yaml")
        self.raw = raw
        self.name: str = raw.get("name", self.dir.name)
        self.mix: dict = deep_merge(DEFAULT_MIX, raw.get("mix", {}))
        self.visual: dict = raw.get("visual", {})
        self.tts: dict = raw.get("tts", {})
        self.text: dict = raw.get("text", {})
        self.publish: dict = raw.get("publish", {})
        self.retries: dict = raw.get("retries", {"song_replace_rounds": 2, "segment_rewrite_rounds": 2})
        persona = self.dir / "persona.md"
        self.persona = persona.read_text(encoding="utf-8") if persona.exists() else ""

    def path(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else (REPO_ROOT / p)


def load_providers(path: Path | None = None) -> dict:
    """providers.yaml, falling back to the offline profile when no real config exists."""
    path = Path(path) if path else REPO_ROOT / "config" / "providers.yaml"
    if not path.exists():
        path = REPO_ROOT / "config" / "providers.offline.yaml"
    return load_yaml(path)
