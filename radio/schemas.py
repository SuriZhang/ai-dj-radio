"""Stage file formats. Each stage reads the previous stage's file and writes its own.

These are the contracts between stages; keep them provider-neutral and show-type-neutral.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class Model(BaseModel):
    model_config = {"extra": "allow"}


# ---------- S0 input ----------
class EpisodeInput(Model):
    show: str
    episode: str
    date: str
    topic: str = ""
    seed_songs: list["SongRef"] = Field(default_factory=list)
    n_songs: int = 8
    target_minutes: tuple[int, int] = (30, 40)
    notes: str = ""


# ---------- S1 plan ----------
class SongRef(Model):
    title: str
    artist: str
    album: Optional[str] = None
    year: Optional[int] = None


class PlanTrack(SongRef):
    id: str  # trk_01 ...
    why: str = ""  # why it's in the show (planner's note)
    section: Optional[str] = None


class Section(Model):
    id: str
    title: str


class SegmentPlan(Model):
    id: str
    type: Literal["cold_open", "bridge", "back_announce", "talk", "silence", "sign_off"]
    after_track: Optional[int] = None  # index into tracks, None = before first track
    before_track: Optional[int] = None  # None = after last track
    target_sec: float = 30
    brief: str = ""
    section: Optional[str] = None


class Plan(Model):
    title: str
    question: str = ""  # one-line hook shown on screen
    sections: list[Section] = Field(default_factory=list)
    tracks: list[PlanTrack]
    segments: list[SegmentPlan] = Field(default_factory=list)
    claims_to_verify: list[str] = Field(default_factory=list)


# ---------- S2 songs ----------
class LyricLine(Model):
    t: float
    text: str
    translation: Optional[str] = None


class SongAnalysis(Model):
    duration: float
    first_vocal: Optional[float] = None  # seconds; None = unknown (or instrumental, see below)
    last_vocal_end: Optional[float] = None
    instrumental: bool = False  # confirmed by a source (e.g. lyrics provider), never guessed from None bounds
    lufs: Optional[float] = None
    vocal_source: Literal["lrc", "energy", "none"] = "none"


class VerifiedSong(Model):
    id: str
    title: str
    artist: str
    album: Optional[str] = None
    year: Optional[int] = None  # earliest release year of the song (verified; singles count)
    album_year: Optional[int] = None  # release year of `album` (verified); say this one when talking about the album
    recording_mbid: Optional[str] = None
    isrc: Optional[str] = None
    audio_path: str
    source_url: Optional[str] = None
    cover_path: Optional[str] = None
    lyrics: list[LyricLine] = Field(default_factory=list)
    analysis: SongAnalysis
    section: Optional[str] = None


class SongsFile(Model):
    songs: list[VerifiedSong]
    rejected: list[dict] = Field(default_factory=list)


# ---------- S3/S4 cards and brief ----------
class CardItem(Model):
    id: str  # card:<key>#<n>
    text: str
    sources: list[str] = Field(default_factory=list)


class Brief(Model):
    """What the writer is allowed to use, per track."""
    items_by_track: dict[str, list[CardItem]] = Field(default_factory=dict)


# ---------- S5 script ----------
class Segment(Model):
    id: str
    type: Literal["cold_open", "bridge", "back_announce", "talk", "silence", "sign_off"]
    after_track: Optional[int] = None
    before_track: Optional[int] = None
    placement_hint: Optional[str] = None
    mood: Optional[str] = None
    text: str = ""  # may contain neutral markers like [pause:0.6] [laugh]
    card_refs: list[str] = Field(default_factory=list)
    target_sec: Optional[float] = None
    section: Optional[str] = None


class Script(Model):
    segments: list[Segment]


# ---------- S6 checks ----------
class CheckIssue(Model):
    segment: str
    check: str
    severity: Literal["error", "warn"]
    message: str


class Checks(Model):
    issues: list[CheckIssue] = Field(default_factory=list)
    passed: bool = True


# ---------- S7 tts ----------
class VoiceChunk(Model):
    path: str
    duration: float
    text: str  # display text (markers stripped)
    pause_after: float = 0.0  # exact silence the mixer inserts after this chunk


class VoiceSegment(Model):
    segment: str
    chunks: list[VoiceChunk]

    @property
    def duration(self) -> float:
        return sum(c.duration for c in self.chunks)


class TTSFile(Model):
    voices: list[VoiceSegment]


# ---------- S8 timeline ----------
class Clip(Model):
    id: str
    track: str  # music | voice | bed | fx ... (open set)
    source: str
    src_in: float = 0.0
    src_out: Optional[float] = None  # None = end of file
    start: float
    gain_db: float = 0.0
    fade_in: float = 0.0
    fade_out: float = 0.0
    loop: bool = False
    duration: Optional[float] = None  # required when loop=True
    meta: dict = Field(default_factory=dict)  # song_id / segment_id / chunk index

    def length(self) -> float:
        if self.duration is not None:
            return self.duration
        assert self.src_out is not None
        return self.src_out - self.src_in

    @property
    def end(self) -> float:
        return self.start + self.length()


class Automation(Model):
    track: str
    points: list[tuple[float, float]]  # (time_s, gain_db), linear between points
    reason: str = ""


class Marker(Model):
    t: float
    kind: str  # song_start | song_end | segment_start | segment_end | section_start
    ref: str
    label: str = ""


class Timeline(Model):
    sample_rate: int = 44100
    duration: float
    clips: list[Clip]
    automation: list[Automation] = Field(default_factory=list)
    markers: list[Marker] = Field(default_factory=list)
    placements: list[dict] = Field(default_factory=list)  # which strategy each gap used


# ---------- S8.5 visual ----------
class VisualEvent(Model):
    layer: str
    start: float
    end: float
    text: Optional[str] = None
    translation: Optional[str] = None
    song: Optional[str] = None
    segment: Optional[str] = None
    card: Optional[str] = None
    index: Optional[str] = None
    active: Optional[str] = None


class Visual(Model):
    theme: str
    resolution: tuple[int, int]
    fps: int
    palette: list[str]
    duration: float
    events: list[VisualEvent]


EpisodeInput.model_rebuild()
