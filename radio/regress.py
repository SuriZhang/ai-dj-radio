"""`radio regress`: re-run the writer skill on the regression cases and blind-compare with the references.

Integration plan §7.5 / P0 #4: before changing the writer skill or moving a role to another model,
the new combination must not do worse on R1–R5. For each case this:
1. generates `samples` scripts with the current skill (writer role, skill's own Markdown layout),
2. computes the countable metrics (radio/text/metrics.py),
3. asks the `judge` role (radio-show-evaluator skill) to score and rank the new samples and the
   reference blind, once as a listener and once as a programme director,
4. writes regression/runs/<skill version>-<time>/ with the scripts, metrics, judge notes, blind key
   and RESULTS.md.

A case counts as "worse" when every new sample ranks below the reference in both perspectives.
"""
from __future__ import annotations

import json
import random
import re
import string
import time
from pathlib import Path
from typing import Literal

from pydantic import Field

from .config import REPO_ROOT
from .cost import CostLedger
from .prompts import skill_text, system_prompt
from .providers import ProviderError, Providers
from .schemas import Model
from .text.batched import write_in_batches
from .text.metrics import report, split_segments

CASES_DIR = REPO_ROOT / "regression" / "cases"
RUNS_DIR = REPO_ROOT / "regression" / "runs"

PERSPECTIVES = {
    "listener": "你是一位常听这类节目的听众。按 Skill 第四节“听众”视角评审。",
    "director": "你是要决定这档节目能不能做一年的节目总监。按 Skill 第四节“节目总监”视角评审。",
}

JUDGE_NOTE = """# 这次评审
- 这是写词 Skill 的回归测试：同一份节目材料，几个版本的主持词，版本标签已打乱。
- 只评主持词。台呼、jingle、音乐播放和混音由系统另外处理，稿子里没有台呼、没报频率都不扣分。
- 没有资料卡，事实关只看稿子有没有和节目材料矛盾，不凭记忆判定歌曲事实。
- 先按量表给每个版本打分（D1–D10，1–5 分），再排序；排序理由要落到具体维度和原文。"""


class VersionScore(Model):
    label: str
    scores: dict[str, int] = Field(default_factory=dict, description="D1..D10 -> 1..5")
    vetoed: bool = Field(False, description="命中一票否决")
    notes: str = ""


class JudgeResult(Model):
    perspective: Literal["listener", "director"]
    versions: list[VersionScore]
    ranking: list[str] = Field(description="版本标签，从好到差")
    reasons: str = ""


class InvalidRanking(RuntimeError):
    pass


def _judge(judge, system: str, user: str, case: str, pid: str, labels: list[str],
           attempts: int = 2) -> JudgeResult:
    """A ranking must hold every label exactly once, or the verdict would skip a comparison."""
    note = ""
    for _ in range(attempts):
        res = judge.complete_json(system, user + note, JudgeResult, stage=f"regress:{case}",
                                  context={"perspective": pid, "labels": labels})
        if sorted(res.ranking) == sorted(labels):
            return res
        note = (f"\n\n# 注意\n上一次的排序是 {res.ranking}，不完整或有不存在的标签。"
                f"ranking 必须把 {labels} 每个都排进去，各出现一次。")
    raise InvalidRanking(f"{case}/{pid}: judge ranking {res.ranking} is not a permutation of {labels}")


def list_cases(only: list[str] | None = None) -> list[Path]:
    cases = sorted(p for p in CASES_DIR.iterdir() if (p / "inputs.md").exists())
    if only:
        unknown = sorted(set(only) - {c.name for c in cases})
        if unknown:
            raise ValueError(f"unknown regression case(s): {', '.join(unknown)}; "
                             f"available: {', '.join(c.name for c in cases)}")
    return [c for c in cases if not only or c.name in only]


class _Run:
    """Just enough of an Episode for Providers: a log, a cost ledger, a folder."""

    def __init__(self, out: Path, budget: float | None):
        import logging
        self.dir = out
        self.log = logging.getLogger("radio.regress")
        self.cost = CostLedger(out / "cost.json", budget)


