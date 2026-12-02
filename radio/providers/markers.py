"""Provider-neutral delivery markers in scripts, translated per TTS provider.

The writer emits only these (see E7 tts-api-comparison):
  [pause:0.6]   explicit pause in seconds
  [laugh] [chuckle] [breath] [sigh]   non-verbal sounds (use sparingly)
  [style:soft]  delivery hint from here on (providers without inline style drop it)

Translation table: experiments/E7-tts/tts-api-comparison.md §3.

Anything else in square brackets is treated as text and flagged by S6.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MARKER_RE = re.compile(r"\[(pause:(\d+(?:\.\d+)?)|laugh|chuckle|breath|sigh|style:([^\]]{1,16}))\]")
SOUNDS = {"laugh", "chuckle", "breath", "sigh"}


@dataclass
class Token:
    kind: str  # text | pause | sound | style
    value: str


def tokenize(text: str) -> list[Token]:
    out, pos = [], 0
    for m in MARKER_RE.finditer(text):
        if m.start() > pos:
            out.append(Token("text", text[pos:m.start()]))
        body = m.group(1)
        if body.startswith("pause:"):
            out.append(Token("pause", m.group(2)))
        elif body.startswith("style:"):
            out.append(Token("style", m.group(3)))
        else:
            out.append(Token("sound", body))
        pos = m.end()
    if pos < len(text):
        out.append(Token("text", text[pos:]))
    return out


def strip_markers(text: str) -> str:
    return re.sub(r"\s{2,}", " ", MARKER_RE.sub("", text)).strip()


def unknown_brackets(text: str) -> list[str]:
    rest = MARKER_RE.sub("", text)
    return re.findall(r"\[[^\]]*\]", rest)


def _render(text: str, *, pause, sound, style) -> str:
    parts = []
    for t in tokenize(text):
        if t.kind == "text":
            parts.append(t.value)
        elif t.kind == "pause":
            parts.append(pause(float(t.value)))
        elif t.kind == "sound":
            parts.append(sound(t.value))
        else:
            parts.append(style(t.value))
    return "".join(parts).strip()


def to_fish(text: str) -> str:
    """Fish Audio s3-pro: [break]/[long-break], [laughing], free-form [style] (English)."""
    return _render(text,
                   pause=lambda s: "[break]" if s <= 0.8 else "[long-break]",
                   sound=lambda s: {"laugh": "[laughing]", "chuckle": "[chuckle]",
                                    "breath": "", "sigh": "[sighing]"}[s],
                   style=lambda s: f"[{s}]")


def to_minimax(text: str) -> str:
    """MiniMax speech-2.8: <#0.6#> pauses (never two adjacent), (laughs)-style sound tags."""
    out = _render(text,
                  pause=lambda s: f"<#{max(0.01, min(s, 99.99)):.2f}#>",
                  sound=lambda s: {"laugh": "(laughs)", "chuckle": "(chuckle)",
                                   "breath": "(breath)", "sigh": "(sighs)"}[s],
                  style=lambda s: "")
    # adjacent pauses are invalid: keep the longer one
    return re.sub(r"<#([\d.]+)#>\s*<#([\d.]+)#>",
                  lambda m: f"<#{max(float(m.group(1)), float(m.group(2))):.2f}#>", out)


def to_doubao(text: str) -> str:
    """Doubao Seed-TTS 3.0: inline [tags]; no pause tag, so short pauses become punctuation."""
    return _render(text,
                   pause=lambda s: "……" if s >= 0.5 else "，",
                   sound=lambda s: {"laugh": "[笑声]", "chuckle": "[轻笑]", "breath": "[深吸气]", "sigh": "[叹气]"}[s],
                   style=lambda s: f"[{s}]")


def to_plain(text: str) -> str:
    return _render(text, pause=lambda s: "，" if s < 0.8 else "。", sound=lambda s: "", style=lambda s: "")


TRANSLATORS = {"fish": to_fish, "minimax": to_minimax, "doubao": to_doubao, "plain": to_plain}

# Providers without second-level pauses: the TTS stage splits at pauses longer than this and
# the mixer inserts exact silence instead (tts-api-comparison §3).
EXACT_PAUSE_SUPPORT = {"minimax": True, "fish": False, "doubao": False, "plain": False}
SPLIT_PAUSE_OVER_S = 1.5


def split_long_pauses(text: str, provider_kind: str) -> list[tuple[str, float]]:
    """Returns [(text_piece, pause_after_s)]. Only splits for providers without exact pauses."""
    if EXACT_PAUSE_SUPPORT.get(provider_kind, False):
        return [(text, 0.0)]
    pieces, buf = [], ""
    for t in tokenize(text):
        if t.kind == "pause" and float(t.value) > SPLIT_PAUSE_OVER_S:
            if buf.strip():
                pieces.append((buf.strip(), float(t.value)))
            elif pieces:
                pieces[-1] = (pieces[-1][0], pieces[-1][1] + float(t.value))
            buf = ""
        elif t.kind == "pause":
            buf += f"[pause:{t.value}]"
        elif t.kind == "sound":
            buf += f"[{t.value}]"
        elif t.kind == "style":
            buf += f"[style:{t.value}]"
        else:
            buf += t.value
    if buf.strip():
        pieces.append((buf.strip(), 0.0))
    return pieces or [("", 0.0)]
