"""S1 plan: planner role + radio-show-planner skill -> plan.json."""
from __future__ import annotations

import json

from ..prompts import FALLBACK_PLANNER, system_prompt
from ..schemas import EpisodeInput, Plan, SegmentPlan


def _call(ep, inp: EpisodeInput, exclude: list[dict] | None = None, previous: Plan | None = None) -> Plan:
    system, ver = system_prompt("radio-show-planner", FALLBACK_PLANNER, ep.show.persona)
    user = ("# 本期输入\n" + inp.model_dump_json(indent=2) +
            "\n\n# 要求\n输出 plan.json：tracks 按播放顺序；segments 覆盖每一个空隙："
            "第一首歌前一段 cold_open（before_track=0），每两首歌之间一段（after_track=i, before_track=i+1），"
            "最后一首之后一段 sign_off。不想说话的空隙用 type=silence。target_sec 是这一段想说多久。")
    if exclude:
        user += ("\n\n# 这些歌核实没通过，换掉它们，其余尽量不动\n" + json.dumps(exclude, ensure_ascii=False) +
                 "\n\n# 上一版计划\n" + (previous.model_dump_json(indent=2) if previous else ""))
    plan = ep.providers.llm("planner").complete_json(
        system, user, Plan, stage="S1",
        context={"input": inp.model_dump(), "exclude": exclude or [],
                 "previous": previous.model_dump() if previous else None})
    plan.skill_version = ver  # recorded per episode (extra field)
    return plan


def validate(plan: Plan) -> None:
    n = len(plan.tracks)
    if n == 0:
        raise ValueError("plan has no tracks")
    gaps = set()
    for s in plan.segments:
        g = s.before_track if s.before_track is not None else n
        if s.before_track is not None and not (0 <= s.before_track < n):
            raise ValueError(f"{s.id}: before_track out of range")
        gaps.add(g)
    missing = set(range(n + 1)) - gaps
    if missing:
        # a gap with no segment is a plain song-to-song join
        for g in sorted(missing):
            plan.segments.append(SegmentPlan(
                id=f"seg_auto_{g:02d}", type="silence", after_track=g - 1 if g > 0 else None,
                before_track=g if g < n else None, target_sec=0))


def run(ep) -> None:
    inp = ep.read("input.json", EpisodeInput)
    plan = _call(ep, inp)
    validate(plan)
    ep.write("plan.json", plan)


def replace_tracks(ep, plan: Plan, rejected: list[dict]) -> Plan:
    inp = ep.read("input.json", EpisodeInput)
    new = _call(ep, inp, exclude=rejected, previous=plan)
    validate(new)
    return new
