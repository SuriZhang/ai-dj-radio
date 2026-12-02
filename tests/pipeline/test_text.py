from radio.providers.markers import (split_long_pauses, strip_markers, to_doubao, to_fish, to_minimax,
                                     unknown_brackets)
from radio.text.normalize import int_to_hanzi, normalize_for_tts


def test_marker_translation_per_provider():
    t = "你好[pause:0.6]我们[laugh]开始[style:soft]吧[pause:2]下一句"
    assert to_fish(t) == "你好[break]我们[laughing]开始[soft]吧[long-break]下一句"
    assert to_minimax(t) == "你好<#0.60#>我们(laughs)开始吧<#2.00#>下一句"
    assert to_doubao(t) == "你好……我们[笑声]开始[soft]吧……下一句"
    assert strip_markers(t) == "你好我们开始吧下一句"


def test_minimax_never_emits_adjacent_pauses():
    assert to_minimax("甲[pause:0.3][pause:1]乙") == "甲<#1.00#>乙"


def test_unknown_brackets_are_flagged():
    assert unknown_brackets("好的[轻松地]开始[pause:1]") == ["[轻松地]"]


def test_long_pauses_split_only_without_exact_pause_support():
    t = "前半[pause:2]后半"
    assert split_long_pauses(t, "minimax") == [(t, 0.0)]
    assert split_long_pauses(t, "fish") == [("前半", 2.0), ("后半", 0.0)]


def test_normalize():
    assert normalize_for_tts("@陈绮贞 1999年发了2张专辑（据说）") == "陈绮贞 一九九九年发了两张专辑"
    assert normalize_for_tts("90年代的第3首") == "九十年代的第三首"
    assert normalize_for_tts("停一下[pause:0.6]") == "停一下[pause:0.6]"
    assert int_to_hanzi(12000) == "一万二千"
    assert int_to_hanzi(105) == "一百零五"
    assert int_to_hanzi(15) == "十五"


def test_broken_tts_cache_entries_are_resynthesized(tmp_path):
    import pytest
    from radio.providers.mock import MockTTS
    from radio.stages.s07_tts import _synthesize_into_cache, _valid_hit
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "k1.mp3").write_bytes(b"truncated")  # left behind by a bad response
    assert _valid_hit(cache, "k1") is None and not (cache / "k1.mp3").exists()

    class Broken:
        def synthesize(self, text, out, voice):
            out.write_bytes(b"junk")
            raise RuntimeError("probe failed")
    with pytest.raises(RuntimeError):
        _synthesize_into_cache(Broken(), "你好", {}, cache, "k2")
    assert list(cache.glob("k2.*")) == [] and list((cache / ".partial").glob("*")) == []
    hit, _ = _synthesize_into_cache(MockTTS("mock", {}), "你好", {}, cache, "k3")
    assert _valid_hit(cache, "k3") == hit


def test_tts_cache_key_follows_backend_settings():
    from radio.providers.mock import MockTTS
    from radio.stages.s07_tts import _backend_identity
    cfg = {"tts": {"providers": {"fish": {"kind": "fish", "model": "s3-pro", "api_key_env": "FISH_API_KEY",
                                          "usd_per_1k_chars": 0.015}}}}
    a = _backend_identity(MockTTS("fish", {}), cfg, "fish")
    cfg["tts"]["providers"]["fish"]["model"] = "s2.1-pro"
    b = _backend_identity(MockTTS("fish", {}), cfg, "fish")
    assert a != b and "FISH_API_KEY" not in a and "0.015" not in a
