"""S10 publish package (upload stays manual until P2). AI label lives only here, never in the show."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from ..schemas import Plan, SongsFile, Visual
from ..visual.render import make_background


def fmt(t: float) -> str:
    m, s = divmod(int(t), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _font(size: int, theme_dir):
    cands = []
    if theme_dir and (theme_dir / "fonts").exists():
        cands += sorted((theme_dir / "fonts").glob("*.[ot]t[fc]"))
    cands += ["/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"]
    for c in cands:
        try:
            return ImageFont.truetype(str(c), size)
        except OSError:
            continue
    return ImageFont.load_default()


def run(ep) -> None:
    plan = ep.read("plan.json", Plan)
    songs = ep.read("songs.json", SongsFile).songs
    vis = ep.read("visual.json", Visual)
    chapters = ep.read_json("chapters.json")
    pub = ep.p("publish")
    pub.mkdir(exist_ok=True)
    ai = (ep.show.publish or {}).get("ai_label", {})

    (pub / "title.txt").write_text(plan.title, encoding="utf-8")
    ch_lines = [f"{fmt(c['t'])} {c['title']}" for c in chapters]
    (pub / "chapters.txt").write_text("\n".join(ch_lines) + "\n", encoding="utf-8")
    cards = ep.read_json("cards.json")["by_track"] if ep.exists("cards.json") else {}
    sources = sorted({u for items in cards.values() for i in items for u in i.get("sources", [])})
    desc = [plan.question, "", "歌单："]
    desc += [f"{i + 1:02d}. {s.artist} - {s.title}" + (f"（{s.year}）" if s.year else "") for i, s in enumerate(songs)]
    desc += ["", "分段：", *ch_lines]
    if sources:
        desc += ["", "资料来源：", *sources]
    if ai.get("description_note"):
        desc += ["", ai["description_note"]]
    (pub / "description.txt").write_text("\n".join(x for x in desc if x is not None) + "\n", encoding="utf-8")

    subs = [e for e in vis.events if e.layer == "host_sub"]
    srt = []
    for i, e in enumerate(subs, 1):
        srt += [str(i), f"{srt_time(e.start)} --> {srt_time(e.end)}", e.text or "", ""]
    (pub / "subtitles.srt").write_text("\n".join(srt), encoding="utf-8")

    # cover: theme background + title, never an album cover as the main image
    theme_dir = ep.show.path(ep.show.visual.get("theme_pack", "")) if ep.show.visual.get("theme_pack") else None
    cover = make_background(vis.palette, pub / "cover.png", (1920, 1080),
                            (theme_dir / "emblem.png") if theme_dir else None)
    img = Image.open(cover)
    d = ImageDraw.Draw(img)
    d.text((110, 380), plan.title[:16], font=_font(110, theme_dir), fill=(244, 239, 230))
    if plan.question:
        d.text((114, 540), plan.question[:26], font=_font(52, theme_dir), fill=(200, 194, 185))
    img.save(pub / "cover.png")

    manifest = {
        "platform": (ep.show.publish or {}).get("platform", "bilibili"),
        "video": str(ep.p("episode.mp4")), "audio": str(ep.p("final.mp3")),
        "title": plan.title, "description_file": "description.txt", "chapters_file": "chapters.txt",
        "subtitles_file": "subtitles.srt", "cover_file": "cover.png",
        "ai_label": {"required": True, **ai},
        "upload": "manual (automated upload is P2 #16)",
    }
    ep.write("publish/manifest.json", manifest)
