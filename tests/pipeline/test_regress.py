"""`radio regress` offline: cases found, scripts and blind key written, verdict computed."""
import json

from radio.config import REPO_ROOT, load_yaml
from radio.regress import list_cases, run_regression
from radio.text.metrics import report


def test_cases_are_vendored():
    names = [c.name for c in list_cases()]
    assert {"R1", "R2", "R4", "R5"} <= set(names)
    for c in list_cases():
        assert (c / "reference.md").exists()


def test_regress_offline_writes_run(tmp_path):
    cfg = load_yaml(REPO_ROOT / "config" / "providers.offline.yaml")
    res = run_regression(cfg, cases=["R1", "R5"], samples=2, out_dir=tmp_path / "run", seed=1)
    out = tmp_path / "run"
    for f in ["R1-1.md", "R1-2.md", "R5-1.md", "blind-key.json", "results.json", "RESULTS.md",
              "R1-listener.json", "R1-director.json", "cost.json"]:
        assert (out / f).exists(), f
    key = json.loads((out / "blind-key.json").read_text())
    assert set(key["R1"].values()) == {"reference", "new1", "new2"}
    # the mock judge ranks labels alphabetically, so the verdict follows the shuffled labels
    for name, c in res["cases"].items():
        order = [key[name][x] for x in sorted(key[name])]
        assert c["rankings"]["listener"] == order
        assert c["worse_than_reference"] == (order[0] == "reference")
    assert res["passed"] == (not any(c["worse_than_reference"] for c in res["cases"].values()))


def test_metrics_port_counts_segments_and_markers():
    m = report("【第1段｜x】\n亲爱的朋友们，愿你安好。\n\n【第2段｜y】\n下一首。")
    assert m["segments"] == 2 and m["markers"]["模板称呼/套话"] == 2 and m["markers"]["升华/泛化"] == 1


def test_unknown_case_is_rejected(tmp_path):
    import pytest
    cfg = load_yaml(REPO_ROOT / "config" / "providers.offline.yaml")
    with pytest.raises(ValueError, match="R3"):
        run_regression(cfg, cases=["R1", "R3"], out_dir=tmp_path / "run")
    assert not (tmp_path / "run").exists()


def test_incomplete_judge_ranking_is_retried_then_rejected():
    import pytest
    from radio.regress import InvalidRanking, JudgeResult, _judge

    class Judge:
        def __init__(self, rankings):
            self.rankings, self.users = list(rankings), []

        def complete_json(self, system, user, cls, **kw):
            self.users.append(user)
            return JudgeResult(perspective="listener", versions=[], ranking=self.rankings.pop(0))

    j = Judge([["B"], ["B", "A"]])  # first answer leaves out A, the retry is complete
    assert _judge(j, "s", "u", "R1", "listener", ["A", "B"]).ranking == ["B", "A"]
    assert "每个都排进去" in j.users[1]
    with pytest.raises(InvalidRanking):
        _judge(Judge([["B", "Z"], ["B"]]), "s", "u", "R1", "listener", ["A", "B"])


def test_sample_count_must_fit_the_blind_labels(tmp_path):
    import pytest
    cfg = load_yaml(REPO_ROOT / "config" / "providers.offline.yaml")
    for n in (0, 26):
        with pytest.raises(ValueError, match="samples"):
            run_regression(cfg, cases=["R5"], samples=n, out_dir=tmp_path / "run")
    assert not (tmp_path / "run").exists()


def test_zero_regression_budget_is_a_real_cap(tmp_path, monkeypatch):
    import radio.regress as rg
    seen = {}
    real = rg._Run

    def spy(out, budget):
        seen["budget"] = budget
        return real(out, budget)

    monkeypatch.setattr(rg, "_Run", spy)
    cfg = dict(load_yaml(REPO_ROOT / "config" / "providers.offline.yaml"), budget={"regression_usd": 0})
    try:
        rg.run_regression(cfg, cases=["R5"], out_dir=tmp_path / "run", seed=1)
    except Exception:
        pass  # a zero cap may stop the run; only the cap value matters here
    assert seen["budget"] == 0.0


def test_writer_modes_are_compared_in_one_blind_ranking(tmp_path):
    cfg = load_yaml(REPO_ROOT / "config" / "providers.offline.yaml")
    res = run_regression(cfg, cases=["R5"], out_dir=tmp_path / "run", seed=2, modes=["whole", "batch2"])
    key = json.loads((tmp_path / "run" / "blind-key.json").read_text(encoding="utf-8"))
    assert set(key["R5"].values()) == {"reference", "whole-1", "batch2-1"}
    batched = (tmp_path / "run" / "R5-batch2-1.md").read_text(encoding="utf-8")
    assert report(batched)["segments"] == 4 and "全文完" not in batched  # two calls, two segments each
    assert set(res["modes"]) == {"whole", "batch2"} and res["modes"]["batch2"]["failures"] == 0
    assert "写法对比" in (tmp_path / "run" / "RESULTS.md").read_text(encoding="utf-8")


def test_unknown_writer_mode_is_rejected(tmp_path):
    import pytest
    cfg = load_yaml(REPO_ROOT / "config" / "providers.offline.yaml")
    with pytest.raises(ValueError, match="writer mode"):
        run_regression(cfg, cases=["R5"], out_dir=tmp_path / "run", modes=["halves"])


def test_failed_samples_still_count_in_mode_cost(tmp_path, monkeypatch):
    import radio.providers.mock as mock
    orig = mock.MockLLM._writer

    def writer(self, ctx):
        return "没有分段" if ctx.get("mode") == "whole" else orig(self, ctx)

    monkeypatch.setattr(mock.MockLLM, "_writer", writer)
    cfg = load_yaml(REPO_ROOT / "config" / "providers.offline.yaml")
    res = run_regression(cfg, cases=["R5"], out_dir=tmp_path / "run", seed=2, modes=["whole", "batch2"])
    assert res["modes"]["whole"]["failures"] == 1
    assert res["cases"]["R5"]["writer_costs"]["whole-1"] == res["modes"]["whole"]["writer_cost_usd"]
