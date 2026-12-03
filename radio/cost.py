"""Per-episode cost ledger with a budget cap (cost.json)."""
from __future__ import annotations

import json
import threading
from pathlib import Path


class BudgetExceeded(RuntimeError):
    pass


class CostLedger:
    def __init__(self, path: Path, budget_usd: float | None = None):
        self.path = Path(path)
        self.budget = budget_usd
        self._lock = threading.Lock()
        self.entries: list[dict] = []
        if self.path.exists():
            self.entries = json.loads(self.path.read_text(encoding="utf-8")).get("entries", [])

    @property
    def total(self) -> float:
        return round(sum(e.get("usd", 0.0) for e in self.entries), 6)

    def record(self, *, stage: str, role: str, provider: str, model: str = "",
               usd: float = 0.0, units: dict | None = None, cached: bool = False) -> None:
        with self._lock:
            self.entries.append({"stage": stage, "role": role, "provider": provider, "model": model,
                                 "usd": round(usd, 6), "units": units or {}, "cached": cached})
            self.save()
            if self.budget is not None and self.total > self.budget:
                raise BudgetExceeded(
                    f"budget {self.budget} USD exceeded at stage {stage} (role {role}, provider {provider}); "
                    f"total {self.total}")

    def check(self, *, stage: str, role: str, provider: str) -> None:
        """Call before every paid request: a resumed episode may already be over budget."""
        if self.budget is not None and self.total > self.budget:
            raise BudgetExceeded(f"budget {self.budget} USD already spent before stage {stage} "
                                 f"(role {role}, provider {provider}); total {self.total}")

    def summary(self) -> dict:
        by_role: dict[str, float] = {}
        by_stage: dict[str, float] = {}
        for e in self.entries:
            by_role[e["role"]] = by_role.get(e["role"], 0) + e["usd"]
            by_stage[e["stage"]] = by_stage.get(e["stage"], 0) + e["usd"]
        return {"total_usd": self.total, "budget_usd": self.budget, "by_role": by_role, "by_stage": by_stage}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"summary": self.summary(), "entries": self.entries},
                                        ensure_ascii=False, indent=2), encoding="utf-8")
