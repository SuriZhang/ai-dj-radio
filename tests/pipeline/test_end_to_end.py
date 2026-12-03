"""Whole pipeline offline: plan -> verify -> script -> TTS -> mix -> video -> publish package."""
import json
import shutil

import pytest

from radio.config import REPO_ROOT, ShowConfig, deep_merge, load_yaml
from radio.cost import BudgetExceeded
from radio.episode import Episode
from radio.pipeline import StageFailed, run
from radio.schemas import EpisodeInput, SongRef

SONGS = [SongRef(title="旅行的意义", artist="陈绮贞", year=2004), SongRef(title="Midnight Drive", artist="Demo Band"),
         SongRef(title="山丘", artist="示例民谣"), SongRef(title="Ocean Avenue", artist="Example Trio")]


def offline_providers(**over):
    return deep_merge(load_yaml(REPO_ROOT / "config" / "providers.offline.yaml"), over)


def make_ep(tmp_path, providers=None, n=4, show=None):
    ep_dir = tmp_path / "ep"
    ep_dir.mkdir(exist_ok=True)
    inp = EpisodeInput(show="knowledge", episode="ep", date="2026-12-02", topic="测试节目", seed_songs=SONGS[:n],
                       n_songs=n, target_minutes=(3, 8))
    (ep_dir / "input.json").write_text(inp.model_dump_json(), encoding="utf-8")
    return Episode(ep_dir, show or ShowConfig(REPO_ROOT / "shows" / "knowledge"), providers or offline_providers(),
                   tmp_path / "library")


@pytest.mark.slow
def test_full_episode_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("RADIO_VIDEO_SCALE", "0.25")
    ep = make_ep(tmp_path)
    state = run(ep)
    assert all(s["status"] == "done" for s in state["stages"].values())
    for f in ["final.mp3", "episode.mp4", "publish/manifest.json", "publish/subtitles.srt", "publish/cover.png",
              "chapters.json", "timeline.json", "visual.json"]:
        assert ep.exists(f), f
    tl = json.loads(ep.p("timeline.json").read_text(encoding="utf-8"))
    used = {p["strategy"] for p in tl["placements"]}
    assert len(used) >= 4, used  # plan P0 #7: a knowledge episode uses at least four strategies
    checks = json.loads(ep.p("audio_checks.json").read_text(encoding="utf-8"))
    assert checks["passed"], checks["issues"]
    manifest = json.loads(ep.p("publish/manifest.json").read_text(encoding="utf-8"))
    assert manifest["ai_label"]["required"] is True
    # the AI label never leaks into the show itself
    script = ep.p("script.json").read_text(encoding="utf-8")
    assert "AI" not in script and "人工智能" not in script
    # songs play in full
    songs = {s["id"]: s for s in json.loads(ep.p("songs.json").read_text(encoding="utf-8"))["songs"]}
    for c in tl["clips"]:
        if c["track"] == "music":
            assert c["src_in"] == 0 and abs(c["src_out"] - songs[c["meta"]["song"]]["analysis"]["duration"]) < 1e-6
    # resume from S5 keeps earlier stages, redoes later ones
    plan_mtime = ep.p("plan.json").stat().st_mtime
    run(ep, from_="S5", to="S8")
    assert ep.p("plan.json").stat().st_mtime == plan_mtime
    assert not ep.exists("episode.mp4")  # later outputs were cleared by --from
    # cost ledger written per call
    cost = json.loads(ep.p("cost.json").read_text(encoding="utf-8"))
    assert {"planner", "writer", "tts"} <= set(cost["summary"]["by_role"])


def test_music_first_render_from_config_only(tmp_path):
    ep = make_ep(tmp_path)
    run(ep, to="S7")
    alt = ShowConfig(REPO_ROOT / "shows" / "knowledge")
    alt.mix = deep_merge(alt.mix, load_yaml(REPO_ROOT / "shows" / "knowledge" / "show.music_first.yaml")["mix"])
    from radio.stages.s08_mix import timeline_for
    ep2 = Episode(ep.dir, alt, ep.providers_cfg, tmp_path / "library")
    a = {p["strategy"] for p in timeline_for(ep).placements}
    b = {p["strategy"] for p in timeline_for(ep2).placements}
    assert "standalone_bed" in a and "standalone_bed" not in b


