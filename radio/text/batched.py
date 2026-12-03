"""Write a host script a few segments per call instead of the whole episode at once.

Each call sees the full show material plus every segment already written, so callbacks and
"don't repeat yourself" still work; it only caps how much one reply has to hold. Used when a
reasoning model spends its whole token budget thinking about a full episode.
"""
from __future__ import annotations

import re

from ..providers import ProviderError
from .metrics import split_segments

DONE = "【全文完】"
_HEAD = re.compile(r"【第\s*\d+\s*段[^】]*】")


def batch_note(written: str, start: int, batch: int) -> str:
    if not written:
        head = f"# 这次怎么写\n先只写第 1 到第 {batch} 段，格式照常。"
    else:
        head = (f"# 已经写好的段落（不要重写，不要重复里面的说法和开头结尾）\n{written}\n\n"
                f"# 这次怎么写\n接着写第 {start} 到第 {start + batch - 1} 段，编号接着往下，格式照常。"
                "前面埋下的悬念、提出的问题，按节目单该回收的地方回收。")
    return head + f"\n如果这一批已经写到整期最后一段，在最后单独一行写 {DONE}。"


def write_in_batches(llm, system: str, inputs: str, *, batch: int, stage: str, context: dict | None = None,
                     max_rounds: int = 12) -> str:
    written = ""
    for rnd in range(max_rounds):
        start = len(split_segments(written)) + 1
        res = llm.complete(system, f"{inputs}\n\n{batch_note(written, start, batch)}", stage=stage,
                           context=dict(context or {}, batch_from=start, batch_size=batch, round=rnd))
        text = res.text
        done = DONE in text
        text = text.replace(DONE, "").strip()
        first = _HEAD.search(text)
        new = text[first.start():] if first else ""  # drop any preamble before the first segment
        if not split_segments(new):
            # a reply with no segments before 【全文完】 leaves the script unfinished; never pass on a prefix
            raise ProviderError(f"batch {rnd + 1} (from segment {start}) returned no segments before {DONE}")
        written = (written + "\n\n" + new).strip()
        if done:
            return written
    raise ProviderError(f"no {DONE} after {max_rounds} batches")
