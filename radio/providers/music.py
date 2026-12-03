"""Real S2 backends: MusicBrainz (+ iTunes fallback), LRCLIB, yt-dlp, Cover Art Archive.

All network access goes through `Http`, which rate-limits per host, sends a User-Agent, retries
transient errors and caches JSON answers on disk (library/http_cache), so a rerun of an episode
does not hit the APIs again. These hosts are not reachable from the cloud container: real runs
happen on Suri's computer; tests feed recorded responses through `Http.fetch`.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlencode, urlparse

import requests

from ..schemas import LyricLine, SongRef
from .base import AudioCandidate, MetaMatch

DEFAULT_UA = "radio-pipeline/0.1"  # set MUSICBRAINZ_USER_AGENT in .env (MusicBrainz asks for app name + contact)

# ---------------------------------------------------------------- text matching
try:
    from opencc import OpenCC
    _T2S = OpenCC("t2s")  # character level: for matching
    _TW2SP = OpenCC("tw2sp")  # Taiwan usage with phrases (飄著 -> 飘着): for text people read
except Exception:  # noqa: BLE001 - optional: without it, traditional/simplified won't match
    _T2S = _TW2SP = None

_BRACKETS = re.compile(r"[\(\[（【].*?[\)\]）】]")
_PUNCT = re.compile(r"[\s\-_'\"’‘“”.,!?，。！？、:：;；/&·・~～]+")


def norm(s: str | None, keep_brackets: bool = False) -> str:
    """Comparable form: NFKC, lower-case, simplified Chinese, no punctuation (and no bracketed notes)."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s).lower()
    if _T2S:
        s = _T2S.convert(s)
    if not keep_brackets:
        s = _BRACKETS.sub("", s)
    return _PUNCT.sub("", s)


def similar(a: str | None, b: str | None) -> float:
    """1.0 equal, 0.8 one contains the other, else character-overlap ratio."""
    x, y = norm(a), norm(b)
    if not x or not y:
        return 0.0
    if x == y:
        return 1.0
    if x in y or y in x:
        return 0.8
    common = sum(min(x.count(c), y.count(c)) for c in set(x))
    return 0.6 * common / max(len(x), len(y))


VERSION_WORDS = ("live", "现场", "演唱会", "cover", "翻唱", "伴奏", "instrumental", "karaoke", "ktv", "remix",
                 "dj", "sped up", "slowed", "8d", "reverb", "nightcore", "铃声", "片段", "女声版", "男声版",
                 "acoustic", "demo", "钢琴版", "piano version")


def version_words(text: str, allowed: str = "", artist: str = "") -> list[str]:
    """Words marking a non-original version, ignoring the requested title's own words ("Live Forever")
    and the artist's name ("DJ Snake") but not extra annotations ("Live Forever (Live)").
    Compared in simplified Chinese."""
    def simp(x: str | None) -> str:
        x = unicodedata.normalize("NFKC", x or "").lower()
        return _T2S.convert(x) if _T2S else x
    t, a, who = simp(text), simp(allowed), simp(artist).strip()
    if who:
        t = t.replace(who, " ")
    a = a.strip()
    if a and a in t:
        t, a = t.replace(a, " ", 1), ""  # drop the title once; what's left is annotation

    def count(w: str, x: str) -> int:
        return len(re.findall(rf"(?<![a-z]){re.escape(w)}(?![a-z])", x))
    # title not found verbatim (other punctuation): a word counts only if it appears more often than in the title
    return [w for w in VERSION_WORDS if count(w, t) > count(w, a)]


CJK = re.compile(r"[\u3400-\u9fff]")


def to_script(text: str | None, like: str) -> str | None:
    """Convert traditional to simplified when the request was written in simplified Chinese."""
    if not text or _T2S is None or not CJK.search(like or ""):
        return text
    return _TW2SP.convert(text) if _T2S.convert(like) == like else text


