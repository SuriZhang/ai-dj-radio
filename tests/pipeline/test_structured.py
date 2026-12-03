"""M3: vendored skills, structured output modes, checker-model checks in S6."""
import json

from radio.pipeline import run
from radio.prompts import skill_text, system_prompt
from radio.schemas import Brief, CardItem, Script
from radio.stages import s06_check

from .test_end_to_end import make_ep, offline_providers


def test_skills_are_vendored_and_versioned():
    for name in ("radio-show-planner", "ai-radio-host", "radio-show-evaluator"):
        text, ver = skill_text(name)
        assert text and ver != "missing", name
    host, _ = skill_text("ai-radio-host")
    assert "card_refs" in host and "只用卡上的事实" in host  # the knowledge-show card rules (plan §5.5)


def test_pipeline_note_only_in_direct_mode():
    direct, v1 = system_prompt("ai-radio-host", "", "人设")
    native, v2 = system_prompt("ai-radio-host", "", "人设", pipeline=False)
    assert "在流水线里使用" in direct and "在流水线里使用" not in native
    assert v1 == v2  # the version is the skill's, not the pipeline note's
    assert direct.endswith("人设") and native.endswith("人设")


def test_two_step_mode_keeps_the_draft_and_validates(tmp_path):
    roles = {"planner": {"provider": "mock", "structured": "two_step"},
             "writer": {"provider": "mock", "structured": "two_step"}}
    ep = make_ep(tmp_path, offline_providers(llm={"roles": roles}))
    run(ep, to="S5")
    assert ep.exists("drafts/S1.md") and ep.exists("drafts/S5.md")
    plan = json.loads(ep.p("plan.json").read_text(encoding="utf-8"))
    script = json.loads(ep.p("script.json").read_text(encoding="utf-8"))
    assert plan["tracks"] and plan["skill_version"] != "missing"
    assert script["segments"] and script["skill_version"] != "missing"
    cost = json.loads(ep.p("cost.json").read_text(encoding="utf-8"))
    assert "extractor" in cost["summary"]["by_role"]


def test_checker_flags_generic_sentence_and_rules_run_first(tmp_path):
    ep = make_ep(tmp_path)
    run(ep, to="S5")
    script = ep.read("script.json", Script)
    seg = next(s for s in script.segments if s.type != "silence")
    seg.text = "这首歌的旋律真的很动人，是一句空话。接下来这首歌。"
    issues = s06_check.model_check_segment(ep, seg, ep.read("brief.json", Brief),
                                           ep.read("songs.json", s06_check.SongsFile).songs)
    assert [i.check for i in issues] == ["model:generic"] and issues[0].severity == "error"
    # a segment that already fails a rule is not sent to the checker
    seg.text = "这句有 @ 符号，也是空话。"
    checks = s06_check.run_checks(ep, Script(segments=[seg]))
    assert not any(i.check.startswith("model:") for i in checks.issues)


def test_checker_issue_sends_segment_back_then_to_silence(tmp_path):
    ep = make_ep(tmp_path)
    run(ep, to="S5")
    script = ep.read("script.json", Script)
    seg = next(s for s in script.segments if s.type != "silence")
    seg.text = "这首歌写得很好听。这是一句空话，换成本期哪一首歌都照样成立。"
    ep.write("script.json", script)
    s06_check.run(ep)  # the mock writer rewrites without the marker, so the issue clears
    checks = json.loads(ep.p("checks.json").read_text(encoding="utf-8"))
    assert checks["rewrites"] and checks["rewrites"][0]["rewrite"] == [seg.id]
    assert seg.id not in checks["dropped_to_silence"]


def test_checker_results_are_cached_between_rounds(tmp_path):
    ep = make_ep(tmp_path)
    run(ep, to="S5")
    script = ep.read("script.json", Script)
    cache: dict = {}
    s06_check.run_checks(ep, script, cache)
    n = len(json.loads(ep.p("cost.json").read_text(encoding="utf-8"))["entries"])
    s06_check.run_checks(ep, script, cache)
    assert len(json.loads(ep.p("cost.json").read_text(encoding="utf-8"))["entries"]) == n


def test_checker_sees_cited_cards(tmp_path):
    ep = make_ep(tmp_path)
    run(ep, to="S5")
    brief = ep.read("brief.json", Brief)
    tid = next(iter(brief.items_by_track))
    brief.items_by_track[tid].append(CardItem(id="card:x#9", text="一条测试事实", sources=[]))
    script = ep.read("script.json", Script)
    seg = next(s for s in script.segments if s.type != "silence")
    seg.card_refs = ["card:x#9"]
    seen = {}
    orig = ep.providers.llm

    class Spy:
        def __init__(self, inner):
            self.inner = inner

        def complete_json(self, system, user, cls, **kw):
            seen.update(kw["context"])
            return self.inner.complete_json(system, user, cls, **kw)

    ep.providers.llm = lambda role: Spy(orig(role))
    s06_check.model_check_segment(ep, seg, brief, ep.read("songs.json", s06_check.SongsFile).songs)
    assert any(c["id"] == "card:x#9" for c in seen["cards"])


def test_checker_sees_metadata_of_every_episode_song(tmp_path):
    ep = make_ep(tmp_path)
    run(ep, to="S5")
    brief = ep.read("brief.json", Brief)
    songs = ep.read("songs.json", s06_check.SongsFile).songs
    seg = next(s for s in ep.read("script.json", Script).segments if s.type != "silence")
    seg.text = "这一段稿子足够长，可以送去给检查模型看一看，看它能拿到哪些歌曲信息。"
    seen = {}
    orig = ep.providers.llm

    class Spy:
        def __init__(self, inner):
            self.inner = inner

        def complete_json(self, system, user, cls, **kw):
            seen.update(kw["context"])
            return self.inner.complete_json(system, user, cls, **kw)

    ep.providers.llm = lambda role: Spy(orig(role))
    s06_check.model_check_segment(ep, seg, brief, songs)
    listed = seen["songs_around"] + seen["other_songs_this_episode"]
    assert len(listed) == len(songs) and all("year" in s and "album_year" in s for s in listed)
