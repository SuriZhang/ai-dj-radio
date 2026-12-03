"""Provider interfaces. Business code only sees these + role names (integration-plan §7.1)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Protocol

from ..schemas import LyricLine, SongRef


@dataclass
class LLMResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    model: str = ""
    truncated: bool = False  # the reply hit max_tokens (reasoning models can spend all of it thinking)


class LLMBackend(Protocol):
    name: str

    def complete(self, *, system: str, user: str, model: str, max_tokens: int, json_mode: bool,
                 options: dict) -> LLMResult: ...


@dataclass
class TTSResult:
    audio_path: Path
    duration: float
    chars: int


class TTSBackend(Protocol):
    name: str

    def synthesize(self, text: str, out_path: Path, voice: dict) -> TTSResult:
        """`text` already has neutral markers translated for this provider."""
        ...


@dataclass
class Transcript:
    text: str
    words: list = field(default_factory=list)


class ASRBackend(Protocol):
    name: str

    def transcribe(self, audio_path: Path, language: str = "zh") -> Transcript: ...


@dataclass
class MetaMatch:
    title: str
    artist: str
    album: Optional[str] = None
    earliest_year: Optional[int] = None  # the song's first release (singles count)
    album_year: Optional[int] = None  # first release of the album named in `album`
    duration: Optional[float] = None
    recording_mbid: Optional[str] = None
    release_mbid: Optional[str] = None
    isrc: Optional[str] = None
    score: float = 0.0
    release_group_mbid: Optional[str] = None
    cover_url: Optional[str] = None  # direct artwork URL when the metadata source has one (iTunes)
    source: str = ""  # musicbrainz | itunes | mock


class MusicMetaBackend(Protocol):
    """Locks song identity: MusicBrainz in production (M2)."""
    name: str

    def lookup(self, ref: SongRef) -> Optional[MetaMatch]: ...


@dataclass
class AudioCandidate:
    url: str
    title: str
    channel: str
    duration: float
    score: float = 0.0


class MusicSourceBackend(Protocol):
    """Finds and downloads playable audio: yt-dlp in production (M2)."""
    name: str

    def candidates(self, ref: SongRef, expected_duration: Optional[float]) -> list[AudioCandidate]: ...

    def download(self, cand: AudioCandidate, out_dir: Path) -> Path: ...


class LyricsBackend(Protocol):
    name: str

    def synced(self, title: str, artist: str, duration: Optional[float]) -> list[LyricLine]: ...

    # optional: True only when the source says the track has no vocals (LRCLIB's `instrumental` flag)
    # def is_instrumental(self, title: str, artist: str, duration: Optional[float]) -> bool: ...


class CoverBackend(Protocol):
    name: str

    def cover(self, match: MetaMatch, out_dir: Path) -> Optional[Path]: ...


class SearchBackend(Protocol):
    """Retrieval tools for the researcher role (M4)."""
    name: str

    def search(self, query: str, k: int = 5) -> list[dict]: ...

    def fetch(self, url: str) -> str: ...
