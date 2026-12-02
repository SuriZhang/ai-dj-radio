"""An episode is a directory; each stage reads/writes files in it."""
from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from .config import REPO_ROOT, ShowConfig, load_providers
from .cost import CostLedger

T = TypeVar("T", bound=BaseModel)


class Episode:
    def __init__(self, ep_dir: Path, show: ShowConfig, providers_cfg: dict, library_dir: Path | None = None):
        self.dir = Path(ep_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.show = show
        self.providers_cfg = providers_cfg
        self.library = Path(library_dir or REPO_ROOT / "library")
        self.library.mkdir(parents=True, exist_ok=True)
        budget = (providers_cfg.get("budget") or {}).get("per_episode_usd")
        self.cost = CostLedger(self.dir / "cost.json", budget)
        self.log = _episode_logger(self.dir)
        # snapshot the provider config actually used, for later comparison
        (self.dir / "providers.used.yaml").write_text(
            __import__("yaml").safe_dump(providers_cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        self._providers = None

    @classmethod
    def open(cls, ep_dir: Path, show_dir: Path, providers_path: Path | None = None, library_dir: Path | None = None):
        return cls(ep_dir, ShowConfig(show_dir), load_providers(providers_path), library_dir)

    @property
    def providers(self):
        if self._providers is None:
            from .providers import Providers
            self._providers = Providers(self.providers_cfg, self)
        return self._providers

    def p(self, rel: str) -> Path:
        return self.dir / rel

    def exists(self, rel: str) -> bool:
        return (self.dir / rel).exists()

    def read(self, rel: str, model: type[T]) -> T:
        return model.model_validate_json((self.dir / rel).read_text(encoding="utf-8"))

    def read_json(self, rel: str):
        return json.loads((self.dir / rel).read_text(encoding="utf-8"))

    def write(self, rel: str, obj) -> Path:
        path = self.dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(obj, BaseModel):
            text = obj.model_dump_json(indent=2, exclude_none=False)
        else:
            text = json.dumps(obj, ensure_ascii=False, indent=2)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
        return path

    def clear(self, rels: list[str]) -> None:
        for rel in rels:
            path = self.dir / rel
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()


def _episode_logger(ep_dir: Path) -> logging.Logger:
    logger = logging.getLogger(f"radio.{ep_dir.resolve()}")
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fh = logging.FileHandler(ep_dir / "run.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(fh)
        sh = logging.StreamHandler()
        sh.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        logger.addHandler(sh)
        logger.propagate = False
    return logger
