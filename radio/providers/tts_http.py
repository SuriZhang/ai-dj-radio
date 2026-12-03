"""HTTP TTS adapters: Fish Audio (default host voice), Doubao Seed-TTS 3.0, MiniMax speech-2.8.

These take text whose neutral markers were already translated (see markers.py).
Endpoints and fields follow experiments/E7-tts/tts-api-comparison.md; real calls are exercised in M5.
"""
from __future__ import annotations

import base64
import json
import os
import uuid
from pathlib import Path

import requests

from ..audio import probe_duration
from .base import TTSResult


def _key(cfg: dict, default_env: str) -> str:
    env = cfg.get("api_key_env", default_env)
    val = os.environ.get(env)
    if not val:
        raise RuntimeError(f"missing {env} in environment/.env")
    return val


class FishTTS:
    marker_kind = "fish"

    def __init__(self, name: str, cfg: dict):
        self.name, self.cfg = name, cfg

    def synthesize(self, text: str, out_path: Path, voice: dict) -> TTSResult:
        headers = {"Authorization": f"Bearer {_key(self.cfg, 'FISH_API_KEY')}",
                   # without an explicit model header Fish silently falls back to s2.1-pro
                   "model": voice.get("model", self.cfg.get("model", "s3-pro")),
                   "Content-Type": "application/json"}
        body = {"text": text, "format": "mp3", "mp3_bitrate": 192, "normalize": True,
                "reference_id": voice["voice_id"],
                "prosody": {"speed": voice.get("speed", 1.0), "volume": voice.get("volume_db", 0)}}
        r = requests.post(self.cfg.get("url", "https://api.fish.audio/v1/tts"), headers=headers,
                          data=json.dumps(body), timeout=180)
        r.raise_for_status()
        Path(out_path).write_bytes(r.content)
        return TTSResult(out_path, probe_duration(out_path), len(text.encode("utf-8")))


class MiniMaxTTS:
    marker_kind = "minimax"

    def __init__(self, name: str, cfg: dict):
        self.name, self.cfg = name, cfg

    def synthesize(self, text: str, out_path: Path, voice: dict) -> TTSResult:
        group = os.environ.get(self.cfg.get("group_id_env", "MINIMAX_GROUP_ID"), "")
        url = self.cfg.get("url", "https://api.minimax.chat/v1/t2a_v2") + (f"?GroupId={group}" if group else "")
        body = {
            "model": voice.get("model", self.cfg.get("model", "speech-2.8-hd")),
            "text": text, "stream": False,
            "text_normalization_mode": "quality",
            "voice_setting": {"voice_id": voice["voice_id"], "speed": voice.get("speed", 1.0),
                              "vol": voice.get("vol", 1.0), "pitch": voice.get("pitch", 0)},
            "audio_setting": {"sample_rate": 44100, "format": "mp3", "bitrate": 192000, "channel": 1},
        }
        if voice.get("emotion"):
            body["voice_setting"]["emotion"] = voice["emotion"]
        if voice.get("pronunciation"):
            body["pronunciation_dict"] = {"tone": voice["pronunciation"]}
        r = requests.post(url, headers={"Authorization": f"Bearer {_key(self.cfg, 'MINIMAX_API_KEY')}",
                                        "Content-Type": "application/json"}, data=json.dumps(body), timeout=180)
        r.raise_for_status()
        data = r.json()
        if (data.get("base_resp") or {}).get("status_code", 0) != 0:
            raise RuntimeError(f"minimax error: {data.get('base_resp')}")
        Path(out_path).write_bytes(bytes.fromhex(data["data"]["audio"]))
        return TTSResult(out_path, probe_duration(out_path), len(text))


class DoubaoTTS:
    marker_kind = "doubao"

    def __init__(self, name: str, cfg: dict):
        self.name, self.cfg = name, cfg

    def synthesize(self, text: str, out_path: Path, voice: dict) -> TTSResult:
        # Seed-TTS 3.0 HTTP (unidirectional). Response is JSON lines with base64 audio chunks.
        headers = {"X-Api-App-Id": os.environ.get(self.cfg.get("app_id_env", "DOUBAO_APP_ID"), ""),
                   "X-Api-Access-Key": _key(self.cfg, "DOUBAO_ACCESS_KEY"),
                   "X-Api-Resource-Id": self.cfg.get("resource_id", "seed-tts-3.0"),
                   "X-Api-Request-Id": str(uuid.uuid4()), "Content-Type": "application/json"}
        body = {"user": {"uid": "radio"},
                "req_params": {"text": text, "speaker": voice["voice_id"],
                               "audio_params": {"format": "mp3", "sample_rate": 44100,
                                                "speech_rate": int((voice.get("speed", 1.0) - 1) * 100)}}}
        if voice.get("instructions"):
            body["req_params"]["additions"] = json.dumps({"voice_settings": {"instructions": voice["instructions"]}})
        r = requests.post(self.cfg.get("url", "https://openspeech.bytedance.com/api/v3/tts/unidirectional"),
                          headers=headers, data=json.dumps(body), stream=True, timeout=180)
        r.raise_for_status()
        audio = bytearray()
        for line in r.iter_lines():
            if not line:
                continue
            msg = json.loads(line)
            if msg.get("data"):
                audio += base64.b64decode(msg["data"])
            if msg.get("code") not in (None, 0, 20000000):
                raise RuntimeError(f"doubao error: {msg}")
        Path(out_path).write_bytes(bytes(audio))
        return TTSResult(out_path, probe_duration(out_path), len(text))
