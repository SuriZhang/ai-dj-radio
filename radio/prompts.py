"""Prompt assembly. Skill files are versioned in-repo under skills/<name>/ (vendored in M3)."""
from __future__ import annotations

import hashlib

from .config import REPO_ROOT

SKILLS = REPO_ROOT / "skills"


def skill_text(name: str) -> tuple[str, str]:
    """Returns (text, version). Version = short hash of SKILL.md + references, recorded per episode."""
    d = SKILLS / name
    main = d / "SKILL.md"
    if not main.exists():
        return "", "missing"
    parts = [main.read_text(encoding="utf-8")]
    refs = sorted((d / "references").glob("*.md")) if (d / "references").exists() else []
    for r in refs:
        parts.append(f"\n\n# 参考：{r.name}\n" + r.read_text(encoding="utf-8"))
    text = "".join(parts)
    return text, hashlib.sha1(text.encode()).hexdigest()[:10]


FALLBACK_PLANNER = """你是一档中文知识型音乐电台节目的策划（风格参考阿野ayer、HOPICO）。
给定主题和候选歌曲，输出一期 30 到 40 分钟节目的完整计划：标题、一句话问题、章节、歌单（每首歌写清歌名、歌手、专辑、年份，以及为什么在这里）、每两首歌之间说话段的计划（类型、目标时长、要讲什么）。
只选真实存在的歌。年份写最早发行年份。不确定的说法列进 claims_to_verify。"""

FALLBACK_WRITER = """你是这档知识型音乐节目的主持人，按策划和资料卡写每一段要说的话。
只用资料卡里的事实，每一句事实都在 card_refs 里标出引用的卡片条目 id。不提自己是 AI。
数字和年份照常写阿拉伯数字（程序会转写），不要写括号旁注，不要写“嗯”。
需要停顿时写 [pause:秒数]，笑声写 [laugh]，每段最多一次。"""


def system_prompt(skill: str, fallback: str, persona: str) -> tuple[str, str]:
    text, ver = skill_text(skill)
    body = text or fallback
    if persona:
        body += "\n\n# 主持人设定\n" + persona
    return body, ver