def same_title(a: str | None, b: str | None) -> bool:
    """Equal including bracketed qualifiers ("Song (Part 2)" is not "Song (Part 1)")."""
    return norm(a, keep_brackets=True) == norm(b, keep_brackets=True)


def year_of(date: str | None) -> Optional[int]:
    m = re.match(r"(\d{4})", date or "")
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- HTTP
class Http:
    _locks: dict[str, threading.Lock] = {}
    _last: dict[str, float] = {}

    def __init__(self, cache_dir: Optional[Path], user_agent: Optional[str] = None, min_interval: dict | None = None,
                 retries: int = 5, timeout: float = 20.0):
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.ua = user_agent or os.environ.get("MUSICBRAINZ_USER_AGENT") or DEFAULT_UA
        self.min_interval = {"musicbrainz.org": 1.1, "coverartarchive.org": 0.2, "lrclib.net": 0.2,
                             "itunes.apple.com": 3.0, **(min_interval or {})}
        self.retries, self.timeout = retries, timeout

    def _wait(self, host: str) -> None:
        lock = self._locks.setdefault(host, threading.Lock())
        with lock:
            gap = self.min_interval.get(host, 0.0) - (time.monotonic() - self._last.get(host, 0.0))
            if gap > 0:
                time.sleep(gap)
            self._last[host] = time.monotonic()

    def fetch(self, url: str, *, binary: bool = False) -> tuple[int, Any]:
        """(status, body). JSON bodies are parsed; 404 is an answer, not an error."""
        host = urlparse(url).hostname or ""
        err: Exception | None = None
        for attempt in range(self.retries):
            self._wait(host)
            try:
                r = requests.get(url, headers={"User-Agent": self.ua, "Accept": "application/json"},
                                 timeout=self.timeout, allow_redirects=True)
            except requests.RequestException as e:
                err = e
            else:
                if r.status_code in (429, 500, 502, 503, 504):
                    err = RuntimeError(f"{host} answered {r.status_code}")
                    try:  # MusicBrainz throttles with 503 and says how long to wait
                        wait = float(r.headers.get("Retry-After", ""))
                    except ValueError:
                        wait = 0.0
                    time.sleep(min(max(wait, 2.0 * 2 ** attempt), 30))
                    continue
                if r.status_code >= 400:
                    return r.status_code, None
                return r.status_code, (r.content if binary else r.json())
            time.sleep(min(2 ** attempt, 8))
        raise RuntimeError(f"GET {url} failed: {err}")

    def get_json(self, base: str, params: dict | None = None) -> Optional[Any]:
        """Cached JSON GET; None for 404."""
        url = base + ("?" + urlencode(params) if params else "")
        path = None
        if self.cache_dir:
            path = self.cache_dir / (hashlib.md5(url.encode()).hexdigest() + ".json")
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8"))["body"]
        status, body = self.fetch(url)
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"url": url, "status": status, "body": body}, ensure_ascii=False),
                            encoding="utf-8")
        return body


def _http(cfg: dict, episode) -> Http:
    lib = getattr(episode, "library", None)
    return Http(Path(lib) / "http_cache" if lib else None, cfg.get("user_agent"), cfg.get("min_interval_s"))


# ---------------------------------------------------------------- MusicBrainz (+ iTunes)
MB = "https://musicbrainz.org/ws/2"


