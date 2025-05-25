# Feature Rules: Audio Mixing

## Feature Name
Audio Mixing

## Description
Module responsible for combining DJ voiceovers (typically TTS-generated audio) with music tracks. This includes professional effects like reducing music volume under voice ("ducking") and applying smooth fade-ins and fade-outs for transitions.

## Design Rationale
-   **Centralized Class (`AudioMixer`)**: Provides a clear and dedicated interface for all audio mixing operations, promoting modularity and ease of use. Located at `backend.core.audio_mix.AudioMixer`.
-   **Granular and Orchestration Methods**: Offers specific methods for common operations like `overlay_intro` and `overlay_outro`, along with a main orchestration method `mix_song_with_dj` to combine these steps for a typical use case.
-   **Leverage `pydub`**: Utilizes the `pydub` library for underlying audio manipulation tasks (loading, slicing, overlaying, gain adjustment, fading, export). This choice simplifies common audio processing tasks.
-   **Configuration-Driven Output**: The output directory for mixed audio files is managed via `settings.MIXED_AUDIO_DIR` from `backend.config.py`, allowing easy configuration.
-   **Dedicated Logging**: Employs a dedicated logger (`audio_logger` from `backend.core.logger`) for detailed tracing of operations, warnings, and errors, aiding in debugging and monitoring.
-   **Unique File Naming**: Ensures that output files do not overwrite each other by incorporating a UUID component into filenames.

## Implementation Details
-   **Location**: The core logic resides in `backend/core/audio_mix.py`.
-   **Main Class**: `AudioMixer`
-   **Key Methods**:
    -   `load_audio(file_path: Path) -> Optional[AudioSegment]`: Loads an audio file.
    -   `overlay_intro(music_path: Path, voice_path: Path, intro_duration_ms: int, ... ) -> Optional[Path]`: Overlays voice on music intro.
    -   `overlay_outro(music_path: Path, voice_path: Path, outro_duration_ms: int, ... ) -> Optional[Path]`: Overlays voice on music outro.
    -   `mix_song_with_dj(music_path: Path, intro_voice_path: Optional[Path], outro_voice_path: Optional[Path], ... ) -> Optional[Path]`: Orchestrates the full intro/outro mixing process for a song.
-   **Dependencies**:
    -   `pydub`: For audio manipulation.
    -   `pathlib.Path`: For path operations.
    -   `uuid`: For unique filename generation.
    -   `backend.config.settings`: For configuration values (e.g., `MIXED_AUDIO_DIR`).
    -   `backend.core.logger.audio_logger`: For logging.
-   **Output**: Mixed audio files are saved in MP3 format (or matching the input music's format) to the directory specified by `settings.MIXED_AUDIO_DIR` (default: `data/mixed/`).

## Usage Example
```python
from backend.core import AudioMixer # Assuming AudioMixer is in __init__.py
from pathlib import Path

# Ensure settings are loaded if running standalone (usually handled by FastAPI app)
# from backend.config import settings 

mixer = AudioMixer()

music_file = Path("data/raw/sample_music.mp3") # Example music path
intro_voice_file = Path("data/tts/sample_intro.mp3") # Example intro voice path
outro_voice_file = Path("data/tts/sample_outro.mp3") # Example outro voice path

# Ensure dummy files exist for this example to run without error
# For actual use, these would be real audio files.
if not music_file.parent.exists(): music_file.parent.mkdir(parents=True, exist_ok=True)
if not intro_voice_file.parent.exists(): intro_voice_file.parent.mkdir(parents=True, exist_ok=True)
if not music_file.exists(): open(music_file, 'a').close() # Create empty file if not exists
if not intro_voice_file.exists(): open(intro_voice_file, 'a').close()
if not outro_voice_file.exists(): open(outro_voice_file, 'a').close()


# Example 1: Mix with intro only
mixed_audio_intro_only = mixer.mix_song_with_dj(
    music_path=music_file,
    intro_voice_path=intro_voice_file,
    intro_duration_ms=12000, # Duration of music underlay for intro
    music_reduction_db=6,    # Reduce music by 6dB under voice
    voice_gain_db=2          # Boost voice by 2dB
)
if mixed_audio_intro_only:
    print(f"Mixed audio (intro only) saved to: {mixed_audio_intro_only}")
else:
    print(f"Intro mixing failed for {music_file} or file was returned as original.")

# Example 2: Mix with intro and outro
mixed_audio_full = mixer.mix_song_with_dj(
    music_path=music_file,
    intro_voice_path=intro_voice_file,
    outro_voice_path=outro_voice_file,
    intro_duration_ms=10000,
    outro_duration_ms=15000,
    music_fade_len_ms=1500 # Fade music in/out over 1.5s
)
if mixed_audio_full:
    print(f"Mixed audio (intro & outro) saved to: {mixed_audio_full}")
else:
    print(f"Full mixing failed for {music_file} or file was returned as original.")
```

## Error Handling
-   All methods that produce an audio file (`overlay_intro`, `overlay_outro`, `mix_song_with_dj`) return an `Optional[Path]`.
-   `None` is returned if a critical error occurs (e.g., input file cannot be loaded, export fails).
-   The `mix_song_with_dj` method returns the original `music_path` if no voice paths are provided or if all overlay attempts fail without creating a new file.
-   Detailed errors and operational logs are sent to `audio_logger`.

## Future Considerations
-   **Crossfading**: Implement more sophisticated crossfading between music tracks if the application requires continuous music playback with DJ interruptions.
-   **Support for Multiple Voice Tracks**: Allow overlaying multiple voice tracks at different points in the music.
-   **Dynamic Volume Adjustment**: Introduce more dynamic volume adjustments based on voice activity detection (VAD) rather than fixed duration fades/reductions.
-   **Effects Chain**: Potentially allow for a chain of audio effects to be applied (e.g., compression, equalization on voice).
-   **Real-time Preview**: For more interactive scenarios, explore options for real-time preview of mixes (though likely out of scope for batch processing).The Feature Rules document (`@Docs/Feature/audio_mixing_rules.md`) has been created.

Now, I will update `README.md`. First, I need to read its current content.
