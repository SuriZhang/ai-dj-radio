"""S3 cards. M1: only facts already verified in S2 (identity, earliest year, album).

M4 replaces this with the researcher role + retrieval tools + the two-source rule, and a
cross-episode card library in library/cards.sqlite keyed by recording MBID.
"""
from __future__ import annotations

from ..schemas import CardItem, SongsFile


def run(ep) -> None:
    songs = ep.read("songs.json", SongsFile).songs
    cards = {}
    for s in songs:
        key = s.recording_mbid or s.id
        items = []
        src = [f"https://musicbrainz.org/recording/{s.recording_mbid}"] if s.recording_mbid else []
        if s.year:
            items.append(CardItem(id=f"card:{key}#1", text=f"《{s.title}》最早发行于{s.year}年", sources=src))
        if s.album:
            items.append(CardItem(id=f"card:{key}#2", text=f"《{s.title}》收录在专辑《{s.album}》", sources=src))
        if s.album and s.album_year:
            items.append(CardItem(id=f"card:{key}#3", text=f"专辑《{s.album}》发行于{s.album_year}年", sources=src))
        cards[s.id] = [i.model_dump() for i in items]
    ep.write("cards.json", {"by_track": cards, "note": "M1: verified metadata only; research cards come in M4"})
