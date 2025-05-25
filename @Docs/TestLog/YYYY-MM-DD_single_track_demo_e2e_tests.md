# Test Log: Single Track Demo End-to-End Tests - YYYY-MM-DD

## Purpose
This document logs the expected outcomes and key log sequence highlights for end-to-end (E2E) tests conducted using the `scripts/single_track_demo.py` CLI tool. These tests aim to verify the correct integration and functionality of the core components of the AI DJ Radio system when processing a single track from download to final mix.

---

## Test Case ID: E2E_TEST_001
-   **Description**: Standard English Song with Clear Intro
-   **Song**: "Wonderwall" by Oasis
-   **Simulated Command**: 
    ```bash
    python scripts/single_track_demo.py "Wonderwall" "Oasis" --intro_duration 15 --output_dir demo_outputs/wonderwall -v
    ```
-   **Expected Log Sequence Highlights (Verbose Mode)**:
    *   `INFO - SingleTrackDemo - Initializing core components...`
    *   `INFO - SingleTrackDemo - Core components initialized.`
    *   `INFO - SingleTrackDemo - Processing song: 'Wonderwall' by 'Oasis'`
    *   `INFO - SingleTrackDemo - Step 2: Downloading song audio...`
    *   `INFO - YouTubeDownloader - Searching for song: Oasis - Wonderwall audio`
    *   `INFO - YouTubeDownloader - Downloaded: data/raw/Wonderwall.mp3` (actual filename might vary slightly based on title sanitization in YouTubeDownloader)
    *   `INFO - SingleTrackDemo - Song audio downloaded: data/raw/Wonderwall.mp3 ...`
    *   `INFO - SingleTrackDemo - Step 3: Fetching song metadata...`
    *   `WARNING - SpotifyMetadataFetcher - SpotifyMetadataFetcher.process_song called for Wonderwall by Oasis - returning placeholder data.` (as per placeholder)
    *   `INFO - SingleTrackDemo - Fetched Spotify metadata: Genres - ['placeholder genre'], Moods - ['placeholder mood'], Tempo - 120.0`
    *   `WARNING - LyricsFetcher - LyricsFetcher.process_song called for Wonderwall by Oasis - returning placeholder lyrics.` (as per placeholder)
    *   `INFO - SingleTrackDemo - Fetched lyrics successfully (using placeholder or default).`
    *   `DEBUG - SingleTrackDemo - Song metadata for script generation: { ... "intro_duration": 15 ... }`
    *   `INFO - SingleTrackDemo - Step 4: Generating DJ script...`
    *   `INFO - ScriptGenerator - Generating script for song: Wonderwall by Oasis, Language: en` (or similar from ScriptGenerator)
    *   `INFO - SingleTrackDemo - DJ script generated (lang: en, model: <model_name_from_script_generator>): ... Today we've got a classic for you... "Wonderwall" by Oasis!...`
    *   `INFO - SingleTrackDemo - Step 5: Generating TTS for DJ script...`
    *   `INFO - TTSGenerator - Generating TTS for language 'en' using ElevenLabs with voice_id: <elevenlabs_voice_id_from_args_or_default>`
    *   `INFO - TTSGenerator - Successfully generated ElevenLabs TTS: data/tts/elevenlabs_xxxxxxxxxx.mp3 ...`
    *   `INFO - SingleTrackDemo - TTS audio generated: data/tts/elevenlabs_xxxxxxxxxx.mp3`
    *   `INFO - SingleTrackDemo - Step 6: Mixing DJ voice with song...`
    *   `INFO - AudioMixer - Overlaying intro voice from data/tts/elevenlabs_xxxxxxxxxx.mp3 onto data/raw/Wonderwall.mp3`
    *   `INFO - AudioMixer - Applied 0dB gain to voice segment.` (assuming default voice_gain_db)
    *   `INFO - AudioMixer - Music intro segment: 15000ms, Rest of music: ...ms`
    *   `INFO - AudioMixer - Reduced volume of intro music by 7dB and applied fades of 1000ms.` (assuming default music_reduction_db and music_fade_len_ms)
    *   `INFO - AudioMixer - Overlayed voice segment. Mixed intro duration: 15000ms`
    *   `INFO - AudioMixer - Combined mixed intro with main music. Total duration: ...ms`
    *   `INFO - AudioMixer - Successfully exported intro mixed audio to: data/mixed/Wonderwall_intro_mixed_xxxxxxxx.mp3`
    *   `INFO - SingleTrackDemo - Audio mixed successfully: data/mixed/Wonderwall_intro_mixed_xxxxxxxx.mp3`
    *   `INFO - SingleTrackDemo - Step 7: Finalizing output...`
    *   `INFO - SingleTrackDemo - Successfully copied final mix to: demo_outputs/wonderwall/Wonderwall_intro_mixed_xxxxxxxx.mp3`
    *   `INFO - SingleTrackDemo - SUCCESS: Final mixed audio saved at: demo_outputs/wonderwall/Wonderwall_intro_mixed_xxxxxxxx.mp3` (This is from `print` statement)