def test_missing_song_is_replaced_by_planner(tmp_path):
    prov = offline_providers(music={"meta": {"kind": "mock", "missing": ["山丘"]}})
    ep = make_ep(tmp_path, prov)
    run(ep, to="S2")
    songs = json.loads(ep.p("songs.json").read_text(encoding="utf-8"))
    assert "山丘" not in [s["title"] for s in songs["songs"]]
    assert songs["rejected"][0]["title"] == "山丘"
    assert len(songs["songs"]) == 4


def test_budget_cap_stops_the_run(tmp_path):
    prov = offline_providers(budget={"per_episode_usd": 0.0},
                             llm={"providers": {"mock": {"kind": "mock", "prices": {"": {"input": 1000, "output": 1000}}}}})
    ep = make_ep(tmp_path, prov)
    with pytest.raises(StageFailed) as e:
        run(ep, to="S1")
    assert isinstance(e.value.__cause__, BudgetExceeded)
    assert json.loads(ep.p("state.json").read_text(encoding="utf-8"))["stages"]["S1"]["status"] == "failed"


def test_unknown_role_is_a_config_error(tmp_path):
    prov = offline_providers()
    del prov["llm"]["roles"]["writer"]
    ep = make_ep(tmp_path, prov)
    with pytest.raises(StageFailed, match="writer"):
        run(ep, to="S5")


def test_fallback_used_when_primary_cannot_start(tmp_path):
    prov = offline_providers()
    prov["llm"]["roles"]["planner"] = {"provider": "broken", "fallback": ["mock/"]}
    prov["llm"]["providers"]["broken"] = {"kind": "no_such_kind"}
    ep = make_ep(tmp_path, prov)
    run(ep, to="S1")
    assert ep.exists("plan.json")


def test_failed_stage_is_rerun_even_if_it_wrote_output(tmp_path, monkeypatch):
    ep = make_ep(tmp_path)
    from radio.stages import s04_brief
    real = s04_brief.run

    def write_then_fail(e):
        real(e)
        raise RuntimeError("validation failed after writing")
    monkeypatch.setattr(s04_brief, "run", write_then_fail)
    with pytest.raises(StageFailed):
        run(ep, to="S4")
    assert not ep.exists("brief.json")
    monkeypatch.setattr(s04_brief, "run", real)
    state = run(ep, to="S4")
    assert state["stages"]["S4"]["status"] == "done"


def test_rerunning_a_stage_rebuilds_everything_after_it(tmp_path):
    ep = make_ep(tmp_path)
    run(ep, to="S5")
    (ep.p("checks.json")).write_text("{}", encoding="utf-8")  # stale downstream file past --to
    ep.clear(["cards.json"])  # S3 output gone: S3 reruns, so S4 and S5 must too
    stamp = ep.p("script.json").stat().st_mtime_ns
    state = run(ep, to="S5")
    assert ep.p("script.json").stat().st_mtime_ns != stamp
    assert not ep.exists("checks.json") and "S6" not in state["stages"]


def test_audio_check_errors_stop_the_pipeline(tmp_path, monkeypatch):
    ep = make_ep(tmp_path, n=2)
    run(ep, to="S8")
    from radio.stages import s09_audio_check
    monkeypatch.setattr(s09_audio_check, "voice_over_music_issues", lambda tl: ["v_x at 1.0s: music only -2 dB"])
    with pytest.raises(StageFailed, match="voice_clarity"):
        run(ep)
    assert not ep.exists("audio_checks.json") and not ep.exists("episode.mp4")
    assert not ep.exists("publish/manifest.json")
    assert ep.exists("mix/audio_checks.last.json")


def test_resumed_episode_over_budget_makes_no_more_paid_calls(tmp_path):
    prov = offline_providers(budget={"per_episode_usd": 0.5})
    ep = make_ep(tmp_path, prov)
    ep.cost.entries.append({"stage": "S1", "role": "planner", "provider": "mock", "model": "", "usd": 1.0,
                            "units": {}, "cached": False})  # spent in an earlier run
    ep.cost.save()
    with pytest.raises(StageFailed) as e:
        run(ep, to="S1")
    assert isinstance(e.value.__cause__, BudgetExceeded)
    assert len(ep.cost.entries) == 1  # the backend was never called
