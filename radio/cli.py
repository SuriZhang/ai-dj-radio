"""Command line.

    python -m radio new  EP_DIR --show shows/knowledge --topic "..." [--songs songs.json]
    python -m radio run  EP_DIR --show shows/knowledge [--from S5] [--to S8] [--providers config/providers.yaml]
    python -m radio demo [EP_DIR]          # offline end-to-end run with mock providers
    python -m radio stages
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from .config import REPO_ROOT, load_dotenv
from .episode import Episode
from .pipeline import StageFailed, run, stages
from .schemas import EpisodeInput, SongRef

DEMO_SONGS = [
    {"title": "旅行的意义", "artist": "陈绮贞", "year": 2004},
    {"title": "秘密基地", "artist": "示例乐队", "year": 1999},
    {"title": "Midnight Drive", "artist": "Demo Band", "year": 1987},
    {"title": "冬季到台北来看雨", "artist": "示例歌手", "year": 1988},
    {"title": "Ocean Avenue", "artist": "Example Trio", "year": 2003},
    {"title": "山丘", "artist": "示例民谣", "year": 2013},
]


def cmd_new(a) -> Path:
    ep_dir = Path(a.ep_dir)
    ep_dir.mkdir(parents=True, exist_ok=True)
    seeds = json.loads(Path(a.songs).read_text(encoding="utf-8")) if a.songs else []
    inp = EpisodeInput(show=Path(a.show).name, episode=ep_dir.name, date=a.date or dt.date.today().isoformat(),
                       topic=a.topic or "", seed_songs=[SongRef(**s) for s in seeds], n_songs=a.n_songs)
    (ep_dir / "input.json").write_text(inp.model_dump_json(indent=2), encoding="utf-8")
    print(f"wrote {ep_dir / 'input.json'}")
    return ep_dir


def cmd_run(a) -> int:
    ep = Episode.open(Path(a.ep_dir), Path(a.show), Path(a.providers) if a.providers else None,
                      Path(a.library) if a.library else None)
    try:
        state = run(ep, from_=a.from_, to=a.to)
    except StageFailed as e:
        print(f"FAILED: {e}\nfix the cause and rerun with --from <stage> (see {ep.dir / 'run.log'})", file=sys.stderr)
        return 1
    print(json.dumps(state, ensure_ascii=False, indent=2))
    return 0


def main(argv=None) -> None:
    load_dotenv()
    p = argparse.ArgumentParser(prog="radio")
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("ep_dir")
    n.add_argument("--show", default="shows/knowledge")
    n.add_argument("--topic")
    n.add_argument("--songs", help="JSON list of {title, artist, year?}")
    n.add_argument("--n-songs", type=int, default=8)
    n.add_argument("--date")
    r = sub.add_parser("run")
    r.add_argument("ep_dir")
    r.add_argument("--show", default="shows/knowledge")
    r.add_argument("--from", dest="from_")
    r.add_argument("--to")
    r.add_argument("--providers")
    r.add_argument("--library")
    d = sub.add_parser("demo")
    d.add_argument("ep_dir", nargs="?", default=str(REPO_ROOT / "episodes" / "demo" / "ep000"))
    d.add_argument("--to")
    sub.add_parser("stages")
    a = p.parse_args(argv)
    if a.cmd == "new":
        cmd_new(a)
    elif a.cmd == "run":
        sys.exit(cmd_run(a))
    elif a.cmd == "stages":
        for s in stages():
            print(f"{s.id:5} {s.name:16} -> {', '.join(s.outputs)}")
    elif a.cmd == "demo":
        songs = Path(a.ep_dir) / "seed_songs.json"
        Path(a.ep_dir).mkdir(parents=True, exist_ok=True)
        songs.write_text(json.dumps(DEMO_SONGS, ensure_ascii=False), encoding="utf-8")
        cmd_new(argparse.Namespace(ep_dir=a.ep_dir, show="shows/knowledge", topic="示例：一期离线演示节目",
                                   songs=str(songs), n_songs=len(DEMO_SONGS), date=None))
        sys.exit(cmd_run(argparse.Namespace(ep_dir=a.ep_dir, show=str(REPO_ROOT / "shows" / "knowledge"),
                                            from_=None, to=a.to,
                                            providers=str(REPO_ROOT / "config" / "providers.offline.yaml"),
                                            library=None)))
