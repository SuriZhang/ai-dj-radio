"""Prompt assembly. Skill files are versioned in-repo under skills/<name>/ (see skills/README.md)."""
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


# The skills describe a Markdown layout for people. In the pipeline the stage asks for JSON; this note
# tells the model how the skill's layout maps onto the JSON fields, without rewriting the skill itself.
PIPELINE_NOTES = {
    "radio-show-planner": """# 在流水线里使用（覆盖上面“输出格式”一节）
这份节目单交给程序，不给人看，所以按调用方给的 JSON Schema 输出，不写 Markdown。对应关系：
- 本期骨架 → question（一句话的问题或场景）和 structure（选了哪种结构，没选就留空）
- 标题 → title；开头 60 秒 → opening_60s
- 歌单 → tracks（按播放顺序；每首写 title、artist、album、year、why，why 就是“为什么放在这里”）
- 段落计划 → segments：每个歌与歌之间的空隙一段，第一首歌前一段 cold_open，最后一首后一段 sign_off；
  “做什么”写进 brief，“时长”写进 target_sec（秒）；完全不说话的空隙 type=silence
- 留给听众的问题 → listener_question；给写词的提醒 → writer_notes
- 需要核实的事实性说法 → claims_to_verify；新增的人设细节 → new_persona_details
- 资料卡不用写：歌曲事实由后面的检索步骤做成资料卡，策划只管选题、选歌、排序和段落计划。
年份和出处由程序用音乐数据库核实，写你知道的最早发行年份即可。""",
    "ai-radio-host": """# 在流水线里使用（覆盖上面“输出格式”一节）
稿子交给程序，按调用方给的 JSON Schema 输出，不写 `【第N段｜…】` 标题行：
- 每段一个对象，id、type、after_track、before_track 照段落计划原样抄回，text 是主持人要说的话
- 用到资料卡事实的段，把引用的卡片条目 id 写进 card_refs（见“资料卡”一节）；没用到就留空
- 需要停顿写 [pause:秒数]，笑声写 [laugh]，每段最多一次；别的方括号和圆括号旁注都不要写
- 数字照常写阿拉伯数字，程序会转成汉字
- 不输出规划和检查过程；节目记忆更新不在这一步要""",
}


def system_prompt(skill: str, fallback: str, persona: str, *, pipeline: bool = True) -> tuple[str, str]:
    """Skill text (or the short fallback if the folder is missing) + pipeline note + persona.

    The returned version is the skill's hash; the pipeline note is part of the code version, not the skill's.
    """
    text, ver = skill_text(skill)
    body = text or fallback
    if pipeline and skill in PIPELINE_NOTES:
        body += "\n\n" + PIPELINE_NOTES[skill]
    if persona:
        body += "\n\n# 主持人设定\n" + persona
    return body, ver