def parse_mode(mode: str) -> int:
    """'whole' -> 0, 'batch3' -> 3 (segments per call)."""
    if mode == "whole":
        return 0
    m = re.fullmatch(r"batch(\d+)", mode)
    if not m or int(m.group(1)) < 1:
        raise ValueError(f"unknown writer mode {mode!r}: use whole or batchN (e.g. batch3)")
    return int(m.group(1))


def run_regression(providers_cfg: dict, *, cases: list[str] | None = None, samples: int = 1,
                   out_dir: Path | None = None, seed: int | None = None,
                   modes: list[str] | None = None) -> dict:
    """`modes` lists how the new scripts are written (whole episode in one call, or batchN); with
    more than one, every mode's samples go into the same blind ranking so they can be compared."""
    modes = modes or ["whole"]
    batches = {m: parse_mode(m) for m in modes}
    n_new = samples * len(modes)
    if samples < 1 or n_new >= len(string.ascii_uppercase):  # one blind label per version, reference included
        raise ValueError(f"samples × modes must be 1–{len(string.ascii_uppercase) - 1}, got {n_new}")
    selected = list_cases(cases)  # unknown names fail here, before anything is written or spent
    _, ver = skill_text("ai-radio-host")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = Path(out_dir) if out_dir else RUNS_DIR / f"{ver}-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    budget = (providers_cfg.get("budget") or {}).get("regression_usd")
    run = _Run(out, float(budget) if budget is not None else None)
    providers = Providers(providers_cfg, run)
    rng = random.Random(seed)
    writer, judge = providers.llm("writer"), providers.llm("judge")
    judge_system, judge_ver = system_prompt("radio-show-evaluator", "", "", pipeline=False)
    results: dict = {"skill_version": ver, "judge_skill_version": judge_ver, "cases": {}}
    blind: dict = {}

    for case in selected:
        inputs = (case / "inputs.md").read_text(encoding="utf-8")
        persona = (case / "persona.md").read_text(encoding="utf-8") if (case / "persona.md").exists() else ""
        w_system, _ = system_prompt("ai-radio-host", "", persona, pipeline=False)
        versions = {"reference": (case / "reference.md").read_text(encoding="utf-8")}
        failed, costs = [], {}
        for mode, batch in batches.items():
            for k in range(samples):
                name = f"new{k + 1}" if modes == ["whole"] else f"{mode}-{k + 1}"
                ctx = {"case": case.name, "inputs": inputs, "sample": k, "mode": mode}
                before = run.cost.total
                try:
                    if batch:
                        text = write_in_batches(writer, w_system, inputs, batch=batch,
                                                stage=f"regress:{case.name}", context=ctx)
                    else:
                        text = writer.complete(w_system, inputs, stage=f"regress:{case.name}", context=ctx).text
                except ProviderError as e:  # e.g. every attempt was cut off at max_tokens
                    failed.append(f"{name}: {e}")
                    continue
                finally:
                    costs[name] = round(run.cost.total - before, 4)
                fname = f"{case.name}-{k + 1}.md" if modes == ["whole"] else f"{case.name}-{name}.md"
                (out / fname).write_text(text, encoding="utf-8")
                if not split_segments(text):
                    failed.append(f"{name}: no 【第N段】 segments in the reply")
                    continue
                versions[name] = text
        metrics = {name: dict(report(text), cost_usd=costs.get(name, 0.0)) for name, text in versions.items()}
        if failed:
            # a broken sample says nothing about the skill; report it instead of letting the judge veto it
            results["cases"][case.name] = {"error": failed, "worse_than_reference": False, "writer_costs": costs,
                                           "metrics": {n: _short(m) for n, m in metrics.items()}}
            continue

        names = list(versions)
        rng.shuffle(names)
        labels = dict(zip(string.ascii_uppercase, names))
        blind[case.name] = labels
        material = "\n\n".join(f"=================== 版本 {lab} ===================\n{versions[n]}"
                               for lab, n in labels.items())
        user = (f"{JUDGE_NOTE}\n\n# 节目材料\n{inputs}\n\n# {len(labels)} 个版本\n{material}")
        verdicts = {}
        for pid, stance in PERSPECTIVES.items():
            res = _judge(judge, judge_system + "\n\n" + stance, user, case.name, pid, list(labels))
            (out / f"{case.name}-{pid}.json").write_text(res.model_dump_json(indent=2), encoding="utf-8")
            ranking = [labels[x] for x in res.ranking]
            verdicts[pid] = ranking
        worse = all(all(r.index(n) > r.index("reference") for n in names if n != "reference")
                    for r in verdicts.values())
        results["cases"][case.name] = {"rankings": verdicts, "worse_than_reference": worse, "writer_costs": costs,
                                       "metrics": {n: _short(m) for n, m in metrics.items()}}

    (out / "blind-key.json").write_text(json.dumps(blind, ensure_ascii=False, indent=1), encoding="utf-8")
    results["errors"] = [n for n, c in results["cases"].items() if c.get("error")]
    if len(modes) > 1:
        results["modes"] = _mode_summary(results, modes)
    results["passed"] = not results["errors"] and not any(c["worse_than_reference"]
                                                          for c in results["cases"].values())
    results["cost_usd"] = run.cost.total
    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "RESULTS.md").write_text(_results_md(results), encoding="utf-8")
    results["out"] = str(out)
    return results


