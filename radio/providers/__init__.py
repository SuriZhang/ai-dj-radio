"""Provider registry: resolves roles to backends from providers.yaml.

Code asks for `providers.llm("writer")`; which vendor/model answers is config only.
"""
from __future__ import annotations

import importlib
import json
import re
import time
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from ..cost import BudgetExceeded
from .base import LLMResult

T = TypeVar("T", bound=BaseModel)

# kind -> "module:Class". Adapters are imported lazily so optional SDKs stay optional.
LLM_KINDS = {
    "anthropic": "radio.providers.llm_anthropic:AnthropicLLM",
    "openai_compat": "radio.providers.llm_openai_compat:OpenAICompatLLM",
    "mock": "radio.providers.mock:MockLLM",
}
TTS_KINDS = {
    "fish": "radio.providers.tts_http:FishTTS",
    "doubao": "radio.providers.tts_http:DoubaoTTS",
    "minimax": "radio.providers.tts_http:MiniMaxTTS",
    "mock": "radio.providers.mock:MockTTS",
}
MUSIC_KINDS = {
    "meta.mock": "radio.providers.mock:MockMusicMeta",
    "source.mock": "radio.providers.mock:MockMusicSource",
    "lyrics.mock": "radio.providers.mock:MockLyrics",
    "lyrics.none": "radio.providers.mock:NoLyrics",
    "cover.mock": "radio.providers.mock:MockCover",
    "cover.none": "radio.providers.mock:NoCover",
    "meta.musicbrainz": "radio.providers.music:MusicBrainzMeta",
    "source.ytdlp": "radio.providers.music:YtDlpSource",
    "lyrics.lrclib": "radio.providers.music:LRCLibLyrics",
    "cover.coverartarchive": "radio.providers.music:CoverArtArchive",
}


def _load(path: str):
    mod, cls = path.split(":")
    return getattr(importlib.import_module(mod), cls)


class IncompleteOutput(RuntimeError):
    """The model stopped at max_tokens or returned no text."""


class ProviderError(RuntimeError):
    pass


class BoundLLM:
    """An LLM bound to a role: handles fallback chain, cost logging, JSON validation + one repair."""

    def __init__(self, registry: "Providers", role: str, chain: list[dict]):
        self.registry, self.role, self.chain = registry, role, chain

    @property
    def structured_mode(self) -> str:
        """direct | two_step (see radio/structured.py). Set per role in providers.yaml."""
        return str(self.chain[0].get("structured", "direct"))

    def complete(self, system: str, user: str, *, stage: str, json_mode: bool = False,
                 max_tokens: int | None = None, context: dict | None = None) -> LLMResult:
        last_err: Exception | None = None
        for entry in self.chain:
            try:
                backend = self.registry._llm_backend(entry["provider"])
            except Exception as e:  # noqa: BLE001 - missing SDK or key: try the next provider in the chain
                last_err = e
                self.registry.episode.log.warning(f"[{stage}] {self.role}: cannot start {entry['provider']}: {e}")
                continue
            opts = dict(entry.get("options", {}))
            opts["role"] = self.role
            opts["context"] = context or {}
            limit = max_tokens or int(entry.get("max_tokens", 16000))
            cap = int(entry.get("max_tokens_cap", max(limit, 64000)))
            for attempt in range(int(entry.get("retries", 2)) + 1):
                self.registry.episode.cost.check(stage=stage, role=self.role, provider=entry["provider"])
                try:
                    res = backend.complete(system=system, user=user, model=entry.get("model", ""),
                                           max_tokens=limit, json_mode=json_mode, options=opts)
                    self._record(stage, entry, res)
                    if res.truncated or not res.text.strip():
                        # a cut-off or empty reply is never usable; give the next attempt more room
                        grown = min(limit * 2, cap)
                        raise IncompleteOutput(
                            f"{'cut off' if res.truncated else 'empty reply'} at max_tokens={limit}"
                            + (f"; retrying with {grown}" if grown > limit else ""))
                    return res
                except BudgetExceeded:
                    raise
                except IncompleteOutput as e:
                    last_err = e
                    limit = min(limit * 2, cap)
                    self.registry.episode.log.warning(
                        f"[{stage}] {self.role} via {entry['provider']} attempt {attempt + 1}: {e}")
                except Exception as e:  # noqa: BLE001 - provider SDKs raise many types
                    last_err = e
                    self.registry.episode.log.warning(
                        f"[{stage}] {self.role} via {entry['provider']} attempt {attempt + 1} failed: {e}")
                    time.sleep(min(2 ** attempt, 8) if entry["provider"] != "mock" else 0)
        raise ProviderError(f"all providers failed for role {self.role}: {last_err}")

    def complete_json(self, system: str, user: str, model_cls: type[T], *, stage: str,
                      context: dict | None = None, max_tokens: int | None = None) -> T:
        schema = json.dumps(model_cls.model_json_schema(), ensure_ascii=False)
        sys2 = system + "\n\n# 输出格式\n只输出一个 JSON 对象，不要 Markdown 代码块，符合这个 JSON Schema：\n" + schema
        res = self.complete(sys2, user, stage=stage, json_mode=True, context=context, max_tokens=max_tokens)
        try:
            return model_cls.model_validate(_extract_json(res.text))
        except (ValidationError, ValueError) as e:
            repair = (f"{user}\n\n# 上一次的输出没有通过校验\n错误：{e}\n上一次的输出：\n{res.text}\n"
                      "请修正后重新输出完整的 JSON。")
            res2 = self.complete(sys2, repair, stage=stage, json_mode=True, context=context, max_tokens=max_tokens)
            return model_cls.model_validate(_extract_json(res2.text))

    def _record(self, stage: str, entry: dict, res: LLMResult) -> None:
        price = self.registry.llm_price(entry["provider"], entry.get("model", ""))
        usd = (res.input_tokens * price.get("input", 0) + res.output_tokens * price.get("output", 0)
               + res.cache_read_tokens * price.get("cache_read", price.get("input", 0) * 0.1)
               + res.cache_write_tokens * price.get("cache_write", price.get("input", 0) * 1.25)) / 1e6
        self.registry.episode.cost.record(
            stage=stage, role=self.role, provider=entry["provider"], model=res.model or entry.get("model", ""),
            usd=usd, units={"in": res.input_tokens, "out": res.output_tokens,
                            "cache_read": res.cache_read_tokens, "cache_write": res.cache_write_tokens})


