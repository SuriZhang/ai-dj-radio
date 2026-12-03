"""Placement strategies (integration-plan §5.8 ②).

Each strategy looks at one gap between two songs (either may be None at the show edges) and one
voice block, and either returns a GapLayout or None ("not applicable"; the next strategy is tried).
Strategies never touch audio and never know the show type; they work on durations only, so they
are unit-testable without any audio files.

Anchors: offsets are relative to `prev_end` (end of the previous song) or `next_start`.
The builder resolves `next_start = prev_end + gap`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from ..schemas import SongAnalysis


@dataclass
class VoicePiece:
    """One TTS chunk (already synthesized; duration known)."""
    path: str
    duration: float
    segment: str
    index: int
    text: str = ""
    pause_after: float = 0.0


@dataclass
class VoiceBlock:
    pieces: list[VoicePiece]
    seg_types: list[str]
    hint: Optional[str] = None
    gap_s: float = 0.4  # silence between pieces

    @property
    def duration(self) -> float:
        if not self.pieces:
            return 0.0
        return sum(p.duration for p in self.pieces) + sum(
            max(self.gap_s, p.pause_after) for p in self.pieces[:-1])

    def offsets(self) -> list[float]:
        out, t = [], 0.0
        for i, p in enumerate(self.pieces):
            out.append(t)
            t += p.duration + (max(self.gap_s, p.pause_after) if i < len(self.pieces) - 1 else 0)
        return out

    def split(self, k: int) -> tuple["VoiceBlock", "VoiceBlock"]:
        return (VoiceBlock(self.pieces[:k], self.seg_types, self.hint, self.gap_s),
                VoiceBlock(self.pieces[k:], self.seg_types, self.hint, self.gap_s))


@dataclass
class Placed:
    anchor: str  # prev_end | next_start
    offset: float
    block: VoiceBlock


@dataclass
class Span:
    anchor_a: str
    off_a: float
    anchor_b: str
    off_b: float


@dataclass
class GapLayout:
    strategy: str
    gap: float  # next_start - prev_end (negative = overlap/crossfade)
    voices: list[Placed] = field(default_factory=list)
    ducks: list[Span] = field(default_factory=list)  # music under these spans is lowered
    bed: Optional[Span] = None
    bed_src: Optional[tuple[str, float, float]] = None  # (prev|next, src_in, src_out): a vocal-free loop
    prev_fade_out: float = 0.0
    next_fade_in: float = 0.0
    note: str = ""


@dataclass
class GapContext:
    prev: Optional[SongAnalysis]
    next: Optional[SongAnalysis]
    cfg: dict

    @property
    def xfade(self) -> float:
        return self.cfg["crossfade_ms"].get("default", 1500) / 1000

    @property
    def margin(self) -> float:
        return float(self.cfg["intro_safety_margin_s"])

    def intro_room(self) -> Optional[float]:
        """Seconds available over the next song's intro before vocals."""
        if not self.next or self.next.first_vocal is None:
            return None
        return self.next.first_vocal - self.margin

    def outro_room(self) -> Optional[float]:
        if not self.prev or self.prev.last_vocal_end is None:
            return None
        return self.prev.duration - self.prev.last_vocal_end - float(self.cfg["outro_lead_s"]) - self.margin


Strategy = Callable[[VoiceBlock, GapContext], Optional[GapLayout]]
STRATEGIES: dict[str, Strategy] = {}


def strategy(name: str):
    def deco(fn: Strategy) -> Strategy:
        STRATEGIES[name] = fn
        return fn
    return deco


def _edge_gap(ctx: GapContext) -> float:
    """Normal song-to-song join. At show edges there's nothing to crossfade."""
    return -ctx.xfade if (ctx.prev and ctx.next) else 0.0


@strategy("silence")
def silence(block: VoiceBlock, ctx: GapContext) -> Optional[GapLayout]:
    if block.duration > 0:
        return None
    return GapLayout("silence", _edge_gap(ctx), prev_fade_out=ctx.xfade if ctx.prev else 0,
                     next_fade_in=ctx.xfade if (ctx.prev and ctx.next) else 0)


@strategy("over_intro")
def over_intro(block: VoiceBlock, ctx: GapContext) -> Optional[GapLayout]:
    room = ctx.intro_room()
    lead = 0.5  # let the intro breathe before talking
    if room is None or block.duration <= 0 or block.duration + lead > room:
        return None
    start = max(lead, room - block.duration)  # finish right before the vocal (+margin)
    duck_a = max(0.0, start - ctx.cfg["duck"]["attack_ms"] / 1000)
    gap = _edge_gap(ctx)
    if ctx.prev is not None:
        # never talk over the previous song's last vocal: hold the next song back if needed
        # (unknown last vocal -> assume it sings to the end)
        lve = ctx.prev.last_vocal_end
        sung_until = -(ctx.prev.duration - lve) if lve is not None else 0.0  # relative to prev_end
        gap = max(gap, sung_until + ctx.margin - start)
    return GapLayout("over_intro", gap, voices=[Placed("next_start", start, block)],
                     ducks=[Span("next_start", duck_a, "next_start", start + block.duration)],
                     prev_fade_out=ctx.xfade if ctx.prev else 0, next_fade_in=ctx.xfade if ctx.prev else 0)


