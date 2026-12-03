"""Resumable orchestrator: each stage reads files and writes files in the episode dir.

    radio run EP --show shows/knowledge             # run whatever is missing (resume)
    radio run EP --show shows/knowledge --from S5   # redo S5 and everything after it
"""
from __future__ import annotations

import json
import time
import traceback
from dataclasses import dataclass
from typing import Callable

from .episode import Episode


@dataclass
class Stage:
    id: str
    name: str
    outputs: list[str]
    fn: Callable[[Episode], None]


def stages() -> list[Stage]:
    from .stages import (s01_plan, s02_verify, s03_cards, s04_brief, s05_script, s06_check, s07_tts, s08_mix,
                         s085_visual, s09_audio_check, s095_video, s10_publish)
    return [
        Stage("S1", "plan", ["plan.json"], s01_plan.run),
        Stage("S2", "verify songs", ["songs.json"], s02_verify.run),
        Stage("S3", "cards", ["cards.json"], s03_cards.run),
        Stage("S4", "brief", ["brief.json"], s04_brief.run),
        Stage("S5", "script", ["script.json"], s05_script.run),
        Stage("S6", "text checks", ["checks.json"], s06_check.run),
        Stage("S7", "tts", ["tts.json"], s07_tts.run),
        Stage("S8", "timeline + mix", ["timeline.json", "final.mp3", "chapters.json"], s08_mix.run),
        Stage("S8.5", "visual timeline", ["visual.json"], s085_visual.run),
        Stage("S9", "audio checks", ["audio_checks.json"], s09_audio_check.run),
        Stage("S9.5", "video", ["episode.mp4"], s095_video.run),
        Stage("S10", "publish package", ["publish/manifest.json"], s10_publish.run),
    ]


class StageFailed(RuntimeError):
    pass


def run(ep: Episode, from_: str | None = None, to: str | None = None) -> dict:
    all_stages = stages()
    ids = [s.id for s in all_stages]
    for x in (from_, to):
        if x is not None and x not in ids:
            raise ValueError(f"unknown stage {x}; stages are {ids}")
    start_i = ids.index(from_) if from_ else 0
    end_i = ids.index(to) if to else len(ids) - 1
    state_path = ep.p("state.json")
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"stages": {}}
    if from_:
        for s in all_stages[start_i:]:
            ep.clear(s.outputs)
            state["stages"].pop(s.id, None)
    for i, s in enumerate(all_stages[: end_i + 1]):
        # outputs alone aren't proof: a stage can write a file and then fail its own validation
        done = all(ep.exists(o) for o in s.outputs) and state["stages"].get(s.id, {}).get("status") == "done"
        if done and (i < start_i or not from_):
            continue
        # this stage reruns, so everything after it was built from stale inputs: rebuild it too
        for later in all_stages[i + 1:]:
            if later.id in state["stages"] or any(ep.exists(o) for o in later.outputs):
                ep.clear(later.outputs)
                state["stages"].pop(later.id, None)
        ep.log.info(f"== {s.id} {s.name}")
        t = time.time()
        try:
            s.fn(ep)
        except Exception as e:  # noqa: BLE001
            ep.clear(s.outputs)  # never leave a half-validated output for the next stage to pick up
            state["stages"][s.id] = {"status": "failed", "error": str(e), "sec": round(time.time() - t, 2)}
            _save(state_path, state)
            ep.log.error(traceback.format_exc())
            raise StageFailed(f"{s.id} {s.name} failed: {e}") from e
        missing = [o for o in s.outputs if not ep.exists(o)]
        if missing:
            raise StageFailed(f"{s.id} did not write {missing}")
        state["stages"][s.id] = {"status": "done", "sec": round(time.time() - t, 2)}
        _save(state_path, state)
    state["cost"] = ep.cost.summary()
    _save(state_path, state)
    return state


def _save(path, state):
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
