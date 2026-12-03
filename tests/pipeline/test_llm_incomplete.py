"""Cut-off or empty LLM replies are retried with more room, and regress reports them as errors."""
import pytest

from radio.config import REPO_ROOT, load_yaml
from radio.providers import ProviderError
from radio.providers.base import LLMResult
from radio.regress import run_regression

from .test_end_to_end import make_ep


class Scripted:
    name = "scripted"

    def __init__(self, replies):
        self.replies, self.limits = list(replies), []

    def complete(self, *, system, user, model, max_tokens, json_mode, options):
        self.limits.append(max_tokens)
        return self.replies.pop(0)


def _bind(ep, backend, **entry):
    llm = ep.providers.llm("writer")
    llm.chain = [dict({"provider": "scripted", "model": "m", "retries": 2}, **entry)]
    ep.providers._llm_backend = lambda name: backend
    return llm


def test_truncated_reply_is_retried_with_more_tokens(tmp_path):
    ep = make_ep(tmp_path)
    b = Scripted([LLMResult(text="", truncated=True), LLMResult(text="半句", truncated=True),
                  LLMResult(text="完整的稿子")])
    res = _bind(ep, b, max_tokens=16000).complete("s", "u", stage="t")
    assert res.text == "完整的稿子" and b.limits == [16000, 32000, 64000]


def test_empty_replies_exhaust_the_chain(tmp_path):
    ep = make_ep(tmp_path)
    b = Scripted([LLMResult(text="  ")] * 3)
    with pytest.raises(ProviderError, match="empty reply"):
        _bind(ep, b, max_tokens=1000, max_tokens_cap=1500).complete("s", "u", stage="t")
    assert b.limits == [1000, 1500, 1500]


def test_regress_reports_a_broken_sample_instead_of_judging_it(tmp_path, monkeypatch):
    import radio.providers.mock as mock
    orig = mock.MockLLM._writer

    def writer(self, ctx):
        return "没有分段的回复" if ctx.get("case") == "R5" else orig(self, ctx)

    monkeypatch.setattr(mock.MockLLM, "_writer", writer)
    cfg = load_yaml(REPO_ROOT / "config" / "providers.offline.yaml")
    res = run_regression(cfg, cases=["R1", "R5"], out_dir=tmp_path / "run", seed=1)
    assert res["errors"] == ["R5"] and not res["passed"]
    assert "rankings" not in res["cases"]["R5"] and "rankings" in res["cases"]["R1"]
    assert "没评" in (tmp_path / "run" / "RESULTS.md").read_text(encoding="utf-8")