class MusicBrainzMeta:
    """Locks identity and the earliest release year across all studio recordings of the song."""
    name = "musicbrainz"

    def __init__(self, cfg: dict, episode=None):
        self.cfg, self.http = cfg, _http(cfg, episode)
        self.itunes = cfg.get("itunes_fallback", True)
        self.min_score = float(cfg.get("min_score", 1.4))

    def lookup(self, ref: SongRef) -> Optional[MetaMatch]:
        return self._musicbrainz(ref) or (self._itunes(ref) if self.itunes else None)

    # ---- MusicBrainz
    def _search(self, title: str, artist: str) -> list[dict]:
        q = f'recording:"{title}" AND artist:"{artist}"'
        out: list[dict] = []
        # famous songs have 100+ recordings (live, demos, compilations); the original album one can rank low
        for page in range(int(self.cfg.get("max_pages", 3))):
            body = self.http.get_json(f"{MB}/recording", {"query": q, "fmt": "json", "limit": 100,
                                                          "offset": page * 100}) or {}
            out += body.get("recordings", [])
            if len(out) >= int(body.get("count", 0)) or not body.get("recordings"):
                break
        return out

    def _musicbrainz(self, ref: SongRef) -> Optional[MetaMatch]:
        recs = self._search(ref.title, ref.artist)
        if not recs and _T2S is not None:
            # MusicBrainz often stores Chinese names in traditional script
            t = OpenCC("s2t")
            recs = self._search(t.convert(ref.title), t.convert(ref.artist))
        scored = []
        for r in recs:
            credit = "".join(c.get("name", "") + c.get("joinphrase", "") for c in r.get("artist-credit", []))
            aliases = [c.get("artist", {}).get("name", "") for c in r.get("artist-credit", [])]
            s_title = similar(r.get("title"), ref.title)
            s_artist = max([similar(credit, ref.artist)] + [similar(a, ref.artist) for a in aliases])
            if s_title < 0.8 or s_artist < 0.8:
                continue
            if version_words(f"{r.get('title', '')} {r.get('disambiguation', '')}", ref.title, ref.artist):
                continue  # live / remix / cover recordings are other versions, not the song
            rels = r.get("releases") or []
            if rels and all("Live" in ((rel.get("release-group") or {}).get("secondary-types") or []) for rel in rels):
                continue  # only ever released on live albums: a live recording even if its title doesn't say so
            score = s_title + s_artist + float(r.get("score", 0)) / 200
            if ref.album and any(similar(rel.get("title"), ref.album) >= 0.8 for rel in r.get("releases", [])):
                score += 0.3
            scored.append((score, r, credit))
        if not scored:
            return None
        def plain_album(r):
            return any((rel.get("release-group") or {}).get("primary-type") == "Album"
                       and not (rel.get("release-group") or {}).get("secondary-types") for rel in r.get("releases", []))
        # equally good matches: the original album recording, then the earliest one (not a compilation re-issue)
        # song identity first: an exact title beats a longer title that only contains it ("Stay" vs "Stay With Me")
        # and bracketed qualifiers count when they match exactly ("Song (Part 2)" over "Song (Part 1)")
        def exact(t):
            return same_title(t, ref.title)
        def artist_sim(r, credit):
            names = [credit] + [c.get("artist", {}).get("name", "") for c in r.get("artist-credit", [])]
            return max(similar(n, ref.artist) for n in names)
        scored.sort(key=lambda x: (-similar(x[1].get("title"), ref.title), not exact(x[1].get("title")),
                                   -artist_sim(x[1], x[2]),
                                   -round(x[0], 1), not plain_album(x[1]),
                                   x[1].get("first-release-date") or "9999"))
        best_score, best, credit = scored[0]
        if best_score < self.min_score:
            return None
        # aggregate only recordings of the chosen song ("Stay With Me" must not lend "Stay" its year or album)
        # and only the chosen artist's ("Other Band" must not lend "Band" its release)
        scored = [x for x in scored if norm(x[1].get("title"), keep_brackets=True)
                  == norm(best.get("title"), keep_brackets=True) and norm(x[2]) == norm(credit)]
        # the same song is often several recordings (remaster, compilation): earliest date over all of them
        # only real releases of the song count: official or promo, not compilations/live/bootlegs
        # (bootleg dates are guesses, and a compilation can carry a wrong or re-issue date)
        def counts(rel):
            rg = rel.get("release-group") or {}
            return rel.get("status") in ("Official", "Promotion") and not set(rg.get("secondary-types") or []) & {
                "Compilation", "Live", "DJ-mix", "Mixtape/Street", "Demo"}
        all_rels = [rel for _, r, _ in scored for rel in r.get("releases", [])]
        dates = [rel.get("date") for rel in all_rels if counts(rel) and year_of(rel.get("date"))] or \
            [d for _, r, _ in scored for d in [r.get("first-release-date")]
             + [rel.get("date") for rel in r.get("releases", [])] if year_of(d)]
        earliest = min((year_of(d) for d in dates), default=None)
        lengths = [r.get("length") for _, r, _ in scored if r.get("length")]
        length = best.get("length") or (sorted(lengths)[len(lengths) // 2] if lengths else None)
        rel = self._pick_release([r for _, r, _ in scored], cjk=bool(CJK.search(ref.title + ref.artist)))
        album = (rel or {}).get("title") or ref.album
        # the album's own year: earliest release in the chosen release group (an album can be reissued)
        rg_id = ((rel or {}).get("release-group") or {}).get("id")
        album_dates = [r2.get("date") for _, r, _ in scored for r2 in r.get("releases", [])
                       if rg_id and ((r2.get("release-group") or {}).get("id") == rg_id) and year_of(r2.get("date"))]
        album_year = min((year_of(d) for d in album_dates), default=year_of((rel or {}).get("date")))
        return MetaMatch(
            # names as the request wrote them when they are the same song (simplified stays simplified)
            title=ref.title if norm(ref.title) == norm(best.get("title")) else to_script(best.get("title"), ref.title),
            artist=ref.artist if norm(ref.artist) == norm(credit) else to_script(credit or ref.artist, ref.title),
            album=to_script(album, ref.title + ref.artist), earliest_year=earliest,
            album_year=album_year if (rel or {}).get("title") else None,
            duration=round(length / 1000, 2) if length else None, recording_mbid=best.get("id"),
            release_mbid=(rel or {}).get("id"),
            release_group_mbid=((rel or {}).get("release-group") or {}).get("id"),
            isrc=(best.get("isrcs") or [None])[0], score=round(best_score, 3), source="musicbrainz")

    @staticmethod
    def _pick_release(recs: list[dict], cjk: bool = False) -> Optional[dict]:
        """The song's original album: earliest official non-compilation album over all matching recordings.

        Singles/EPs come next, compilations last. For a Chinese request, a release titled in CJK beats a
        romanized one ("葉惠美" over "Yeh, Hwei-Mei").
        """
        rels = [rel for r in recs for rel in (r.get("releases") or [])]

        def various(r):
            return any(norm(c.get("name")) in ("variousartists", "群星", "合辑")
                       for c in r.get("artist-credit") or [])

        def key(r):
            rg = r.get("release-group") or {}
            own = not rg.get("secondary-types") and not various(r)
            status = {"Official": 0, None: 1}.get(r.get("status"), 2)  # unknown status may be a bootleg
            kind = 0 if own and rg.get("primary-type") == "Album" else \
                1 if own and rg.get("primary-type") in ("Single", "EP") else 2  # promos, VA samplers, compilations
            return (status, kind, cjk and not CJK.search(r.get("title") or ""), r.get("date") or "9999")
        return sorted(rels, key=key)[0] if rels else None

    # ---- iTunes (no login; one market's catalogue, release dates are not always the first release)
    def _itunes(self, ref: SongRef) -> Optional[MetaMatch]:
        body = self.http.get_json("https://itunes.apple.com/search", {
            "term": f"{ref.artist} {ref.title}", "entity": "song", "limit": 25,
            "country": self.cfg.get("itunes_country", "TW")}) or {}
        ok = [r for r in body.get("results", [])
              if similar(r.get("trackName"), ref.title) >= 0.8 and similar(r.get("artistName"), ref.artist) >= 0.8
              and not version_words(r.get("trackName", ""), ref.title, ref.artist)]
        if not ok:
            return None
        # identity first (title, then artist: "Stay" over "Stay With Me", "Band" over "Other Band"),
        # then the earliest release of that song
        def ident(r):
            return (similar(r.get("trackName"), ref.title), same_title(r.get("trackName"), ref.title),
                    similar(r.get("artistName"), ref.artist))
        top = max(ident(r) for r in ok)
        best = min((r for r in ok if ident(r) == top), key=lambda r: r.get("releaseDate") or "9")
        art = best.get("artworkUrl100")
        return MetaMatch(
            # same naming rule as MusicBrainz: keep the request's form, else convert to the request's script
            title=ref.title if norm(ref.title) == norm(best["trackName"]) else to_script(best["trackName"], ref.title),
            artist=ref.artist if norm(ref.artist) == norm(best["artistName"])
            else to_script(best["artistName"], ref.title),
            album=to_script(best.get("collectionName"), ref.title + ref.artist),
            earliest_year=year_of(best.get("releaseDate")),
            album_year=year_of(best.get("releaseDate")),  # iTunes dates the track by its collection
            duration=round(best["trackTimeMillis"] / 1000, 2) if best.get("trackTimeMillis") else None,
            isrc=None, score=1.0, cover_url=art.replace("100x100bb", "600x600bb") if art else None,
            source="itunes")


# ---------------------------------------------------------------- LRCLIB
def parse_lrc(text: str) -> list[LyricLine]:
    out = []
    for line in (text or "").splitlines():
        stamps = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", line)
        words = re.sub(r"\[[^\]]*\]", "", line).strip()
        for mm, ss in stamps:
            out.append(LyricLine(t=round(int(mm) * 60 + float(ss), 2), text=words))
    out.sort(key=lambda x: x.t)
    return out


CREDIT = re.compile(r"^\s*(作词|作曲|编曲|填词|词|曲|制作人|制作|监制|混音|录音|母带|和声|配唱|吉他|贝斯|鼓|键盘|弦乐|"
                    r"出品|发行|op|sp|lyrics?|lyricist|composer|composed|arranged|arranger|producer|produced|"
                    r"written|mixed|mastered|vocals?)\s*(by)?\s*[:：]", re.I)


def is_credit_line(text: str, title: str = "", artist: str = "") -> bool:
    """LRC files often open with credits ("作词：方文山") or "artist - title"; those are not sung."""
    t = _T2S.convert(text) if _T2S else text
    if CREDIT.match(t):
        return True
    # a header line is just "artist - title" (either order); a sung line that merely contains both is lyrics
    n, ti, ar = norm(text), norm(title), norm(artist)
    return bool(n and ti and ar) and n in (ar + ti, ti + ar)


class LRCLibLyrics:
    name = "lrclib"
    BASE = "https://lrclib.net/api"

    def __init__(self, cfg: dict, episode=None):
        self.cfg, self.http = cfg, _http(cfg, episode)
        self.max_dur_diff = float(cfg.get("max_duration_diff_s", 3.0))

    def _record(self, title: str, artist: str, duration: Optional[float]) -> Optional[dict]:
        params = {"track_name": title, "artist_name": artist}
        if duration:
            params["duration"] = int(round(duration))
        rec = self.http.get_json(f"{self.BASE}/get", params)
        if rec:
            return rec
        # /get needs an exact match; /search is fuzzy, so check title, artist and length ourselves
        hits = self.http.get_json(f"{self.BASE}/search", {"track_name": title, "artist_name": artist}) or []
        ok = [h for h in hits if similar(h.get("trackName"), title) >= 0.8
              and not version_words(h.get("trackName", ""), title, artist)  # album names ("Live Through This") don't count
              and similar(h.get("artistName"), artist) >= 0.8
              and (not duration or not h.get("duration") or abs(h["duration"] - duration) <= self.max_dur_diff)]
        ok.sort(key=lambda h: (-similar(h.get("trackName"), title), not same_title(h.get("trackName"), title),
                               -similar(h.get("artistName"), artist),
                               not h.get("syncedLyrics"), abs((h.get("duration") or 0) - (duration or 0))))
        return ok[0] if ok else None

    def synced(self, title: str, artist: str, duration: Optional[float]) -> list[LyricLine]:
        rec = self._record(title, artist, duration)
        if not rec or rec.get("instrumental"):
            return []
        if duration and rec.get("duration") and abs(rec["duration"] - duration) > self.max_dur_diff:
            return []  # timestamps from another edit would put talk on the vocals
        # shown as subtitles: same script as the request (simplified request -> simplified lyrics)
        return [LyricLine(t=ln.t, text=to_script(ln.text, title + artist))
                for ln in parse_lrc(rec.get("syncedLyrics") or "")
                if ln.text.strip() and not is_credit_line(ln.text, title, artist)]

    def is_instrumental(self, title: str, artist: str, duration: Optional[float]) -> bool:
        rec = self._record(title, artist, duration)
        if not rec or (duration and rec.get("duration") and abs(rec["duration"] - duration) > self.max_dur_diff):
            return False  # same rule as synced(): another edit can't vouch that this audio has no vocals
        return bool(rec.get("instrumental"))


# ---------------------------------------------------------------- Cover Art Archive (+ iTunes artwork)
class CoverArtArchive:
    name = "coverartarchive"

    def __init__(self, cfg: dict, episode=None):
        self.cfg, self.http = cfg, _http(cfg, episode)
        self.size = int(cfg.get("size", 500))

    def cover(self, match: MetaMatch, out_dir: Path) -> Optional[Path]:
        urls = []
        if match.release_group_mbid:
            urls.append(f"https://coverartarchive.org/release-group/{match.release_group_mbid}/front-{self.size}")
        if match.release_mbid:
            urls.append(f"https://coverartarchive.org/release/{match.release_mbid}/front-{self.size}")
        if match.cover_url:
            urls.append(match.cover_url)
        for url in urls:
            out = Path(out_dir) / (hashlib.md5(url.encode()).hexdigest() + ".jpg")
            if out.exists() and out.stat().st_size > 0:
                return out
            try:
                status, data = self.http.fetch(url, binary=True)
            except RuntimeError:
                continue
            if status == 200 and data:
                out.write_bytes(data)
                return out
        return None


# ---------------------------------------------------------------- yt-dlp
class YtDlpSource:
    """Searches YouTube, scores candidates (length, channel, title words), downloads the best audio."""
    name = "ytdlp"

    def __init__(self, cfg: dict, episode=None):
        self.cfg = cfg
        self.n = int(cfg.get("search_results", 8))
        self.max_lookups = int(cfg.get("channel_lookups", 4))
        self.cookies = cfg.get("cookies_from_browser") or os.environ.get("YTDLP_COOKIES_FROM_BROWSER")

    def _opts(self, **extra) -> dict:
        o = {"quiet": True, "no_warnings": True, "noplaylist": True, **extra}
        if self.cookies:
            o["cookiesfrombrowser"] = (self.cookies,)
        return o

    def search(self, query: str) -> list[dict]:
        import yt_dlp
        with yt_dlp.YoutubeDL(self._opts(extract_flat="in_playlist")) as ydl:
            info = ydl.extract_info(f"ytsearch{self.n}:{query}", download=False) or {}
        return [e for e in info.get("entries") or [] if e]

    def video_info(self, url: str) -> dict:
        """Full metadata for one video (flat search often leaves the channel empty, e.g. on "- Topic" uploads)."""
        import yt_dlp
        with yt_dlp.YoutubeDL(self._opts()) as ydl:
            return ydl.extract_info(url, download=False) or {}

    def candidates(self, ref: SongRef, expected_duration: Optional[float]) -> list[AudioCandidate]:
        seen, out, lookups = set(), [], 0
        for query in (f"{ref.artist} {ref.title}", f"{ref.artist} - {ref.title} official audio"):
            for e in self.search(query):
                vid = e.get("id")
                if not vid or vid in seen or not e.get("duration"):
                    continue
                seen.add(vid)
                cand = AudioCandidate(url=e.get("url") or f"https://www.youtube.com/watch?v={vid}",
                                      title=e.get("title") or "", channel=e.get("channel") or e.get("uploader") or "",
                                      duration=float(e["duration"]))
                cand.score = score_candidate(cand, ref, expected_duration)
                if cand.score > -50 and not cand.channel and lookups < self.max_lookups:
                    lookups += 1
                    try:
                        full = self.video_info(cand.url)
                        names = [full.get("uploader") or "", full.get("channel") or ""]
                        # full metadata gives "channel" without the " - Topic" suffix; "uploader" keeps it
                        cand.channel = next((n for n in names if n.endswith("- Topic")), names[1] or names[0])
                        cand.score = score_candidate(cand, ref, expected_duration)
                    except Exception:
                        pass  # keep the flat-search score
                if cand.score > -50:
                    out.append(cand)
            if any(c.score >= 3 for c in out):
                break  # a "- Topic" or official upload with the right length: no need for a second search
        return sorted(out, key=lambda c: -c.score)

    def download(self, cand: AudioCandidate, out_dir: Path) -> Path:
        import yt_dlp
        key = hashlib.md5(cand.url.encode()).hexdigest()[:16]
        hit = _finished_download(Path(out_dir), key)
        if hit:
            return hit
        opts = self._opts(format="bestaudio/best", outtmpl=str(Path(out_dir) / f"{key}.%(ext)s"))
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(cand.url, download=True)
            path = Path(ydl.prepare_filename(info))
        if not path.exists():
            path = _finished_download(Path(out_dir), key)
            if path is None:
                raise RuntimeError(f"yt-dlp left no finished file for {cand.url}")
        return path


_PARTIAL_SUFFIXES = {".part", ".ytdl", ".temp", ".tmp"}


def _finished_download(out_dir: Path, key: str) -> Optional[Path]:
    """A completed media file for this key, ignoring yt-dlp's partial/temp files from an interrupted run."""
    for p in sorted(out_dir.glob(key + ".*")):
        if any(suf in _PARTIAL_SUFFIXES for suf in p.suffixes) or p.stat().st_size == 0:
            continue
        return p
    return None


def score_candidate(c: AudioCandidate, ref: SongRef, expected: Optional[float]) -> float:
    """Higher is better; <= -50 means reject. Length and version words dominate."""
    s = 0.0
    if expected:
        diff = abs(c.duration - expected)
        if diff > 5.0:
            return -100.0  # another edit: LRC timings and the announced length would be wrong
        s += 2.0 - diff / 2.5
    if version_words(c.title, ref.title, ref.artist):
        return -100.0
    # Identity first: the upload must name the song, or no channel bonus can make up for it.
    title_sim = similar(c.title, ref.title)
    if title_sim < 0.8:
        return -100.0
    full = norm(ref.title, keep_brackets=True)
    if full != norm(ref.title) and full not in norm(c.title, keep_brackets=True):
        return -100.0  # the request's bracketed qualifier ("Part 2") must be in the upload's title
    channel = c.channel or ""
    artist = norm(ref.artist)
    if channel.endswith("- Topic"):
        # Auto-generated upload of a released recording, but only if it is this artist's.
        if similar(channel[: -len("- Topic")], ref.artist) < 0.8:
            return -100.0
        s += 2.0
    elif artist and artist in norm(channel):
        s += 1.5  # the artist's own channel
    elif any(w in channel.lower() for w in ("vevo", "official", "官方", "records")):
        s += 0.7 if artist and artist in norm(c.title) else 0.0
    if title_sim == 1.0:
        s += 0.5
    if re.search(r"\bmv\b|music video", c.title.lower()):
        s -= 0.8  # MV edits often add intros/outros
    return round(s, 3)
