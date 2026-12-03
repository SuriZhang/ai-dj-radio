"""Real S2 backends against recorded-style API answers (the cloud container can't reach these hosts)."""
from urllib.parse import parse_qs, urlparse

import pytest

from radio.providers.base import AudioCandidate, MetaMatch
from radio.providers.music import (CoverArtArchive, Http, LRCLibLyrics, MusicBrainzMeta, YtDlpSource, norm,
                                   parse_lrc, score_candidate)
from radio.schemas import SongRef


class FakeWeb:
    """Routes Http.fetch by (path, predicate on query) to canned bodies; records every call."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, http_self, url, binary=False):
        self.calls.append(url)
        u = urlparse(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        for path, pred, status, body in self.routes:
            if path in u.netloc + u.path and pred(q):
                return status, body
        return 404, None


@pytest.fixture
def web(monkeypatch):
    def install(routes):
        fake = FakeWeb(routes)
        monkeypatch.setattr(Http, "fetch", lambda self, url, binary=False: fake(self, url, binary))
        return fake
    return install


def rec(id, title, artist, length, date, rel_title, primary="Album", secondary=(), status="Official",
        disamb="", score=100, rg="rg-" + "x"):
    return {"id": id, "title": title, "score": score, "length": length, "disambiguation": disamb,
            "first-release-date": date, "artist-credit": [{"name": artist, "artist": {"name": artist}}],
            "releases": [{"id": f"rel-{id}", "title": rel_title, "date": date, "status": status,
                          "release-group": {"id": f"rg-{id}", "primary-type": primary,
                                            "secondary-types": list(secondary)}}]}


MB_TRAVEL = {"recordings": [
    rec("r-live", "旅行的意義", "陳綺貞", 270000, "2002-05-01", "現場", disamb="live, 2002"),
    rec("r-comp", "旅行的意義", "陳綺貞", 255000, "2010-01-01", "精選", primary="Album", secondary=["Compilation"]),
    rec("r-orig", "旅行的意義", "陳綺貞", 254000, "2004-11-26", "華麗的冒險"),
    rec("r-other", "旅行", "別人", 200000, "1999-01-01", "Other"),
]}


def test_musicbrainz_locks_identity_and_earliest_studio_year(web):
    fake = web([("musicbrainz.org/ws/2/recording", lambda q: "旅行的意義" in q["query"], 200, MB_TRAVEL)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="旅行的意义", artist="陈绮贞"))  # simplified in, traditional in MB
    assert m.source == "musicbrainz" and m.recording_mbid == "r-orig"
    assert m.earliest_year == 2004  # the 2002 live recording is another version, not the song's first release
    assert m.album == "华丽的冒险" and m.duration == 254.0 and m.release_group_mbid == "rg-r-orig"
    assert (m.title, m.artist) == ("旅行的意义", "陈绮贞")  # asked in simplified, answered in simplified
    assert len(fake.calls) == 2  # simplified query found nothing, traditional retry did


def test_itunes_fallback_when_musicbrainz_has_nothing(web):
    itunes = {"results": [
        {"trackName": "山丘 (Live)", "artistName": "李宗盛", "releaseDate": "2014-01-01T08:00:00Z",
         "trackTimeMillis": 400000},
        {"trackName": "山丘", "artistName": "李宗盛", "collectionName": "山丘", "releaseDate": "2013-11-18T08:00:00Z",
         "trackTimeMillis": 371000, "artworkUrl100": "https://is1.example/a/100x100bb.jpg"}]}
    web([("musicbrainz.org", lambda q: True, 200, {"recordings": []}),
         ("itunes.apple.com/search", lambda q: True, 200, itunes)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="山丘", artist="李宗盛"))
    assert m.source == "itunes" and m.earliest_year == 2013 and m.duration == 371.0
    assert m.cover_url.endswith("600x600bb.jpg")


def test_song_that_does_not_exist_returns_none(web):
    web([("musicbrainz.org", lambda q: True, 200, {"recordings": []}),
         ("itunes.apple.com", lambda q: True, 200, {"results": []})])
    assert MusicBrainzMeta({}).lookup(SongRef(title="不存在的歌", artist="没有这个人")) is None


LRC = "[00:20.50]第一句\n[00:24.00][01:30.00]副歌\n[03:50.10]最后一句\n"


def test_lrclib_synced_lyrics_and_length_check(web):
    web([("lrclib.net/api/get", lambda q: q.get("duration") == "254", 200,
          {"trackName": "旅行的意義", "artistName": "陳綺貞", "duration": 254, "instrumental": False,
           "syncedLyrics": LRC})])
    lines = LRCLibLyrics({}).synced("旅行的意義", "陳綺貞", 254.2)
    assert [ln.t for ln in lines] == [20.5, 24.0, 90.0, 230.1] and lines[0].text == "第一句"


def test_lrclib_falls_back_to_search_and_rejects_other_edits(web):
    hits = [{"trackName": "旅行的意義", "artistName": "陳綺貞", "duration": 290, "syncedLyrics": LRC},  # MV edit
            {"trackName": "旅行的意義", "artistName": "陳綺貞", "duration": 255, "syncedLyrics": LRC}]
    web([("lrclib.net/api/search", lambda q: True, 200, hits)])
    lrc = LRCLibLyrics({})
    assert lrc.synced("旅行的意義", "陳綺貞", 254.0)[0].t == 20.5
    assert lrc.synced("旅行的意義", "陳綺貞", 330.0) == []  # nothing within 3 s: no timings rather than wrong ones


def test_lrclib_instrumental_flag(web):
    web([("lrclib.net/api/get", lambda q: True, 200,
          {"trackName": "Interlude", "artistName": "X", "duration": 120, "instrumental": True, "syncedLyrics": None})])
    lrc = LRCLibLyrics({})
    assert lrc.is_instrumental("Interlude", "X", 120) and lrc.synced("Interlude", "X", 120) == []


def test_parse_lrc_ignores_metadata_tags():
    lines = parse_lrc("[ar:陳綺貞]\n[offset:0]\n[00:01.00]你好\n")
    assert [(ln.t, ln.text) for ln in lines] == [(1.0, "你好")]


def test_candidate_scoring_prefers_released_recording():
    ref = SongRef(title="旅行的意义", artist="陈绮贞")
    topic = AudioCandidate("u1", "旅行的意義", "陳綺貞 - Topic", 255.0)
    mv = AudioCandidate("u2", "陳綺貞 旅行的意義 MV", "陳綺貞 Cheer Chen", 262.0)
    live = AudioCandidate("u3", "旅行的意義 (Live)", "某频道", 254.0)
    cover = AudioCandidate("u4", "旅行的意義 翻唱", "某人", 254.0)
    s = {c.url: score_candidate(c, ref, 254.0) for c in (topic, mv, live, cover)}
    assert s["u1"] > 3 and s["u2"] == -100 and s["u3"] == -100 and s["u4"] == -100  # MV is 8 s longer


def test_ytdlp_candidates_ranked_and_filtered(monkeypatch):
    entries = [{"id": "a", "title": "旅行的意義 (Live)", "channel": "x", "duration": 254},
               {"id": "b", "title": "旅行的意義", "channel": "陳綺貞 - Topic", "duration": 255},
               {"id": "c", "title": "旅行的意義", "channel": "fan", "duration": 300},
               {"id": "d", "title": "旅行的意義", "channel": "fan2", "duration": 253}]
    src = YtDlpSource({})
    monkeypatch.setattr(src, "search", lambda q: entries)
    cands = src.candidates(SongRef(title="旅行的意义", artist="陈绮贞"), 254.0)
    assert [c.url.rsplit("=", 1)[1] for c in cands] == ["b", "d"]


def test_cover_tries_release_group_then_release(web, tmp_path):
    web([("coverartarchive.org/release/rel-1/front-500", lambda q: True, 200, b"\xff\xd8jpeg")])
    m = MetaMatch(title="t", artist="a", release_mbid="rel-1", release_group_mbid="rg-1")
    p = CoverArtArchive({}).cover(m, tmp_path)
    assert p.read_bytes() == b"\xff\xd8jpeg"


def test_http_answers_are_cached_on_disk(web, tmp_path):
    fake = web([("lrclib.net/api/get", lambda q: True, 200, {"x": 1})])
    h = Http(tmp_path)
    assert h.get_json("https://lrclib.net/api/get", {"a": "1"}) == {"x": 1}
    assert h.get_json("https://lrclib.net/api/get", {"a": "1"}) == {"x": 1}
    assert len(fake.calls) == 1


def test_norm_matches_scripts_and_punctuation():
    assert norm("陳綺貞") == norm("陈绮贞")
    assert norm("Ocean Avenue (Remastered)") == norm("ocean avenue")


def test_album_is_the_original_not_a_compilation_or_romanized_title(web):
    recs = {"recordings": [
        rec("a", "晴天", "周杰倫", 269000, "2003-07-31", "Yeh, Hwei-Mei"),
        rec("b", "晴天", "周杰倫", 269000, "2003-07-31", "葉惠美"),
        rec("c", "晴天", "周杰倫", 270000, "2001-01-01", "Best of", secondary=["Compilation"]),
    ]}
    web([("musicbrainz.org", lambda q: True, 200, recs)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="晴天", artist="周杰伦"))
    assert m.album == "叶惠美"


def test_musicbrainz_503_is_retried(monkeypatch):
    import radio.providers.music as mus

    class R:
        def __init__(self, code):
            self.status_code, self.headers, self.content = code, {"Retry-After": "0"}, b""

        def json(self):
            return {"recordings": []}
    answers = iter([R(503), R(503), R(200)])
    monkeypatch.setattr(mus.requests, "get", lambda *a, **k: next(answers))
    monkeypatch.setattr(mus.time, "sleep", lambda s: None)
    assert Http(None).fetch("https://musicbrainz.org/ws/2/recording?q=x") == (200, {"recordings": []})


def test_lrc_credit_lines_are_not_vocals(web):
    lrc = "[00:00.18]周杰倫 - 晴天\n[00:00.50]詞：周杰倫\n[00:01.00]作曲 : 周杰倫\n[00:28.40]故事的小黃花\n"
    web([("lrclib.net/api/get", lambda q: True, 200,
          {"trackName": "晴天", "artistName": "周杰倫", "duration": 270, "syncedLyrics": lrc})])
    lines = LRCLibLyrics({}).synced("晴天", "周杰倫", 270)
    assert [ln.t for ln in lines] == [28.4]


def test_lyrics_follow_the_script_of_the_request(web):
    web([("lrclib.net/api/get", lambda q: True, 200,
          {"trackName": "晴天", "artistName": "周杰伦", "duration": 270, "syncedLyrics": "[00:28.40]故事的小黃花\n"})])
    assert LRCLibLyrics({}).synced("晴天", "周杰伦", 270)[0].text == "故事的小黄花"


def test_musicbrainz_reads_further_pages_for_famous_songs(web):
    page1 = {"count": 150, "recordings": [rec(f"c{i}", "Wonderwall", "Oasis", 259000, "2009-01-01", "Eden Project 2009",
                                              secondary=["Compilation"]) for i in range(100)]}
    page2 = {"count": 150, "recordings": [rec("orig", "Wonderwall", "Oasis", 258000, "1995-10-02",
                                              "(What's the Story) Morning Glory?")]}
    web([("musicbrainz.org", lambda q: q.get("offset") == "0", 200, page1),
         ("musicbrainz.org", lambda q: q.get("offset") == "100", 200, page2)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="Wonderwall", artist="Oasis"))
    assert m.album == "(What's the Story) Morning Glory?" and m.earliest_year == 1995


def test_promo_and_various_artists_releases_are_not_the_album(web):
    promo = rec("p", "Wonderwall", "Oasis", 259000, "1995-09-01", "Sound Check Volume 2", status="Promotion")
    va = rec("v", "Wonderwall", "Oasis", 259000, "1995-09-15", "Now 32")
    va["releases"][0]["artist-credit"] = [{"name": "Various Artists"}]
    orig = rec("o", "Wonderwall", "Oasis", 258000, "1995-10-02", "(What's the Story) Morning Glory?")
    web([("musicbrainz.org", lambda q: True, 200, {"count": 3, "recordings": [promo, va, orig]})])
    m = MusicBrainzMeta({}).lookup(SongRef(title="Wonderwall", artist="Oasis"))
    assert m.album == "(What's the Story) Morning Glory?"
    assert m.earliest_year == 1995


def test_display_text_uses_phrase_aware_conversion(web):
    web([("lrclib.net/api/get", lambda q: True, 200,
          {"trackName": "晴天", "artistName": "周杰伦", "duration": 270, "syncedLyrics": "[00:32.77]從出生那年就飄著\n"})])
    assert LRCLibLyrics({}).synced("晴天", "周杰伦", 270)[0].text == "从出生那年就飘着"


def test_release_without_official_status_loses_to_the_official_album(web):
    boot = rec("b", "Wonderwall", "Oasis", 259000, "1995-09-01", "Whats The Story Brixton Glory", status=None)
    boot["releases"][0].pop("status")
    orig = rec("o", "Wonderwall", "Oasis", 258000, "1995-10-02", "(What's the Story) Morning Glory?")
    web([("musicbrainz.org", lambda q: True, 200, {"count": 2, "recordings": [boot, orig]})])
    assert MusicBrainzMeta({}).lookup(SongRef(title="Wonderwall", artist="Oasis")).album.startswith("(What's")


def test_year_ignores_bootleg_and_compilation_dates(web):
    orig = rec("o", "Song", "Band", 200000, "1995-10-02", "Album")
    orig["releases"].append({"id": "x", "title": "Greatest", "date": "1990", "status": "Official",
                             "release-group": {"primary-type": "Album", "secondary-types": ["Compilation"]}})
    orig["releases"].append({"id": "y", "title": "Bootleg", "date": "1993", "status": "Bootleg",
                             "release-group": {"primary-type": "Album"}})
    orig["first-release-date"] = "1990"
    web([("musicbrainz.org", lambda q: True, 200, {"count": 1, "recordings": [orig]})])
    assert MusicBrainzMeta({}).lookup(SongRef(title="Song", artist="Band")).earliest_year == 1995


def test_candidate_needs_identity_before_channel_bonus():
    ref = SongRef(title="旅行的意义", artist="陈绮贞")
    wrong_song = AudioCandidate("u1", "完全不同的歌", "陳綺貞 - Topic", 254.0)
    wrong_artist = AudioCandidate("u2", "旅行的意義", "某歌手 - Topic", 254.0)
    label = AudioCandidate("u3", "Some Other Song", "Big Records", 254.0)
    right = AudioCandidate("u4", "旅行的意義", "陳綺貞 - Topic", 254.0)
    s = {c.url: score_candidate(c, ref, 254.0) for c in (wrong_song, wrong_artist, label, right)}
    assert s["u1"] == s["u2"] == s["u3"] == -100 and s["u4"] > 3


def test_download_cache_ignores_partial_files(tmp_path, monkeypatch):
    import hashlib
    import sys
    import types
    cand = AudioCandidate("https://www.youtube.com/watch?v=a", "t", "c", 1.0)
    key = hashlib.md5(cand.url.encode()).hexdigest()[:16]
    (tmp_path / f"{key}.webm.part").write_bytes(b"half")
    (tmp_path / f"{key}.webm.ytdl").write_bytes(b"x")
    calls = []

    class FakeYDL:
        def __init__(self, opts): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def extract_info(self, url, download):
            calls.append(url)
            (tmp_path / f"{key}.webm").write_bytes(b"full")
            return {}
        def prepare_filename(self, info): return str(tmp_path / f"{key}.webm")

    monkeypatch.setitem(sys.modules, "yt_dlp", types.SimpleNamespace(YoutubeDL=FakeYDL))
    src = YtDlpSource({})
    assert src.download(cand, tmp_path).name == f"{key}.webm" and len(calls) == 1
    assert src.download(cand, tmp_path).read_bytes() == b"full" and len(calls) == 1  # cache hit now


def test_empty_channel_is_looked_up_before_scoring(monkeypatch):
    entries = [{"id": "a", "title": "Fast Car (2015 Remaster)", "channel": None, "duration": 297},
               {"id": "b", "title": "Tracy Chapman - Fast car", "channel": "fan", "duration": 297}]
    src = YtDlpSource({})
    monkeypatch.setattr(src, "search", lambda q: entries)
    monkeypatch.setattr(src, "video_info", lambda url: {"channel": "Tracy Chapman", "uploader": "Tracy Chapman - Topic"})
    cands = src.candidates(SongRef(title="Fast Car", artist="Tracy Chapman"), 297.0)
    assert cands[0].channel == "Tracy Chapman - Topic" and cands[0].score >= 3


def test_version_words_handle_traditional_script_and_artist_names():
    from radio.providers.music import version_words
    assert version_words("海闊天空 現場", "海阔天空") == ["现场"]
    assert version_words("鋼琴版 海闊天空", "海阔天空") == ["钢琴版"]
    assert version_words("DJ Snake - Let Me Love You ft. Justin Bieber", "Let Me Love You", "DJ Snake") == []
    assert version_words("DJ Snake - Let Me Love You (Live)", "Let Me Love You", "DJ Snake") == ["live"]


def test_musicbrainz_aggregates_only_the_chosen_song(web):
    mb = {"recordings": [rec("r-stay", "Stay", "Band", 200000, "2000-03-01", "Stay Album"),
                         rec("r-swm", "Stay With Me", "Band", 210000, "1990-01-01", "Old Album")]}
    web([("musicbrainz.org/ws/2/recording", lambda q: True, 200, mb)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="Stay", artist="Band"))
    assert m.recording_mbid == "r-stay" and m.earliest_year == 2000 and m.album == "Stay Album"


def test_lrclib_search_skips_instrumental_versions(web):
    web([("lrclib.net/api/search", lambda q: True, 200, [
        {"trackName": "Stay (Instrumental)", "artistName": "Band", "duration": 200, "instrumental": True},
        {"trackName": "Stay", "artistName": "Band", "duration": 201, "instrumental": False, "syncedLyrics": LRC}])])
    lib = LRCLibLyrics({})
    assert not lib.is_instrumental("Stay", "Band", 200.0)
    assert lib.synced("Stay", "Band", 200.0)


def test_musicbrainz_skips_recordings_released_only_on_live_albums(web):
    mb = {"recordings": [rec("r-live", "Song", "Band", 300000, "1999-01-01", "Live at X", secondary=["Live"]),
                         rec("r-studio", "Song", "Band", 240000, "2001-01-01", "Studio", score=90)]}
    web([("musicbrainz.org/ws/2/recording", lambda q: True, 200, mb)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="Song", artist="Band"))
    assert m.recording_mbid == "r-studio" and m.duration == 240.0 and m.earliest_year == 2001


def test_itunes_prefers_exact_title_over_older_similar_song(web):
    itunes = {"results": [
        {"trackName": "Stay With Me", "artistName": "Band", "releaseDate": "1990-01-01T00:00:00Z", "trackTimeMillis": 1},
        {"trackName": "Stay", "artistName": "Band", "releaseDate": "2000-01-01T00:00:00Z", "trackTimeMillis": 200000}]}
    web([("musicbrainz.org", lambda q: True, 200, {"recordings": []}),
         ("itunes.apple.com/search", lambda q: True, 200, itunes)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="Stay", artist="Band"))
    assert m.title == "Stay" and m.earliest_year == 2000


def test_lrclib_search_keeps_studio_track_on_album_named_live(web):
    web([("lrclib.net/api/search", lambda q: True, 200, [
        {"trackName": "Doll Parts", "artistName": "Hole", "albumName": "Live Through This", "duration": 211,
         "instrumental": False, "syncedLyrics": LRC}])])
    assert LRCLibLyrics({}).synced("Doll Parts", "Hole", 211.0)


def test_musicbrainz_exact_title_beats_higher_api_score(web):
    mb = {"recordings": [rec("r-swm", "Stay With Me", "Band", 210000, "1990-01-01", "Old", score=100),
                         rec("r-stay", "Stay", "Band", 200000, "2000-01-01", "New", score=50)]}
    web([("musicbrainz.org/ws/2/recording", lambda q: True, 200, mb)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="Stay", artist="Band"))
    assert m.recording_mbid == "r-stay" and m.earliest_year == 2000


def test_lrclib_search_prefers_exact_title(web):
    web([("lrclib.net/api/search", lambda q: True, 200, [
        {"trackName": "Stay With Me", "artistName": "Band", "duration": 200, "syncedLyrics": "[00:01.00]wrong\n"},
        {"trackName": "Stay", "artistName": "Band", "duration": 201, "syncedLyrics": LRC}])])
    assert LRCLibLyrics({}).synced("Stay", "Band", 200.0)[0].text == "第一句"


def test_version_words_exempt_only_the_title_occurrence():
    from radio.providers.music import version_words
    assert version_words("Live Forever", "Live Forever", "Oasis") == []
    assert version_words("Live Forever (Live)", "Live Forever", "Oasis") == ["live"]
    assert version_words("Oasis - Live Forever (Remastered)", "Live Forever", "Oasis") == []


def test_itunes_names_follow_the_request_script(web):
    itunes = {"results": [{"trackName": "旅行的意義", "artistName": "陳綺貞", "collectionName": "華麗的冒險",
                           "releaseDate": "2004-11-26T08:00:00Z", "trackTimeMillis": 254000}]}
    web([("musicbrainz.org", lambda q: True, 200, {"recordings": []}),
         ("itunes.apple.com/search", lambda q: True, 200, itunes)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="旅行的意义", artist="陈绮贞"))
    assert (m.title, m.artist, m.album) == ("旅行的意义", "陈绮贞", "华丽的冒险")


def test_musicbrainz_keeps_bracketed_parts_and_artist_apart(web):
    mb = {"recordings": [rec("p1", "Song (Part 1)", "Band", 100000, "1990-01-01", "A"),
                         rec("p2", "Song (Part 2)", "Band", 200000, "2000-01-01", "B"),
                         rec("ob", "Song (Part 2)", "Other Band", 300000, "1980-01-01", "C")]}
    web([("musicbrainz.org/ws/2/recording", lambda q: True, 200, mb)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="Song (Part 2)", artist="Band"))
    assert m.recording_mbid == "p2" and m.duration == 200.0 and m.earliest_year == 2000 and m.album == "B"


def test_musicbrainz_exact_artist_beats_higher_api_score(web):
    mb = {"recordings": [rec("ob", "Song", "Other Band", 300000, "1990-01-01", "C", score=100),
                         rec("b", "Song", "Band", 200000, "2000-01-01", "B", score=50)]}
    web([("musicbrainz.org/ws/2/recording", lambda q: True, 200, mb)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="Song", artist="Band"))
    assert m.recording_mbid == "b" and m.artist == "Band" and m.duration == 200.0


def test_itunes_prefers_exact_artist_over_older_release(web):
    itunes = {"results": [
        {"trackName": "Song", "artistName": "Other Band", "releaseDate": "1990-01-01T00:00:00Z", "trackTimeMillis": 300000},
        {"trackName": "Song", "artistName": "Band", "releaseDate": "2000-01-01T00:00:00Z", "trackTimeMillis": 200000}]}
    web([("musicbrainz.org", lambda q: True, 200, {"recordings": []}),
         ("itunes.apple.com/search", lambda q: True, 200, itunes)])
    m = MusicBrainzMeta({}).lookup(SongRef(title="Song", artist="Band"))
    assert m.artist == "Band" and m.earliest_year == 2000 and m.duration == 200.0


def test_lrclib_search_prefers_exact_artist(web):
    web([("lrclib.net/api/search", lambda q: True, 200, [
        {"trackName": "Song", "artistName": "Other Band", "duration": 200, "syncedLyrics": "[00:01.00]wrong\n"},
        {"trackName": "Song", "artistName": "Band", "duration": 201, "syncedLyrics": LRC}])])
    assert LRCLibLyrics({}).synced("Song", "Band", 200.0)[0].text == "第一句"


def test_lrclib_and_itunes_keep_bracketed_parts_apart(web):
    web([("lrclib.net/api/search", lambda q: True, 200, [
        {"trackName": "Song (Part 1)", "artistName": "Band", "duration": 200, "syncedLyrics": "[00:01.00]wrong\n"},
        {"trackName": "Song (Part 2)", "artistName": "Band", "duration": 201, "syncedLyrics": LRC}]),
         ("musicbrainz.org", lambda q: True, 200, {"recordings": []}),
         ("itunes.apple.com/search", lambda q: True, 200, {"results": [
             {"trackName": "Song (Part 1)", "artistName": "Band", "releaseDate": "1990-01-01", "trackTimeMillis": 1000},
             {"trackName": "Song (Part 2)", "artistName": "Band", "releaseDate": "2000-01-01",
              "trackTimeMillis": 200000}]})])
    assert LRCLibLyrics({}).synced("Song (Part 2)", "Band", 200.0)[0].text == "第一句"
    m = MusicBrainzMeta({}).lookup(SongRef(title="Song (Part 2)", artist="Band"))
    assert m.title == "Song (Part 2)" and m.duration == 200.0


def test_audio_candidate_keeps_bracketed_qualifier():
    ref = SongRef(title="Song (Part 2)", artist="Band")
    p1 = AudioCandidate("u1", "Song (Part 1)", "Band - Topic", 200.0)
    p2 = AudioCandidate("u2", "Song (Part 2)", "Band - Topic", 201.0)
    assert score_candidate(p1, ref, 200.0) == -100 and score_candidate(p2, ref, 200.0) > 3


def test_credit_line_needs_header_shape():
    from radio.providers.music import is_credit_line
    assert is_credit_line("陳綺貞 - 旅行的意義", "旅行的意义", "陈绮贞")
    assert is_credit_line("作词：陈绮贞")
    assert not is_credit_line("Bad company, I can't deny", "Bad Company", "Bad Company")


def test_instrumental_flag_needs_matching_duration(web):
    web([("lrclib.net/api/get", lambda q: True, 200,
          {"trackName": "Song", "artistName": "Band", "duration": 201, "instrumental": True})])
    assert not LRCLibLyrics({"max_duration_diff_s": 0.5}).is_instrumental("Song", "Band", 200.0)
    assert LRCLibLyrics({}).is_instrumental("Song", "Band", 200.0)


def test_album_year_kept_apart_from_song_year(web):
    single = rec("r-single", "Song", "Band", 200000, "2003-05-01", "Song", primary="Single")
    album = rec("r-album", "Song", "Band", 200000, "2004-11-26", "The Album")
    album["releases"].append({"id": "rel-reissue", "title": "The Album", "date": "2014-01-01", "status": "Official",
                              "release-group": {"id": "rg-r-album", "primary-type": "Album", "secondary-types": []}})
    web([("musicbrainz.org/ws/2/recording", lambda q: True, 200, {"recordings": [single, album]})])
    m = MusicBrainzMeta({}).lookup(SongRef(title="Song", artist="Band"))
    assert m.album == "The Album" and m.album_year == 2004 and m.earliest_year == 2003
