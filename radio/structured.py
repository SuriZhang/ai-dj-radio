"""Skill-driven calls that must end as a validated JSON file (plan.json, script.json).

Two modes, chosen per role in providers.yaml (`structured: direct | two_step`):

- direct (default): skill + pipeline note as system prompt, JSON Schema appended, one repair on a
  validation error (BoundLLM.complete_json).
- two_step: the role writes in the skill's own Markdown layout, exactly as the skill was tuned and
  regression-tested; the cheap `extractor` role then converts that draft to JSON. The draft is kept
  in the episode folder (drafts/<stage>.md) so a bad conversion can be told apart from a bad draft.
"""
from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel

from .prompts import PIPELINE_NOTES, system_prompt

T = TypeVar("T", bound=BaseModel)

EXTRACT_SYSTEM = """你把一份写给人看的稿子转成程序要的 JSON。
只做格式转换：原稿里的文字一个字都不改、不删、不补，不加原稿没有的内容。
原稿缺少的字段，从“调用方补充”里照抄（比如段落 id、上一首和下一首的下标），还没有就留空。"""


def generate(ep, *, role: str, skill: str, fallback: str, user: str, model_cls: type[T], stage: str,
             context: dict | None = None, persona: str | None = None) -> tuple[T, str]:
    """Returns (validated object, skill version)."""
    llm = ep.providers.llm(role)
    persona = ep.show.persona if persona is None else persona
    if llm.structured_mode != "two_step":
        system, ver = system_prompt(skill, fallback, persona)
        return llm.complete_json(system, user, model_cls, stage=stage, context=context), ver

    system, ver = system_prompt(skill, fallback, persona, pipeline=False)
    draft = llm.complete(system, user, stage=stage, context=context).text
    path = ep.p(f"drafts/{stage}.md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(draft, encoding="utf-8")
    ext_system = EXTRACT_SYSTEM + ("\n\n" + PIPELINE_NOTES[skill] if skill in PIPELINE_NOTES else "")
    ext_user = f"# 原稿\n{draft}\n\n# 调用方补充（原稿缺的字段从这里抄）\n{user}"
    obj = ep.providers.llm("extractor").complete_json(
        ext_system, ext_user, model_cls, stage=stage, context=dict(context or {}, convert_from=role, draft=draft))
    return obj, ver
