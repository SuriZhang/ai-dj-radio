"""S4 brief: choose 2–3 card items per track for the writer. Ledger-based dedup arrives in M4."""
from __future__ import annotations

from ..schemas import Brief, CardItem

PER_TRACK = 3


def run(ep) -> None:
    cards = ep.read_json("cards.json")["by_track"]
    brief = Brief(items_by_track={k: [CardItem(**i) for i in v[:PER_TRACK]] for k, v in cards.items()})
    ep.write("brief.json", brief)
