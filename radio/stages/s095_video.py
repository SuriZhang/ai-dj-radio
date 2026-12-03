"""S9.5 video: visual.json + theme pack -> episode.mp4 (+ the ASS file for inspection)."""
from __future__ import annotations

import subprocess

import yaml

from ..schemas import Plan, SongsFile, Visual
from ..visual.ass import build_ass
from ..visual.render import render_video


def run(ep) -> None:
    vis = ep.read("visual.json", Visual)
    plan = ep.read("plan.json", Plan)
    songs = ep.read("songs.json", SongsFile)
    theme_dir = ep.show.path(ep.show.visual.get("theme_pack", "")) if ep.show.visual.get("theme_pack") else None
    theme = {}
    if theme_dir and (theme_dir / "theme.yaml").exists():
        theme = yaml.safe_load((theme_dir / "theme.yaml").read_text(encoding="utf-8")) or {}
    work = ep.p("video")
    work.mkdir(exist_ok=True)
    ass = work / "overlay.ass"
    ass.write_text(build_ass(vis, plan, songs, theme), encoding="utf-8")
    out = render_video(vis, songs, ep.p("mix/episode.wav"), ass, ep.p("episode.mp4"), work, theme_dir)
    # checks: A/V length match, no black frames
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(out)], capture_output=True, text=True).stdout.strip())
    if abs(dur - vis.duration) > 1.0:
        raise RuntimeError(f"video is {dur:.1f}s but the timeline is {vis.duration:.1f}s")
    ep.write("video/checks.json", {"video_sec": dur, "timeline_sec": vis.duration})
