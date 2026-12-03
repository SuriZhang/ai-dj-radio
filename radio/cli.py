"""Command line.

    python -m radio new  EP_DIR --show shows/knowledge --topic "..." [--songs songs.json]
    python -m radio run  EP_DIR --show shows/knowledge [--from S5] [--to S8] [--providers config/providers.yaml]
    python -m radio demo [EP_DIR]          # offline end-to-end run with mock providers
    python -m radio stages
    python -m radio verify-songs songs.json [--providers config/providers.yaml]   # S2 only, real APIs
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from .config import REPO_ROOT, ShowConfig, load_dotenv, load_providers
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


REAL_MUSIC = {"meta": {"kind": "musicbrainz"}, "source": {"kind": "ytdlp"}, "lyrics": {"kind": "lrclib"},
              "cover": {"kind": "coverartarchive"}}


def cmd_verify_songs(a) -> int:
    """Run only S2 song verification on a list of songs and print what each backend found."""
    from .schemas import PlanTrack
    from .stages.s02_verify import verify_track
    cfg = load_providers(Path(a.providers) if a.providers else None)
    if not a.providers:
        cfg["music"] = REAL_MUSIC  # the offline profile would use mocks
    out_dir = Path(a.out)
    ep = Episode(out_dir, ShowConfig(Path(a.show)), cfg,
                 Path(a.library) if a.library else None)
    songs = json.loads(Path(a.songs).read_text(encoding="utf-8"))
    report, ok = [], 0
    for i, s in enumerate(songs, 1):
        trk = PlanTrack(id=f"trk_{i:02d}", **s)
        try:
            song, why = verify_track(ep, trk)
        except Exception as e:  # noqa: BLE001 - report and keep going: this is a probe
            song, why = None, f"error: {e}"
        row = {"in": s, "ok": song is not None, "why": why}
        if song:
            ok += 1
            an = song.analysis
            row.update(title=song.title, artist=song.artist, album=song.album, year=song.year, album_year=song.album_year,
                       mbid=song.recording_mbid, source_url=song.source_url, cover=bool(song.cover_path),
                       duration=an.duration, first_vocal=an.first_vocal, last_vocal_end=an.last_vocal_end,
                       vocal_source=an.vocal_source, lyric_lines=len(song.lyrics))
        report.append(row)
        print(("OK  " if song else "NO  ") + f"{s.get('artist')} - {s.get('title')}: "
              + (f"{song.year} | {song.album} | {an.duration:.0f}s | vocals {an.first_vocal}-{an.last_vocal_end} "
                 f"({an.vocal_source}) | {song.source_url}" if song else why), flush=True)
    (out_dir / "verify_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{ok}/{len(songs)} verified; report: {out_dir / 'verify_report.json'}")
    return 0 if ok == len(songs) else 1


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
    v = sub.add_parser("verify-songs")
    v.add_argument("songs", help="JSON list of {title, artist, album?, year?}")
    v.add_argument("--providers")
    v.add_argument("--show", default=str(REPO_ROOT / "shows" / "knowledge"))
    v.add_argument("--out", default=str(REPO_ROOT / "episodes" / "_verify"))
    v.add_argument("--library")
    g = sub.add_parser("regress", help="re-run the writer skill on regression/cases and blind-compare")
    g.add_argument("--cases", help="comma-separated, e.g. R1,R5 (default: all)")
    g.add_argument("--samples", type=int, default=1, help="new scripts per case")
    g.add_argument("--providers")
    g.add_argument("--out")
    g.add_argument("--seed", type=int)
    g.add_argument("--modes", help="how new scripts are written, comma-separated: whole, batchN (e.g. whole,batch3)")
    a = p.parse_args(argv)
    if a.cmd == "regress":
        from .regress import InvalidRanking, run_regression
        try:
            res = run_regression(load_providers(Path(a.providers) if a.providers else None),
                                 cases=a.cases.split(",") if a.cases else None, samples=a.samples,
                                 out_dir=Path(a.out) if a.out else None, seed=a.seed,
                                 modes=a.modes.split(",") if a.modes else None)
        except (ValueError, InvalidRanking) as e:
            print(f"regress failed: {e}", file=sys.stderr)
            sys.exit(2)
        print(Path(res["out"]) / "RESULTS.md")
        worse = [k for k, c in res["cases"].items() if c["worse_than_reference"]]
        verdict = ("PASSED" if res["passed"] else "; ".join(
            x for x in (worse and "WORSE than reference on: " + ", ".join(worse),
                        res["errors"] and "NO VALID SAMPLE for: " + ", ".join(res["errors"])) if x))
        print(f"{verdict}  ({res['cost_usd']:.2f} USD)")
        sys.exit(0 if res["passed"] else 1)
    if a.cmd == "new":
        cmd_new(a)
    elif a.cmd == "run":
        sys.exit(cmd_run(a))
    elif a.cmd == "verify-songs":
        sys.exit(cmd_verify_songs(a))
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