@strategy("over_outro")
def over_outro(block: VoiceBlock, ctx: GapContext) -> Optional[GapLayout]:
    room = ctx.outro_room()
    if room is None or block.duration <= 0 or block.duration > room:
        return None
    lead = float(ctx.cfg["outro_lead_s"])
    start = -(ctx.prev.duration - ctx.prev.last_vocal_end) + lead  # relative to prev_end
    duck_a = start - ctx.cfg["duck"]["attack_ms"] / 1000
    gap = _edge_gap(ctx)
    if ctx.next is not None:
        # never let the next song's vocals start under the talk: hold the next song back if needed
        # (unknown first vocal -> assume it sings right away)
        sing_at = (ctx.next.first_vocal or 0.0) - ctx.margin
        gap = max(gap, start + block.duration - sing_at)
    return GapLayout("over_outro", gap, voices=[Placed("prev_end", start, block)],
                     ducks=[Span("prev_end", duck_a, "prev_end", 0.0)],
                     prev_fade_out=ctx.xfade, next_fade_in=ctx.xfade if ctx.next else 0)


@strategy("split")
def split(block: VoiceBlock, ctx: GapContext) -> Optional[GapLayout]:
    if len(block.pieces) < 2:
        return None
    o_room, i_room = ctx.outro_room(), ctx.intro_room()
    if o_room is None or i_room is None:
        return None
    for k in range(len(block.pieces) - 1, 0, -1):  # prefer a long first half (outro)
        a, b = block.split(k)
        la, lb = over_outro(a, ctx), over_intro(b, ctx)
        if la and lb:
            # keep the pause the writer asked for between the halves (e.g. [pause:2])
            gap = max(la.gap, lb.gap)  # both are lower bounds that keep talk off the vocals
            a_end = la.voices[0].offset + a.duration  # relative to prev_end
            b_start = gap + lb.voices[0].offset  # next_start = prev_end + gap
            if b_start - a_end < max(block.gap_s, a.pieces[-1].pause_after):
                continue
            return GapLayout("split", gap, voices=la.voices + lb.voices, ducks=la.ducks + lb.ducks,
                             prev_fade_out=ctx.xfade, next_fade_in=ctx.xfade, note=f"split at piece {k}")
    return None


MIN_BED_LOOP_S = 4.0


def _bed_source(ctx: GapContext) -> Optional[tuple[str, float, float]]:
    """A vocal-free stretch of a neighbouring song to loop under standalone talk, or None."""
    def intro(s):
        if s.instrumental:  # confirmed by a source; unknown bounds are not proof of no vocals
            return 0.0, min(20.0, s.duration)
        return (0.0, s.first_vocal) if s.first_vocal is not None else None

    def outro(s):
        if s.last_vocal_end is None:
            return None
        return min(s.duration, s.last_vocal_end + ctx.margin), s.duration

    for which, s, part in (("next", ctx.next, intro), ("prev", ctx.prev, outro),
                           ("prev", ctx.prev, intro), ("next", ctx.next, outro)):
        if s is None:
            continue
        r = part(s)
        if r and r[1] - r[0] >= MIN_BED_LOOP_S:
            return which, round(r[0], 3), round(r[1], 3)
    return None


def _standalone(block: VoiceBlock, ctx: GapContext, with_bed: bool, name: str) -> Optional[GapLayout]:
    if block.duration <= 0:
        return None
    src = _bed_source(ctx) if with_bed else None
    if with_bed and src is None:
        return None  # no vocal-free stretch to loop: the next strategy (usually standalone_dry) takes it
    pad = float(ctx.cfg["standalone_pad_s"])
    fade = float(ctx.cfg["bed"].get("fade_s", 1.5)) if with_bed else 0.0
    gap = pad + block.duration + pad
    lay = GapLayout(name, gap, voices=[Placed("prev_end", pad, block)],
                    prev_fade_out=float(ctx.cfg["song_fade_out_ms"]) / 1000 if ctx.prev else 0,
                    next_fade_in=0.3 if ctx.next else 0)
    if with_bed and (ctx.prev or ctx.next):
        # bed runs under the talk and fades out as the next song comes in
        lay.bed = Span("prev_end", 0.0, "next_start", fade if ctx.next else 0.0)
        lay.bed_src = src
    return lay


@strategy("standalone_bed")
def standalone_bed(block: VoiceBlock, ctx: GapContext) -> Optional[GapLayout]:
    return _standalone(block, ctx, True, "standalone_bed")


@strategy("standalone_dry")
def standalone_dry(block: VoiceBlock, ctx: GapContext) -> Optional[GapLayout]:
    return _standalone(block, ctx, False, "standalone_dry")


def choose(block: VoiceBlock, ctx: GapContext) -> GapLayout:
    """Pick the first applicable strategy allowed for this block's segment types."""
    cfg = ctx.cfg
    if block.duration <= 0:
        return silence(block, ctx)
    allowed: Optional[list[str]] = None
    for t in block.seg_types:
        a = cfg["allowed_placements_by_segment"].get(t)
        if a is not None:
            allowed = a if allowed is None else [x for x in allowed if x in a]
    order = [s for s in cfg["placement_order"] if allowed is None or s in allowed]
    order += [s for s in (allowed or []) if s not in order]
    if block.hint and block.hint in order:
        order.remove(block.hint)
        order.insert(0, block.hint)
    for name in order:
        fn = STRATEGIES.get(name)
        if fn is None:
            raise KeyError(f"unknown placement strategy '{name}' in show.yaml")
        lay = fn(block, ctx)
        if lay is not None:
            return lay
    # last resort keeps the show valid: talk with no music under it
    return standalone_dry(block, ctx)
