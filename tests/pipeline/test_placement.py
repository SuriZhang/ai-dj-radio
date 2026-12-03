"""Placement strategies are tested on durations only: no audio needed."""
import copy

from radio.config import DEFAULT_MIX, deep_merge
from radio.mix.placement import GapContext, VoiceBlock, VoicePiece, choose
from radio.schemas import SongAnalysis

CFG = copy.deepcopy(DEFAULT_MIX)


def song(first, last_end, dur):
    return SongAnalysis(duration=dur, first_vocal=first, last_vocal_end=last_end)


def block(*durs, types=("bridge",)):
    return VoiceBlock([VoicePiece(f"v{i}.wav", d, "seg", i) for i, d in enumerate(durs)], list(types), gap_s=0.4)


def test_short_talk_goes_over_next_intro():
    lay = choose(block(6.0), GapContext(song(30, 180, 200), song(15, 180, 200), CFG))
    assert lay.strategy == "over_intro"
    start = lay.voices[0].offset
    assert start + 6.0 <= 15 - CFG["intro_safety_margin_s"] + 1e-6  # ends before the vocal comes in
    assert lay.gap < 0  # songs crossfade; nothing is trimmed


def test_talk_over_outro_when_intro_is_too_short():
    lay = choose(block(10.0), GapContext(song(20, 170, 200), song(3, 180, 200), CFG))
    assert lay.strategy == "over_outro"
    assert lay.voices[0].anchor == "prev_end" and lay.voices[0].offset < 0


def test_split_across_outro_and_intro():
    lay = choose(block(9.0, 9.0), GapContext(song(20, 185, 200), song(12, 180, 200), CFG))
    assert lay.strategy == "split"
    assert {v.anchor for v in lay.voices} == {"prev_end", "next_start"}


def test_long_knowledge_talk_is_standalone_with_bed():
    lay = choose(block(70.0, types=("talk",)), GapContext(song(20, 185, 200), song(12, 180, 200), CFG))
    assert lay.strategy == "standalone_bed"
    assert lay.bed is not None and lay.gap > 70


def test_silence_segment_crossfades():
    lay = choose(block(types=("silence",)), GapContext(song(20, 185, 200), song(12, 180, 200), CFG))
    assert lay.strategy == "silence" and lay.gap < 0


def test_instrumental_neighbours_fall_back_to_standalone():
    inst = SongAnalysis(duration=200, instrumental=True)
    lay = choose(block(8.0), GapContext(inst, inst, CFG))
    assert lay.strategy == "standalone_bed" and lay.bed_src == ("next", 0.0, 20.0)


def test_unknown_vocal_bounds_never_feed_the_bed():
    unknown = SongAnalysis(duration=200, first_vocal=None, last_vocal_end=None)  # detection was inconclusive
    lay = choose(block(8.0), GapContext(unknown, unknown, CFG))
    assert lay.strategy == "standalone_dry" and lay.bed is None


def test_show_config_alone_changes_the_strategy():
    music_first = deep_merge(CFG, {"placement_order": ["over_intro", "over_outro", "silence"],
                                   "allowed_placements_by_segment": {"talk": ["over_intro", "over_outro"]}})
    ctx_a = GapContext(song(20, 150, 200), song(30, 180, 200), CFG)
    ctx_b = GapContext(song(20, 150, 200), song(30, 180, 200), music_first)
    talk = block(20.0, types=("talk",))
    assert choose(talk, ctx_a).strategy == "standalone_bed"
    assert choose(talk, ctx_b).strategy == "over_intro"


def test_edges_of_the_show():
    cold = choose(block(20.0, types=("cold_open",)), GapContext(None, song(12, 180, 200), CFG))
    assert cold.strategy == "standalone_bed" and cold.voices[0].offset > 0
    sign = choose(block(8.0, types=("sign_off",)), GapContext(song(20, 180, 200), None, CFG))
    assert sign.strategy == "over_outro"


def test_split_keeps_the_requested_pause_between_halves():
    b = block(13.4, 9.5)
    b.pieces[0].pause_after = 2.0
    # both halves fit their slots, but back to back with no room for the 2 s pause -> not a split
    tight = choose(b, GapContext(song(20, 185, 200), song(11, 180, 200), CFG))
    assert tight.strategy == "standalone_bed"
    roomy = choose(b, GapContext(song(20, 185, 200), song(16, 180, 200), CFG))
    assert roomy.strategy == "split"
    a_end = roomy.voices[0].offset + roomy.voices[0].block.duration
    b_start = roomy.gap + roomy.voices[1].offset
    assert b_start - a_end >= 2.0


def test_outro_talk_never_runs_into_the_next_songs_vocals():
    # next song sings almost immediately: the join is pushed back instead of overlapping
    lay = choose(block(13.4, types=("back_announce",)), GapContext(song(20, 185, 200), song(0.5, 180, 200), CFG))
    assert lay.strategy == "over_outro"
    voice_end = lay.voices[0].offset + 13.4  # relative to prev_end
    next_vocal = lay.gap + 0.5
    assert next_vocal >= voice_end


def test_intro_talk_never_runs_over_the_previous_songs_vocals():
    # previous song sings to its very end, next song has a short intro: the join is pushed back
    lay = choose(block(2.0), GapContext(song(20, 200, 200), song(4, 180, 200), CFG))
    assert lay.strategy == "over_intro"
    talk_start = lay.gap + lay.voices[0].offset  # relative to prev_end
    assert talk_start >= 0 + CFG["intro_safety_margin_s"] - 1e-6
    assert lay.voices[0].offset + 2.0 <= 4 - CFG["intro_safety_margin_s"] + 1e-6  # still before next vocal


def test_bed_loops_only_a_vocal_free_stretch():
    # next song sings at 3 s: its intro is too short, so the bed comes from the previous song's outro
    lay = choose(block(70.0, types=("talk",)), GapContext(song(20, 170, 200), song(3, 180, 200), CFG))
    assert lay.strategy == "standalone_bed"
    which, a, b = lay.bed_src
    assert which == "prev" and a >= 170 and b == 200
    # nobody has a vocal-free stretch of 4 s or more -> talk goes dry rather than over vocals
    lay = choose(block(70.0, types=("talk",)), GapContext(song(1, 199, 200), song(2, 199, 200), CFG))
    assert lay.strategy == "standalone_dry" and lay.bed is None