def _short(m: dict) -> dict:
    return {k: m[k] for k in ("segments", "chars", "mean_sec", "markers", "repeated_6grams", "cost_usd") if k in m}


def _mode_summary(r: dict, modes: list[str]) -> dict:
    """Per writer mode: mean rank (1 = best, over cases × perspectives), failures, writing cost."""
    out = {}
    for mode in modes:
        ranks, fails, cost = [], 0, 0.0
        for c in r["cases"].values():
            fails += sum(1 for e in c.get("error", []) if e.startswith(f"{mode}-"))
            # from writer_costs, not metrics: a failed sample still cost money
            cost += sum(usd for v, usd in c.get("writer_costs", {}).items() if v.startswith(f"{mode}-"))
            for ranking in c.get("rankings", {}).values():
                ranks += [i + 1 for i, v in enumerate(ranking) if v.startswith(f"{mode}-")]
        out[mode] = {"mean_rank": round(sum(ranks) / len(ranks), 2) if ranks else None,
                     "failures": fails, "writer_cost_usd": round(cost, 4)}
    return out


def _results_md(r: dict) -> str:
    lines = [f"# 回归结果：写词 Skill {r['skill_version']}", "",
             f"评审 Skill {r['judge_skill_version']}，花费 {r['cost_usd']:.2f} USD。"
             "盲评标签见 blind-key.json，评审原文见 <用例>-listener.json / -director.json。", "",
             "| 用例 | 听众 | 总监 | 比参考差 |", "|---|---|---|---|"]
    for name, c in r["cases"].items():
        if c.get("error"):
            lines.append(f"| {name} | 没评（新稿生成失败：{'；'.join(c['error'])}） | | |")
            continue
        lines.append(f"| {name} | {' > '.join(c['rankings']['listener'])} | {' > '.join(c['rankings']['director'])} "
                     f"| {'是' if c['worse_than_reference'] else '否'} |")
    if r.get("modes"):
        lines += ["", "## 写法对比（平均名次越小越好，参考稿也参与排名）", "", "| 写法 | 平均名次 | 失败 | 写稿花费 USD |",
                  "|---|---|---|---|"]
        lines += [f"| {m} | {v['mean_rank']} | {v['failures']} | {v['writer_cost_usd']} |" for m, v in r["modes"].items()]
    lines += ["", f"结论：{'通过' if r['passed'] else '没通过'}（每个用例至少有一份新稿在一个视角不输给参考）。", "",
              "## 自动指标", "", "| 用例 | 版本 | 段数 | 字数 | 平均秒数 | 6 字重复 | 套话类 | 花费 USD |", "|---|---|---|---|---|---|---|---|"]
    for name, c in r["cases"].items():
        for v, m in c["metrics"].items():
            lines.append(f"| {name} | {v} | {m['segments']} | {m['chars']} | {m['mean_sec']} | "
                         f"{m['repeated_6grams']} | {sum(m['markers'].values())} | {m.get('cost_usd', '')} |")
    return "\n".join(lines) + "\n"
