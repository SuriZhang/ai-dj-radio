"""Render real audio from a tiny timeline built from sine-wave songs and check the result."""
import copy

import numpy as np

from radio.audio import SR, decode, write_wav
from radio.config import DEFAULT_MIX
from radio.mix.placement import VoiceBlock, VoicePiece
from radio.mix.render import render
from radio.mix.timeline import build_timeline
from radio.schemas import SongAnalysis, VerifiedSong


def tone(path, sec, freq, amp=0.2):
    t = np.arange(int(sec * SR)) / SR
    write_wav(path, (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32))
    return str(path)


def mk_song(tmp, i, dur, first, last):
    p = tone(tmp / f"s{i}.wav", dur, 220 * (i + 1))
    return VerifiedSong(id=f"trk_{i}", title=f"t{i}", artist="a", audio_path=p,
                        analysis=SongAnalysis(duration=dur, first_vocal=first, last_vocal_end=last))


def test_render_ducks_music_under_voice_and_hits_loudness(tmp_path):
    cfg = copy.deepcopy(DEFAULT_MIX)
    songs = [mk_song(tmp_path, 0, 30, 10, 20), mk_song(tmp_path, 1, 30, 14, 25)]
    v = tone(tmp_path / "v.wav", 5.0, 1000, 0.3)
    blocks = [VoiceBlock([], ["silence"]),
              VoiceBlock([VoicePiece(v, 5.0, "seg_01", 0, "测试")], ["bridge"]),
              VoiceBlock([], ["silence"])]
    tl = build_timeline(songs, blocks, cfg)
    assert [p["strategy"] for p in tl.placements] == ["silence", "over_intro", "silence"]
    stats = render(tl, tmp_path / "out.wav", cfg)
    assert abs(stats["output_lufs"] - cfg["loudness"]["target_lufs"]) < 1.0
    out = decode(tmp_path / "out.wav")
    vclip = next(c for c in tl.clips if c.track == "voice")
    music2 = next(c for c in tl.clips if c.meta.get("song") == "trk_1")

    def band_level(a, b, f):
        seg = out[int(a * SR):int(b * SR), 0]
        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
        freqs = np.fft.rfftfreq(len(seg), 1 / SR)
        return spec[(freqs > f - 20) & (freqs < f + 20)].max()

    under = band_level(vclip.start + 1, vclip.end - 1, 440)  # song 2 while talking
    after = band_level(music2.start + 17, music2.start + 20, 440)  # song 2 after release
    assert 20 * np.log10(after / under) > 10  # ducked by >10 dB
    # songs play in full
    assert abs(music2.length() - 30) < 1e-6


def test_written_pauses_are_not_silence_errors():
    from radio.schemas import Clip, Timeline
    from radio.stages.s09_audio_check import unplanned_silences
    clips = [Clip(id="v0", track="voice", source="a.wav", src_in=0, src_out=5, start=10),
             Clip(id="v1", track="voice", source="b.wav", src_in=0, src_out=5, start=19)]  # [pause:4] between
    tl = Timeline(sample_rate=44100, duration=30, clips=clips, automation=[], markers=[], placements=[])
    assert unplanned_silences(tl, [(15.0, 19.0)]) == []          # planned gap
    assert unplanned_silences(tl, [(11.0, 14.5)]) == [(11.0, 14.5)]  # a voice clip went quiet


def test_video_overlays_follow_the_output_resolution():
    from radio.visual.render import overlay_layout
    for W, H in ((1920, 1080), (1280, 720), (960, 540)):
        L = overlay_layout(W, H)
        x, y, w, h = L["wave"]
        assert x + w <= W and y + h <= H
        for key in ("now_playing", "talk_cover"):
            cx, cy, size = L[key]
            assert cx + size <= W and cy + size <= H
    assert overlay_layout(1280, 720)["wave"][:2] == (840, 217)