-   **Expected Created Files**:
    *   `data/raw/Wonderwall.mp3` (or similar sanitized name)
    *   `data/tts/elevenlabs_xxxxxxxxxx.mp3`
    *   `data/mixed/Wonderwall_intro_mixed_xxxxxxxx.mp3`
    *   `demo_outputs/wonderwall/Wonderwall_intro_mixed_xxxxxxxx.mp3`
-   **Expected Result**: PASS

---

## Test Case ID: E2E_TEST_002
-   **Description**: Chinese Song ("告白氣球" by Jay Chou)
-   **Song**: "告白氣球" by Jay Chou
-   **Simulated Command**:
    ```bash
    python scripts/single_track_demo.py "告白氣球" "Jay Chou" --intro_duration 10 --output_dir demo_outputs/gaobaiqiqiu -v
    ```
-   **Expected Log Sequence Highlights (Verbose Mode)**:
    *   ... (Initial logs similar to E2E_TEST_001, with Chinese title/artist) ...
    *   `INFO - SingleTrackDemo - Processing song: '告白氣球' by 'Jay Chou'`
    *   `INFO - YouTubeDownloader - Searching for song: Jay Chou - 告白氣球 audio`
    *   `INFO - YouTubeDownloader - Downloaded: data/raw/告白氣球.mp3`
    *   `INFO - SingleTrackDemo - Song audio downloaded: data/raw/告白氣球.mp3 ...`
    *   ... (Metadata fetching with placeholder data, similar to E2E_TEST_001) ...
    *   `INFO - SingleTrackDemo - Step 4: Generating DJ script...`
    *   `INFO - ScriptGenerator - Generating script for song: 告白氣球 by Jay Chou, Language: zh` (or similar, indicating Chinese language detection/input)
    *   `INFO - SingleTrackDemo - DJ script generated (lang: zh, model: <model_name_from_script_generator>): ...欢迎收听周杰伦的这首浪漫的“告白气球”...` (Example Chinese script)
    *   `INFO - SingleTrackDemo - Step 5: Generating TTS for DJ script...`
    *   `INFO - TTSGenerator - Generating TTS for language 'zh' using MiniMax with voice_id: <minimax_voice_id_from_args_or_default>`
    *   `INFO - TTSGenerator - Successfully generated MiniMax TTS: data/tts/minimax_xxxxxxxxxx.mp3 ...`
    *   `INFO - SingleTrackDemo - TTS audio generated: data/tts/minimax_xxxxxxxxxx.mp3`
    *   ... (Mixing logs similar to E2E_TEST_001, using the Chinese TTS file) ...
    *   `INFO - AudioMixer - Overlaying intro voice from data/tts/minimax_xxxxxxxxxx.mp3 onto data/raw/告白氣球.mp3`
    *   `INFO - SingleTrackDemo - Audio mixed successfully: data/mixed/告白氣球_intro_mixed_xxxxxxxx.mp3`
    *   `INFO - SingleTrackDemo - Successfully copied final mix to: demo_outputs/gaobaiqiqiu/告白氣球_intro_mixed_xxxxxxxx.mp3`
    *   `INFO - SingleTrackDemo - SUCCESS: Final mixed audio saved at: demo_outputs/gaobaiqiqiu/告白氣球_intro_mixed_xxxxxxxx.mp3`
-   **Expected Created Files**:
    *   `data/raw/告白氣球.mp3`
    *   `data/tts/minimax_xxxxxxxxxx.mp3`
    *   `data/mixed/告白氣球_intro_mixed_xxxxxxxx.mp3`
    *   `demo_outputs/gaobaiqiqiu/告白氣球_intro_mixed_xxxxxxxx.mp3`
