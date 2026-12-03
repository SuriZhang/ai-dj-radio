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
    id: str = Field(description="trk_01, trk_02 ... in play order")
    why: str = Field("", description="为什么放在这里，一句话")
    section: Optional[str] = Field(None, description="属于哪个章节（sections 里的 id）")


class Section(Model):
    id: str
    title: str


SEGMENT_TYPES = Literal["cold_open", "bridge", "back_announce", "talk", "silence", "sign_off"]


class SegmentPlan(Model):
    id: str = Field(description="seg_00, seg_01 ...")
    type: SEGMENT_TYPES = Field(description="cold_open 第一首前；sign_off 最后一首后；bridge 串场；"
                                            "back_announce 只报回歌名；talk 长段讲解；silence 不说话直接接歌")
    after_track: Optional[int] = Field(None, description="上一首在 tracks 里的下标（从 0 开始），第一首前为 null")
    before_track: Optional[int] = Field(None, description="下一首的下标，最后一首后为 null")
    target_sec: float = Field(30, description="这一段大约说多少秒")
    brief: str = Field("", description="这一段做哪一件事（方向，不是台词）")
    section: Optional[str] = None


class Plan(Model):
    title: str = Field(description="视频标题，25–40 字，钩子在前，栏目名在末尾")
    question: str = Field("", description="本期骨架：一句话的问题或场景，也会显示在画面上")
    structure: str = Field("", description="选了哪种结构（时间线、意象呼应、人物解析……），没选留空")
    opening_60s: str = Field("", description="开头 60 秒怎么走")
    sections: list[Section] = Field(default_factory=list)
    tracks: list[PlanTrack]
    segments: list[SegmentPlan] = Field(default_factory=list)
    listener_question: str = Field("", description="留给听众的问题")
    writer_notes: str = Field("", description="给写词的提醒")
    claims_to_verify: list[str] = Field(default_factory=list, description="写进节目里的事实性说法，供核实")
    new_persona_details: list[str] = Field(default_factory=list, description="新增的人设细节")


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
    id: str = Field(description="照段落计划抄回")
    type: SEGMENT_TYPES
    after_track: Optional[int] = None
    before_track: Optional[int] = None
    placement_hint: Optional[str] = None
    mood: Optional[str] = None
    text: str = Field("", description="主持人要说的话；可含 [pause:秒数] [laugh]")
    card_refs: list[str] = Field(default_factory=list, description="这一段用到的资料卡条目 id")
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


class ModelCheckIssue(Model):
    sentence: str = Field(description="原文里有问题的那句话，照抄")
    kind: Literal["unsupported", "distorted", "generic"] = Field(
        description="unsupported 资料里没有的事实；distorted 转述改了意思；generic 换成别的歌也成立的空话")
    detail: str = Field("", description="一句话说明哪里不对")


class ModelCheck(Model):
    issues: list[ModelCheckIssue] = Field(default_factory=list)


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