def _extract_json(text: str) -> Any:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise ValueError("no JSON object found")
    return json.loads(text[start:])


class Providers:
    def __init__(self, cfg: dict, episode):
        self.cfg = cfg
        self.episode = episode
        self._llm_cache: dict[str, Any] = {}
        self._other: dict[str, Any] = {}

    # ---------- LLM ----------
    def llm(self, role: str) -> BoundLLM:
        roles = (self.cfg.get("llm") or {}).get("roles") or {}
        if role not in roles:
            raise ProviderError(f"no LLM configured for role '{role}' in providers.yaml")
        entry = roles[role]
        chain = [entry] + [self._parse_fallback(f) for f in entry.get("fallback", [])]
        return BoundLLM(self, role, chain)

    @staticmethod
    def _parse_fallback(f) -> dict:
        if isinstance(f, dict):
            return f
        provider, _, model = str(f).partition("/")
        return {"provider": provider, "model": model}

    def _llm_backend(self, provider: str):
        if provider not in self._llm_cache:
            pcfg = ((self.cfg.get("llm") or {}).get("providers") or {}).get(provider, {"kind": provider})
            kind = pcfg.get("kind", provider)
            if kind not in LLM_KINDS:
                raise ProviderError(f"unknown LLM kind '{kind}' for provider '{provider}'")
            self._llm_cache[provider] = _load(LLM_KINDS[kind])(provider, pcfg)
        return self._llm_cache[provider]

    def llm_price(self, provider: str, model: str) -> dict:
        pcfg = ((self.cfg.get("llm") or {}).get("providers") or {}).get(provider, {})
        return (pcfg.get("prices") or {}).get(model, {})  # USD per 1M tokens

    # ---------- TTS ----------
    def tts(self, voice_role: str = "host"):
        """Returns (backend, voice_cfg, provider_name). Voices are per role (host, host_b ...)."""
        tcfg = self.cfg.get("tts") or {}
        vcfg = (tcfg.get("voices") or {}).get(voice_role) or tcfg.get("default")
        if not vcfg:
            raise ProviderError(f"no TTS voice configured for '{voice_role}'")
        provider = vcfg["provider"]
        key = f"tts:{provider}"
        if key not in self._other:
            pcfg = (tcfg.get("providers") or {}).get(provider, {"kind": provider})
            kind = pcfg.get("kind", provider)
            if kind not in TTS_KINDS:
                raise ProviderError(f"unknown TTS kind '{kind}'")
            self._other[key] = _load(TTS_KINDS[kind])(provider, pcfg)
        return self._other[key], vcfg, provider

    def tts_price(self, provider: str) -> float:
        pcfg = ((self.cfg.get("tts") or {}).get("providers") or {}).get(provider, {})
        return float(pcfg.get("usd_per_1k_chars", 0.0))

    # ---------- music (S2) ----------
    def music(self, slot: str):
        """slot in {meta, source, lyrics, cover}."""
        mcfg = (self.cfg.get("music") or {}).get(slot) or {"kind": "mock"}
        kind = f"{slot}.{mcfg.get('kind', 'mock')}"
        key = f"music:{kind}"
        if key not in self._other:
            path = MUSIC_KINDS.get(kind) or mcfg.get("class")
            if not path:
                raise ProviderError(f"unknown music backend '{kind}' ")
            self._other[key] = _load(path)(mcfg, self.episode)
        return self._other[key]
