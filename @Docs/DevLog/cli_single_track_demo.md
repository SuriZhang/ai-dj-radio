# CLI Single Track Demo Implementation Log - YYYY-MM-DD

## Feature Implemented
A command-line interface (CLI) script, `scripts/single_track_demo.py`, was implemented to facilitate end-to-end testing and demonstration of processing a single song through the AI DJ Radio system.

## Purpose
The primary purpose of this CLI tool is to provide a straightforward way for developers and users to:
- Test the integration of all core components (`YouTubeDownloader`, `ScriptGenerator`, `TTSGenerator`, `AudioMixer`, and placeholder metadata fetchers).
- Process a single song from input (title, artist) to final mixed audio output.
- Verify that the system works as expected for individual tracks and to debug issues in the processing pipeline.

## Functionality
The script accepts the following inputs:
- **Required**: Song title and artist.
- **Optional**:
    - Desired duration for the DJ intro (e.g., `--intro_duration 10`).
    - Output directory for the final mixed song and logs (e.g., `--output_dir ./my_demo_output`).
    - Specific voice IDs for ElevenLabs (English) and MiniMax (Chinese) TTS.
    - A verbose flag (`-v` or `--verbose`) to enable more detailed logging.

## Steps Involved in Processing
The script orchestrates the following sequence of operations:
1.  **Argument Parsing**: Parses command-line arguments using `argparse`.
2.  **Logger Setup**: Initializes a script-specific logger, with verbosity controlled by the `--verbose` flag.
3.  **Output Directory Creation**: Creates the specified output directory if it doesn't exist.
4.  **Core Component Initialization**: Initializes instances of `YouTubeDownloader`, `ScriptGenerator`, `TTSGenerator`, `AudioMixer`, and placeholder classes for `SpotifyMetadataFetcher` and `LyricsFetcher`.
5.  **Audio Download**: Downloads the song audio using `YouTubeDownloader` based on the title and artist.`
6.  **Metadata Fetching**:
    - Collects basic metadata (title, artist).
    - Uses placeholder metadata for genres, moods, tempo, and lyrics, as full integration of Spotify/Lyrics fetchers was not assumed for this specific script's core task (though core components might exist separately).
    - Includes the `intro_duration` from arguments in the metadata passed to the script generator.
7.  **DJ Script Generation**: Generates a DJ script (e.g., an intro) using `ScriptGenerator`.
8.  **TTS Synthesis**: Converts the generated DJ script to speech using `TTSGenerator`, selecting the appropriate voice based on script language and provided voice IDs.
9.  **Audio Mixing**: Mixes the generated TTS audio with the downloaded song audio using `AudioMixer`. Currently, it focuses on applying an intro voiceover.
10. **Output**: Saves the final mixed song to the user-specified output directory.

## Key Modules Used
-   `argparse`: For command-line argument parsing.
-   `logging`: For script-level logging.
-   `shutil`: For file operations (copying the final mixed audio).
-   `pathlib`: For path manipulations.
-   Core components from `backend.core`:
    -   `YouTubeDownloader`
    -   `ScriptGenerator`
    -   `TTSGenerator`
    -   `AudioMixer`
    -   (Placeholders for `SpotifyMetadataFetcher`, `LyricsFetcher` were used directly in the script for this demo's scope).
-   `backend.config.settings`: Used implicitly by the core components for API keys and data directory paths.

## Output
- The final mixed audio file (song with DJ voiceover) is saved in the directory specified by the `--output_dir` argument.
- Intermediate files (raw audio, TTS audio, initially mixed files before final copy) are stored in the standard data directories defined by `settings` (e.g., `data/raw/`, `data/tts/`, `data/mixed/`).

## Outcome
The `single_track_demo.py` script provides a valuable tool for testing the main processing pipeline of the AI DJ Radio system on individual songs, aiding in development and demonstration.
