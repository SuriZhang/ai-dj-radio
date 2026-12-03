"""S7 TTS: normalize -> split (long pauses / >300 chars) -> translate markers -> synthesize (cached)."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

from ..audio import probe_duration
from ..providers.markers import TRANSLATORS, split_long_pauses, strip_markers
from ..schemas import Script, TTSFile, VoiceChunk, VoiceSegment
from ..text.normalize import normalize_for_tts

MAX_CHARS = 300


def split_sentences(text: str, limit: int = MAX_CHARS) -> list[str]:
    if len(strip_markers(text)) <= limit:
        return [text]
    sents = re.findall(r"[^。！？!?]+[。！？!?]*", text)
    out, buf = [], ""
    for s in sents:
        if buf and len(strip_markers(buf + s)) > limit:
            out.append(buf)
            buf = ""
        buf += s
    if buf:
        out.append(buf)
    return out


def chunks_for(text: str, marker_kind: str) -> list[tuple[str, float]]:
    out = []
    for piece, pause in split_long_pauses(text, marker_kind):
        parts = split_sentences(piece)
        for j, p in enumerate(parts):
            out.append((p, pause if j == len(parts) - 1 else 0.0))
    return [(t, p) for t, p in out if strip_markers(t)]


def _backend_identity(backend, cfg: dict, provider: str) -> str:
    """Everything about the backend that can change the audio (class, default model, url, ...), minus secrets."""
    pcfg = ((cfg.get("tts") or {}).get("providers") or {}).get(provider, {})
    safe = {k: v for k, v in pcfg.items()
            if not any(w in k.lower() for w in ("key", "secret", "token", "price", "usd"))}
    return f"{type(backend).__name__}:{json.dumps(safe, sort_keys=True, ensure_ascii=False, default=str)}"


def _valid_hit(cache: Path, key: str) -> Path | None:
    """A cached file counts only if it decodes; a broken one is removed so it gets synthesized again."""
    for f in cache.glob(key + ".*"):
        try:
            if probe_duration(f) > 0:
                return f
        except Exception:  # noqa: BLE001 - any decode failure means the entry is unusable
            pass
        f.unlink(missing_ok=True)
    return None


def _synthesize_into_cache(backend, sent: str, voice: dict, cache: Path, key: str):
    """Synthesize into a scratch dir and move into the cache only after the audio probes fine."""
    tmp = cache / ".partial"
    tmp.mkdir(exist_ok=True)
    for f in tmp.glob(key + ".*"):
        f.unlink()
    try:
        res = backend.synthesize(sent, tmp / f"{key}.mp3", voice)
        got = Path(res.audio_path)
        if probe_duration(got) <= 0:
            raise RuntimeError(f"TTS returned empty audio for: {sent[:40]}")
        final = cache / f"{key}{got.suffix}"
        got.replace(final)
        return final, res
    finally:
        for f in tmp.glob(key + ".*"):
            f.unlink(missing_ok=True)


def run(ep) -> None:
    script = ep.read("script.json", Script)
    backend, voice, provider = ep.providers.tts(ep.show.tts.get("voice_role", "host"))
    kind = getattr(backend, "marker_kind", "plain")
    translate = TRANSLATORS[kind]
    cache = ep.library / "tts_cache"
    cache.mkdir(parents=True, exist_ok=True)
    out_dir = ep.p("tts")
    out_dir.mkdir(exist_ok=True)
    price = ep.providers.tts_price(provider)
    backend_id = _backend_identity(backend, ep.providers.cfg, provider)
    voices = []
    for seg in script.segments:
        if seg.type == "silence" or not seg.text.strip():
            continue
        chunks = []
        # chunk the written text first so subtitles show what was written ("2004年"), then normalize for TTS
        for i, (raw, pause_after) in enumerate(chunks_for(seg.text, kind)):
            sent = translate(normalize_for_tts(raw))
            key = hashlib.md5(f"{provider}:{backend_id}:{sorted(voice.items())}:{sent}".encode()).hexdigest()
            hit = _valid_hit(cache, key)
            if hit is None:
                ep.cost.check(stage="S7", role="tts", provider=provider)
                hit, res = _synthesize_into_cache(backend, sent, voice, cache, key)
                ep.cost.record(stage="S7", role="tts", provider=provider, model=str(voice.get("model", "")),
                               usd=price * res.chars / 1000, units={"chars": res.chars})
            else:
                ep.cost.record(stage="S7", role="tts", provider=provider, cached=True, units={"chars": 0})
            dst = out_dir / f"{seg.id}_{i:02d}{hit.suffix}"
            shutil.copyfile(hit, dst)
            chunks.append(VoiceChunk(path=str(dst), duration=probe_duration(dst), text=strip_markers(raw)))
            if pause_after:
                chunks[-1].pause_after = pause_after
        voices.append(VoiceSegment(segment=seg.id, chunks=chunks))
    ep.write("tts.json", TTSFile(voices=voices))
