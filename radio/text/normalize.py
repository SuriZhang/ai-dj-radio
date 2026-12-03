"""Our own text normalization before any TTS (so switching providers doesn't change readings).

- strip '@' before names (MiniMax read it as 艾特; tts-findings)
- remove bracketed asides （…）/(…) that aren't markers
- years -> 一九九九年; other integers -> 汉字 (e.g. 2 -> 两 before measure words)
"""
from __future__ import annotations

import re

DIG = "零一二三四五六七八九"


def year_to_hanzi(y: str) -> str:
    return "".join(DIG[int(c)] for c in y)


def int_to_hanzi(n: int) -> str:
    if n == 0:
        return "零"
    units = [(100000000, "亿"), (10000, "万"), (1000, "千"), (100, "百"), (10, "十")]

    def under_10000(x: int) -> str:
        s, zero = "", False
        for val, name in [(1000, "千"), (100, "百"), (10, "十")]:
            d = x // val
            x %= val
            if d:
                if zero:
                    s += "零"
                    zero = False
                s += DIG[d] + name
            elif s:
                zero = True
        if x:
            if zero:
                s += "零"
            s += DIG[x]
        return s

    out = ""
    for val, name in [(100000000, "亿"), (10000, "万")]:
        if n >= val:
            out += under_10000(n // val) + name
            n %= val
            if 0 < n < val // 10:
                out += "零"
    out += under_10000(n)
    if out.startswith("一十"):
        out = out[1:]
    return out


MEASURE = "首张个位次年岁种块件部"


def normalize_for_tts(text: str) -> str:
    t = re.sub(r"@\s*", "", text)
    # drop parenthetical asides but keep our [markers]
    t = re.sub(r"（[^）]*）|\([^)]*\)", "", t)
    t = re.sub(r"(\d{4})\s*年", lambda m: year_to_hanzi(m.group(1)) + "年", t)
    t = re.sub(r"(?<!\d)(\d)0\s*年代", lambda m: DIG[int(m.group(1))] + "十年代", t)
    t = re.sub(r"(?<![\d.])2(?=[" + MEASURE + "])", "两", t)
    t = re.sub(r"(?<![\d.:\[])(\d+)(?![\d.]*\])", lambda m: int_to_hanzi(int(m.group(1))), t)
    return re.sub(r"\s{2,}", " ", t).strip()
