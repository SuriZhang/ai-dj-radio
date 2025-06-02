import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings  

class Settings(BaseSettings):
    # API Keys
    OPENAI_API_KEY: str
    DEEPSEEK_API_KEY: str
    DEEPSEEK_MODEL: str = "deepseek-chat"
    ELEVENLABS_API_KEY: str
    MINIMAX_API_KEY: str
    MINIMAX_GROUP_ID: str
    SPOTIFY_CLIENT_ID: str
    SPOTIFY_CLIENT_SECRET: str
    GENIUS_ACCESS_TOKEN: str

    # Default Settings
    DEFAULT_TTS_PROVIDER: str = "elevenlabs"
    DEFAULT_DJ_STYLE: str = "base"
    AUDIO_OUTPUT_FORMAT: str = "mp3"
    AUDIO_QUALITY: str = "320k"
    MAX_RETRIES: int = 3
    DEFAULT_TEMPERATURE: float = 1.5

    # Paths
    BASE_DIR: Path = Path(__file__).parent.parent
    DATA_DIR: Path = BASE_DIR / "data"
    RAW_AUDIO_DIR: Path = DATA_DIR / "raw"
    TTS_AUDIO_DIR: Path = DATA_DIR / "tts"
    MIXED_AUDIO_DIR: Path = DATA_DIR / "mixed"
    VIDEO_OUTPUT_DIR: Path = DATA_DIR / "video"
    LYRICS_DIR: Path = DATA_DIR / "lyrics"
    PLAYLIST_DIR: Path = DATA_DIR / "playlists"
    SCRIPT_DIR: Path = DATA_DIR / "scripts"

    class Config:
        env_file = ".env"
        case_sensitive = True

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Create directories if they don't exist
        for path in [self.DATA_DIR, self.RAW_AUDIO_DIR, self.TTS_AUDIO_DIR, 
                    self.MIXED_AUDIO_DIR, self.VIDEO_OUTPUT_DIR, self.LYRICS_DIR]:
            path.mkdir(parents=True, exist_ok=True)

settings = Settings()