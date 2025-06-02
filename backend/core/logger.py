import logging
from pathlib import Path
from backend.config import settings

# Create a base logger configuration
def setup_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """Setup a logger with consistent formatting."""
    logger = logging.getLogger(name)
    
    if not logger.handlers:  # Avoid adding multiple handlers
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(level)
    
    return logger

# Create specific loggers for different components
tts_logger = setup_logger("TTS")
youtube_logger = setup_logger("YouTube")
script_logger = setup_logger("ScriptGenerator")
mixer_logger = setup_logger("AudioMixer")
playlist_logger = setup_logger("PlaylistGenerator")

# Export the loggers
__all__ = ["tts_logger", "youtube_logger", "script_logger", "mixer_logger", "setup_logger", "playlist_logger"]