-   **Expected Result**: PASS

---

## Test Case ID: E2E_TEST_003
-   **Description**: Short Intro Song ("Song 2" by Blur) - Test duration handling
-   **Song**: "Song 2" by Blur
-   **Simulated Command**:
    ```bash
    python scripts/single_track_demo.py "Song 2" "Blur" --intro_duration 5 --output_dir demo_outputs/song2 -v
    ```
-   **Expected Log Sequence Highlights (Verbose Mode)**:
    *   ... (Initial logs similar to E2E_TEST_001) ...
    *   `INFO - SingleTrackDemo - Processing song: 'Song 2' by 'Blur'`
    *   `INFO - YouTubeDownloader - Downloaded: data/raw/Song_2.mp3`
    *   `DEBUG - SingleTrackDemo - Song metadata for script generation: { ... "intro_duration": 5 ... }`
    *   ... (Script generation, TTS generation logs) ...
    *   `INFO - SingleTrackDemo - Step 6: Mixing DJ voice with song...`
    *   `INFO - AudioMixer - Overlaying intro voice from data/tts/elevenlabs_xxxxxxxxxx.mp3 onto data/raw/Song_2.mp3`
    *   `INFO - AudioMixer - Music intro segment: 5000ms, Rest of music: ...ms`
    *   (Potentially a warning if `music_fade_len_ms` (default 1s) * 2 > `intro_duration_ms` (5s), leading to fade length adjustment)
    *   `WARNING - AudioMixer - Music fade length (1000ms) is too long for the intro duration (5000ms). Adjusting fade length to 2500ms.` (This might occur if default fade is 1s, or similar if fade is adjusted. Or, no warning if default fade is shorter, e.g., 500ms. The example `overlay_intro` has default fade 1000ms.)
    *   `INFO - AudioMixer - Reduced volume of intro music by 7dB and applied fades of 2500ms.` (or the adjusted fade length)
    *   `INFO - AudioMixer - Overlayed voice segment. Mixed intro duration: 5000ms`
    *   ... (Rest of mixing and output logs) ...
    *   `INFO - SingleTrackDemo - Successfully copied final mix to: demo_outputs/song2/Song_2_intro_mixed_xxxxxxxx.mp3`
-   **Expected Created Files**:
    *   `data/raw/Song_2.mp3`
    *   `data/tts/elevenlabs_xxxxxxxxxx.mp3`
    *   `data/mixed/Song_2_intro_mixed_xxxxxxxx.mp3`
    *   `demo_outputs/song2/Song_2_intro_mixed_xxxxxxxx.mp3`
-   **Expected Result**: PASS

---

## Test Case ID: E2E_TEST_004
-   **Description**: Failure Case - Non-Existent Song/Artist
-   **Song**: "XyzAbc123" by "NonExistentArtist"
-   **Simulated Command**:
    ```bash
    python scripts/single_track_demo.py "XyzAbc123" "NonExistentArtist" --output_dir demo_outputs/failure_case -v
    ```
-   **Expected Log Sequence Highlights (Verbose Mode)**:
    *   `INFO - SingleTrackDemo - Initializing core components...`
    *   `INFO - SingleTrackDemo - Core components initialized.`
    *   `INFO - SingleTrackDemo - Processing song: 'XyzAbc123' by 'NonExistentArtist'`
    *   `INFO - SingleTrackDemo - Step 2: Downloading song audio...`
    *   `INFO - YouTubeDownloader - Searching for song: NonExistentArtist - XyzAbc123 audio`
    *   `ERROR - YouTubeDownloader - No search results found for 'NonExistentArtist - XyzAbc123 audio'.` (or similar error from YouTubeDownloader)
    *   `ERROR - YouTubeDownloader - Failed to download song 'XyzAbc123' by 'NonExistentArtist'.`
    *   `ERROR - SingleTrackDemo - Failed to download song audio. Exiting.`
    *   (Script should exit at this point. No further processing steps should be logged.)
-   **Expected Created Files**:
    *   `demo_outputs/failure_case/` (directory might be created)
    *   No files in `data/raw/`, `data/tts/`, `data/mixed/` related to this song.
    *   No final mixed audio file in `demo_outputs/failure_case/`.
-   **Expected Result**: PASS (Graceful failure is the expected outcome)

---
