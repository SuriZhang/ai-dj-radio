"""S8.5 visual timeline -> visual.json."""
from __future__ import annotations

from ..schemas import Brief, Plan, Script, SongsFile, Timeline
from ..visual.build import build_visual


def run(ep) -> None:
    vis = build_visual(ep.read("timeline.json", Timeline), ep.read("script.json", Script),
                       ep.read("songs.json", SongsFile), ep.read("plan.json", Plan),
                       ep.read("brief.json", Brief) if ep.exists("brief.json") else None, ep.show.visual)
    ep.write("visual.json", vis)
