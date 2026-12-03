"""Anthropic Messages API adapter (official SDK, imported lazily).

The skill text is the stable system prompt, so it is sent with cache_control to use prompt caching.
"""
from __future__ import annotations

import os

from .base import LLMResult


class AnthropicLLM:
    def __init__(self, name: str, cfg: dict):
        import anthropic  # optional dependency

        self.name = name
        self.cfg = cfg
        key_env = cfg.get("api_key_env", "ANTHROPIC_API_KEY")
        kwargs = {"api_key": os.environ[key_env]} if os.environ.get(key_env) else {}
        self.client = anthropic.Anthropic(**kwargs)

    def complete(self, *, system: str, user: str, model: str, max_tokens: int, json_mode: bool,
                 options: dict) -> LLMResult:
        params = {
            "model": model,
            "max_tokens": max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
        }
        effort = options.get("effort")
        if effort:
            params["output_config"] = {"effort": effort}
        with self.client.messages.stream(**params) as stream:
            msg = stream.get_final_message()
        if msg.stop_reason == "refusal":
            raise RuntimeError(f"model refused: {getattr(msg, 'stop_details', None)}")
        text = "".join(b.text for b in msg.content if b.type == "text")
        u = msg.usage
        return LLMResult(text=text, truncated=msg.stop_reason == "max_tokens", input_tokens=u.input_tokens, output_tokens=u.output_tokens,
                         cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                         cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
                         model=msg.model)
