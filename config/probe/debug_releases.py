"""Print how S2 ranks the releases of one song (diagnostics for album picking). Usage:
    python config/probe/debug_releases.py "Wonderwall" "Oasis"
"""
import sys

from radio.providers.music import CJK, MusicBrainzMeta
from radio.schemas import SongRef

title, artist = sys.argv[1], sys.argv[2]
mb = MusicBrainzMeta({})
recs = mb._search(title, artist)
print(f"{len(recs)} recordings")
rels = [(r.get("title"), r.get("disambiguation", ""), rel) for r in recs for rel in r.get("releases") or []]
picked = mb._pick_release(recs, cjk=bool(CJK.search(title + artist)))
print("picked:", picked and (picked.get("title"), picked.get("date"), picked.get("status")))
for t, d, rel in sorted(rels, key=lambda x: x[2].get("date") or "9999")[:25]:
    rg = rel.get("release-group") or {}
    print(f"{rel.get('date', '????'):10} {str(rel.get('status')):10} {rg.get('primary-type')}/{rg.get('secondary-types')} "
          f"| {rel.get('title')} | rec: {t} {d}")
