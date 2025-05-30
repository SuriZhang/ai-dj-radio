# Audio Mixing Implementation Log - YYYY-MM-DD

## Feature Implemented
Audio mixing functionality was implemented to overlay DJ voiceovers onto music tracks, specifically for intros and outros.

## Core Component
-   **File Created**: `backend/core/audio_mix.py`
-   **Class**: `AudioMixer`

## Key Functionality
-   **Audio Loading**: The `load_audio` method robustly loads audio files using `pydub`, handling potential decoding errors and file not found issues.
-   **Intro Overlay**: The `overlay_intro` method overlays a voice intro onto the beginning of a music track. It handles:
    -   Adjusting music volume under the voice (`music_reduction_db`).
    -   Applying gain to the voice (`voice_gain_db`).
    -   Fading the music in and out during the intro period (`music_fade_len_ms`).
    -   Adjusting intro duration if the music is shorter than requested.
    -   Truncating the voice if it's longer than the intro music segment.
-   **Outro Overlay**: The `overlay_outro` method mirrors the intro functionality for the end of a music track, applying similar volume adjustments, fades, and duration/length accommodations.
-   **Orchestration**: The `mix_song_with_dj` method orchestrates the process, allowing for a music track to be mixed with an optional intro voice, an optional outro voice, or both. It manages the intermediate file paths and returns the path to the final mixed product or the original music path if no mixing occurred.
-   **Unique File Naming**: Mixed audio tracks are saved with unique filenames (using `uuid`) in the directory specified by `settings.MIXED_AUDIO_DIR` (e.g., `data/mixed/`).
-   **Logging**: A dedicated logger, `audio_logger`, was created in `backend.core.logger` and integrated throughout the `AudioMixer` class for detailed logging of operations, warnings, and errors.

## Key Decisions Made
-   **Library Choice**: `pydub` was chosen for its simplicity and effectiveness in handling common audio manipulation tasks like loading, overlaying, fading, and volume adjustment.
-   **Modular Design**: Separating `overlay_intro` and `overlay_outro` into distinct methods, orchestrated by `mix_song_with_dj`, provides clarity and allows for reuse if individual overlay operations are needed elsewhere.
-   **Parameterization**: Key aspects of the mixing process (durations, fade lengths, gain, reduction) are parameterized with sensible defaults, allowing for flexibility.
-   **File Handling**: The system is designed to work with file paths (`pathlib.Path`) and ensures that new mixed files are created, leaving original files untouched. The `mix_song_with_dj` method intelligently returns the path of the latest processed audio.

## Issues Encountered & Resolutions
-   **Logger Creation**: Initially, a placeholder logger was used.
    -   **Resolution**: A dedicated `audio_logger` was formally created in `backend.core.logger.py` and integrated into `AudioMixer`, ensuring consistency with the project's logging strategy.
-   **Newline at EOF in `logger.py`**: A minor formatting issue (missing newline at end of file) was identified in `logger.py` during the logger creation process.
    -   **Resolution**: Corrected by adding a newline.
-   **Complex Logic for Overlays**: Ensuring correct slicing, fading, and overlaying, especially with edge cases (e.g., voice longer than music segment, music shorter than requested intro/outro duration, zero-length fades/durations), required careful implementation.
    -   **Resolution**: Implemented checks and adjustments for durations and fade lengths, with warnings logged for automatic adjustments. For example, if `intro_duration_ms` is 0, an empty audio segment is used for the "faded music" part, and voice overlay logic adapts.

## Outcome
The `AudioMixer` class provides a robust and flexible solution for creating professional-sounding transitions between DJ voiceovers and music tracks, which is a core requirement for the AI DJ Radio Show Generator.
