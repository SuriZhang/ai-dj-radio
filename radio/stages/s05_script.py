"""S5 script: writer role + ai-radio-host skill -> script.json (segments with card_refs)."""
from __future__ import annotations

import json

from ..prompts import FALLBACK_WRITER
from ..structured import generate
from ..schemas import Brief, Plan, Script, SongsFile


def context(ep) -> dict:
    plan = ep.read("plan.json", Plan)
    songs = ep.read("songs.json", SongsFile).songs
    brief = ep.read("brief.json", Brief)
    return {
        "plan": plan.model_dump(),
        "songs": [{"id": s.id, "title": s.title, "artist": s.artist, "album": s.album, "year": s.year,
                   "album_year": s.album_year,
                   "first_vocal": s.analysis.first_vocal} for s in songs],
        "brief": {k: [i.model_dump() for i in v] for k, v in brief.items_by_track.items()},
    }


def write_segments(ep, ctx: dict, only: list[str] | None = None, feedback: dict | None = None) -> Script:
    user = ("# 本期策划\n" + json.dumps(ctx["plan"], ensure_ascii=False, indent=1) +
            "\n\n# 核实过的歌单\n（year = 这首歌最早发行的年份，单曲也算；album_year = 所在专辑发行的年份。"
            "讲专辑时说专辑年份，单独讲歌时说歌的发行年份，两者不同时要说清是哪一个，比如“这首歌○○年先以单曲发行，"
            "后来收进○○年的专辑”。）\n" + json.dumps(ctx["songs"], ensure_ascii=False, indent=1) +
            "\n\n# 资料卡（只能用这里的事实，引用时写进 card_refs）\n" + json.dumps(ctx["brief"], ensure_ascii=False, indent=1))
    if only:
        user += "\n\n# 只重写这些段，其他段不要输出\n" + json.dumps(only)
    if feedback:
        user += "\n\n# 上一版没通过的检查\n" + json.dumps(feedback, ensure_ascii=False, indent=1)
    ctx2 = dict(ctx, only_segments=only or [])
    script, ver = generate(ep, role="writer", skill="ai-radio-host", fallback=FALLBACK_WRITER, user=user,
                           model_cls=Script, stage="S5", context=ctx2)
    script.skill_version = ver  # recorded per episode (extra field)
    return script


def run(ep) -> None:
    ctx = context(ep)
    script = write_segments(ep, ctx)
    plan_ids = [s["id"] for s in ctx["plan"]["segments"]]
    got = {s.id: s for s in script.segments}
    missing = [i for i in plan_ids if i not in got]
    if missing:
        raise ValueError(f"writer skipped planned segments: {missing}")
    # keep plan order and plan geometry (writer may not move segments)
    plan_by_id = {s["id"]: s for s in ctx["plan"]["segments"]}
    ordered = []
    for sid in plan_ids:
        seg = got[sid]
        p = plan_by_id[sid]
        seg.after_track, seg.before_track, seg.type = p["after_track"], p["before_track"], p["type"]
        seg.section = seg.section or p.get("section")
        seg.target_sec = seg.target_sec or p.get("target_sec")
        ordered.append(seg)
    ep.write("script.json", Script(segments=ordered, skill_version=getattr(script, "skill_version", None)))
