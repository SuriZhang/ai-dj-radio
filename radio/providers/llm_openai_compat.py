"""OpenAI-compatible chat completions (DeepSeek, Qwen/DashScope, Doubao/Ark, OpenAI, local servers).

Which vendor is decided by base_url + api_key_env in providers.yaml.
"""
from __future__ import annotations

import os

from .base import LLMResult


class OpenAICompatLLM:
    def __init__(self, name: str, cfg: dict):
        from openai import OpenAI  # optional dependency

        self.name = name
        self.cfg = cfg
        self.client = OpenAI(api_key=os.environ.get(cfg.get("api_key_env", ""), "EMPTY"),
                             base_url=cfg.get("base_url"))

    def complete(self, *, system: str, user: str, model: str, max_tokens: int, json_mode: bool,
                 options: dict) -> LLMResult:
        kwargs = {}
        if json_mode and self.cfg.get("supports_json_mode", True):
            kwargs["response_format"] = {"type": "json_object"}
        for k in ("temperature", "top_p"):
            if k in options:
                kwargs[k] = options[k]
        resp = self.client.chat.completions.create(
            model=model, max_tokens=max_tokens,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kwargs)
        u = resp.usage
        cached = 0
        details = getattr(u, "prompt_tokens_details", None)
        if details is not None:
            cached = getattr(details, "cached_tokens", 0) or 0
        choice = resp.choices[0]
        return LLMResult(text=choice.message.content or "", truncated=choice.finish_reason == "length",
                         input_tokens=(u.prompt_tokens - cached) if u else 0,
                         output_tokens=u.completion_tokens if u else 0,
                         cache_read_tokens=cached, model=resp.model)
