import argparse
from pathlib import Path
import json # Potentially for metadata output
import logging # For the script's own logger
import shutil # For moving the final file
import sys
from pydub import AudioSegment

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Assuming backend is installed or PYTHONPATH is set correctly
from backend.config import settings
from backend.core import (
    YouTubeDownloader, 
    SpotifyMetadataFetcher,
    LyricsFetcher,
    ScriptGenerator, 
    TTSGenerator, 
    AudioMixer
)
from backend.core.metadata import get_song_metadata

def main():
    # Set UTF-8 encoding for stdout/stderr
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
        
    parser = argparse.ArgumentParser(description="AI DJ Radio Single Track Demo - Processes a single song end-to-end.")
    
    parser.add_argument("title", type=str, help="The title of the song.")
    parser.add_argument("artist", type=str, help="The artist of the song.")
    
    parser.add_argument("--intro_duration", type=int, default=10, 
                        help="Desired duration for the DJ intro in seconds (default: 10s).")
    parser.add_argument("--output_dir", type=str, default="./data/demo", 
                        help="Directory to save final mixed song and intermediate files (default: ./data/demo).")
    parser.add_argument("--voice_id_elevenlabs", type=str, default="21m00Tcm4TlvDq8ikWAM", 
                        help="Voice ID for ElevenLabs (English TTS).")
    parser.add_argument("--voice_id_minimax", type=str, default="Chinese (Mandarin)_Radio_Host", 
                        help="Voice ID for MiniMax (Chinese TTS).")
    parser.add_argument("-v", "--verbose", action="store_true", 
                        help="Enable verbose logging for the demo script.")
                        
    args = parser.parse_args()
    
    print("Starting Single Track Demo with parameters:")
    print(f"  Title: {args.title}")
    print(f"  Artist: {args.artist}")
    print(f"  Intro Duration: {args.intro_duration}s")
    print(f"  Output Directory: {args.output_dir}")
    # print(f"  ElevenLabs Voice ID: {args.voice_id_elevenlabs}")
    print(f"  MiniMax Voice ID: {args.voice_id_minimax}")
    print(f"  Verbose: {args.verbose}")

    # --- Basic Script Logger Setup ---
    script_logger = logging.getLogger("SingleTrackDemo")
    # BasicConfig should be called only once, preferably at the very start if possible.
    # If other modules also call basicConfig, it might not behave as expected.
    # For a script, this is often fine.
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

    # --- Output Directory Creation ---
    output_path = Path(args.output_dir)
    try:
        output_path.mkdir(parents=True, exist_ok=True)
        script_logger.info(f"Final output will be placed in: {output_path.resolve()}")
    except Exception as e:
        script_logger.error(f"Failed to create output directory {output_path.resolve()}: {e}. Please check permissions and path.")
        return # Exit if output directory cannot be created


    # A. Initialize Core Components
    script_logger.info("Initializing core components...")
    try:
        youtube_downloader = YouTubeDownloader()
        spotify_fetcher = SpotifyMetadataFetcher() # Using placeholder if not implemented
        lyrics_fetcher = LyricsFetcher()           # Using placeholder if not implemented
        script_generator = ScriptGenerator()
        tts_generator = TTSGenerator()
        audio_mixer = AudioMixer()
        script_logger.info("Core components initialized.")
    except Exception as e:
        script_logger.error(f"Failed to initialize one or more core components: {e}")
        script_logger.error("This could be due to missing API keys in .env or other configuration issues.")
        script_logger.error("Please ensure ELEVENLABS_API_KEY, MINIMAX_API_KEY, MINIMAX_GROUP_ID, OPENAI_API_KEY are set.")
        return

    # B. Step 1: Get Song Input
    title = args.title
    artist = args.artist
    script_logger.info(f"Processing song: '{title}' by '{artist}'")

    # C. Step 2: Download Song Audio
    script_logger.info("Step 2: Checking for existing song audio or downloading...")
    
    # Create sanitized filename pattern for searching
    def sanitize_for_search(text: str) -> str:
        """Sanitize text for filename pattern matching."""
        import re
        text = re.sub(r'[<>:"/\\|?*]', '', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    sanitized_artist = sanitize_for_search(artist)
    sanitized_title = sanitize_for_search(title)
    
    # Check if song already exists with the expected naming pattern: {artist}-{title}.{ext}
    expected_patterns = [
        f"{sanitized_artist}-{sanitized_title}.*",
        f"*{sanitized_artist}*{sanitized_title}*",  # Fallback for variations
        f"*{sanitized_title}*{sanitized_artist}*"   # Fallback for reversed order
    ]
    
    # Search in /data/raw directory for exact match pattern
    potential_audio_files = []
    
    if settings.RAW_AUDIO_DIR.exists():
        # Look for exact match pattern: {artist}-{title}.{ext}
        exact_pattern = f"{sanitized_artist}-{sanitized_title}"
        potential_audio_files.extend(settings.RAW_AUDIO_DIR.glob(f"{exact_pattern}.mp3"))
    
    if potential_audio_files:
        song_audio_path = str(potential_audio_files[0])
        script_logger.info(f"Found existing song audio: {song_audio_path}")
        downloaded_video_id = None  # Not downloaded, so no video ID
    else:
        script_logger.info("No existing audio found, downloading...")
        downloaded_video_id, song_audio_path = youtube_downloader.process_song(title, artist)
        if not song_audio_path or not Path(song_audio_path).exists():
            script_logger.error("Failed to download song audio. Exiting.")
            return
        script_logger.info(f"Song audio downloaded: {song_audio_path} (Video ID: {downloaded_video_id or 'N/A'})")

    # D. Step 3: Fetch Metadata
    script_logger.info("Step 3: Fetching song metadata...")
    
    # Get song duration for timing calculations
    song_duration = None
    try:
        from pydub import AudioSegment
        audio = AudioSegment.from_file(song_audio_path)
        song_duration = len(audio) / 1000.0  # Convert to seconds
        script_logger.info(f"Song duration: {song_duration:.2f} seconds")
    except Exception as e:
        script_logger.warning(f"Could not determine song duration: {e}")
    
    # Use the centralized metadata fetching function
    song_metadata = get_song_metadata(title, artist, song_duration)
    
    if song_metadata is None:
        script_logger.error("Could not fetch essential song metadata. Exiting.")
        return
    
    # Add intro_duration from args to metadata
    song_metadata["intro_duration"] = args.intro_duration
    
    # Check if we have timing info and adjust intro duration if needed
    timing_info = song_metadata.get("timing_info", {})
    if timing_info.get("intro_length"):
        detected_intro = timing_info["intro_length"]
        script_logger.info(f"Detected intro length: {detected_intro:.2f} seconds")
        
        # NEW LOGIC: Use minimum 15s for script generation to ensure complete thoughts
        MIN_SCRIPT_DURATION = 15  # Hardcoded minimum for script quality
        
        if detected_intro < MIN_SCRIPT_DURATION:
            script_logger.info(f"Detected intro ({detected_intro:.2f}s) is shorter than minimum script duration ({MIN_SCRIPT_DURATION}s)")
            script_logger.info(f"Will generate {MIN_SCRIPT_DURATION}s script but start music at {detected_intro:.2f}s")
            song_metadata["intro_duration"] = MIN_SCRIPT_DURATION
            song_metadata["music_start_delay"] = MIN_SCRIPT_DURATION - detected_intro  # Store delay for mixing
            song_metadata["detected_intro_length"] = detected_intro  # Store original detected length
        else:
            # Use the longer of detected intro or requested intro
            if detected_intro > args.intro_duration:
                script_logger.info(f"Adjusting intro duration from {args.intro_duration}s to {detected_intro:.2f}s based on vocal timing")
                song_metadata["intro_duration"] = detected_intro
    
    # Log timing information if available
    if timing_info.get("outro_length"):
        script_logger.info(f"Detected outro length: {timing_info['outro_length']:.2f} seconds")
        song_metadata["outro_duration"] = timing_info["outro_length"]
    
    if timing_info.get("first_vocal_time"):
        script_logger.info(f"First vocal at: {timing_info['first_vocal_time']:.2f} seconds")
    
    if timing_info.get("last_vocal_time"):
        script_logger.info(f"Last vocal at: {timing_info['last_vocal_time']:.2f} seconds")
    
    # Log what metadata we successfully obtained
    spotify_data = song_metadata.get("spotify_metadata", {})
    if spotify_data.get("genres"):
        script_logger.info(f"Fetched Spotify metadata: Genres - {spotify_data.get('genres')}")
    
    if song_metadata.get("lyrics"):
        script_logger.info("Fetched lyrics successfully.")
    
    if song_metadata.get("synced_lyrics"):
        script_logger.info("Fetched synced lyrics successfully.")
    
    script_logger.info(f"Song metadata for script generation: {json.dumps(song_metadata, indent=2, default=str, ensure_ascii=False)}")

    # E. Step 4: Generate DJ Script
    script_logger.info("Step 4: Generating DJ script...")
    dj_script_text, script_lang, model_used = script_generator.generate_script(song_metadata)
    if not dj_script_text:
        script_logger.error("Failed to generate DJ script. Exiting.")
        return
    script_logger.info(f"DJ script generated (lang: {script_lang}, model: {model_used}):\n{dj_script_text}")

    # F. Step 5: Generate TTS for DJ Script
    script_logger.info("Step 5: Generating TTS for DJ script...")
    voice_id = args.voice_id_elevenlabs if script_lang == "en" else args.voice_id_minimax
    
    # Add pauses between words using <#x#>
    dj_script_text = dj_script_text.replace("。", "<#0.5#>") 
    script_logger.info(f"DJ script text after adding pauses: {dj_script_text}")
    tts_result = tts_generator.generate_tts(dj_script_text, script_lang, voice_id=voice_id)
    
    if not tts_result:
        script_logger.error("Failed to generate TTS audio. Exiting.")
        return
    
    tts_audio_path, tts_metadata = tts_result
    if not tts_audio_path or not Path(tts_audio_path).exists():
        script_logger.error("Failed to generate TTS audio. Exiting.")
        return
    
    script_logger.info(f"TTS audio generated: {tts_audio_path}")
    
    # Log TTS metadata
    if tts_metadata.get("provider") == "minimax" and tts_metadata.get("extra_info"):
        extra_info = tts_metadata["extra_info"]
        script_logger.info(f"MiniMax TTS metadata - Trace ID: {tts_metadata.get('trace_id', 'N/A')}")
        script_logger.info(f"Audio info - Length: {extra_info.get('audio_length', 'N/A')}ms, "
                          f"Size: {extra_info.get('audio_size', 'N/A')} bytes, "
                          f"Sample rate: {extra_info.get('audio_sample_rate', 'N/A')} Hz, "
                          f"Bitrate: {extra_info.get('audio_bitrate', 'N/A')} bps")

    print(f"TTS audio path: {tts_audio_path.resolve()}")
    print(f"TTS audio file exists: {tts_audio_path.exists()}")
    
    # G. Step 6: Mix DJ voice with Song
    script_logger.info("Step 6: Mixing DJ voice with song...")
    # get intro duration from tts audio file generated from step 5
    if not tts_audio_path.exists(): 
        script_logger.error(f"TTS audio file does not exist at: {tts_audio_path.resolve()}")
        return

    # Use audio_length from MiniMax metadata if available, otherwise fallback to audio file duration
    intro_duration_ms = None
    if tts_metadata.get("provider") == "minimax" and tts_metadata.get("extra_info", {}).get("audio_length"):
        intro_duration_ms = tts_metadata["extra_info"]["audio_length"]
        script_logger.info(f"Using MiniMax audio_length for intro duration: {intro_duration_ms}ms ({intro_duration_ms / 1000:.2f} seconds)")
    else:
        # Fallback to measuring the audio file duration
        try:
            tts_audio = AudioSegment.from_file(tts_audio_path)
            intro_duration_ms = len(tts_audio)  # Duration in milliseconds
            script_logger.info(f"Intro duration from TTS audio file measurement: {intro_duration_ms / 1000:.2f} seconds")
        except Exception as e:
            script_logger.error(f"Failed to determine TTS audio duration: {e}")
            script_logger.error("Using default intro duration from arguments.")
            # Fallback to the argument value if we can't determine the TTS duration    
            intro_duration_ms = args.intro_duration * 1000
    
    # Calculate music start delay based on actual TTS duration and detected intro length
    music_start_delay_ms = 0
    detected_intro_length = song_metadata.get("detected_intro_length")
    if detected_intro_length and intro_duration_ms:
        # Convert detected intro length to milliseconds
        detected_intro_ms = detected_intro_length * 1000
        # Calculate delay: if TTS is longer than detected intro, delay music start
        if intro_duration_ms > detected_intro_ms:
            music_start_delay_ms = intro_duration_ms - detected_intro_ms
            script_logger.info(f"Music will start {music_start_delay_ms}ms ({music_start_delay_ms / 1000:.2f}s) after DJ begins")
            script_logger.info(f"TTS duration: {intro_duration_ms / 1000:.2f}s, Detected intro: {detected_intro_ms / 1000:.2f}s")
        else:
            script_logger.info("TTS duration fits within detected intro, no music delay needed")
    else:
        script_logger.info("No music start delay calculated (using standard mixing)")
    
    # For this demo, we are only using the intro voice. Outro is not generated by ScriptGenerator currently.
    final_mixed_audio_path = audio_mixer.mix_song_with_dj(
        music_path=Path(song_audio_path),
        intro_voice_path=Path(tts_audio_path),
        outro_voice_path=None,
        intro_duration_ms=intro_duration_ms,
        music_fade_in_duration_ms=1000,
        intro_music_volume_reduction=0.2,
        music_start_delay_ms=music_start_delay_ms  # New parameter
    )
    if not final_mixed_audio_path or not Path(final_mixed_audio_path).exists(): # Ensure Path object
        script_logger.error("Failed to mix audio. Exiting.")
        return
    script_logger.info(f"Audio mixed successfully: {final_mixed_audio_path}")

    # # H. Step 7: Output Result
    script_logger.info("Step 7: Finalizing output...")
    try:
        # Ensure final_mixed_audio_path is a Path object
        final_mixed_audio_path_obj = Path(final_mixed_audio_path)
        final_output_in_script_dir = output_path / final_mixed_audio_path_obj.name
        
        shutil.copy(final_mixed_audio_path_obj, final_output_in_script_dir)
        script_logger.info(f"Successfully copied final mix to: {final_output_in_script_dir.resolve()}")
        print(f"\nSUCCESS: Final mixed audio saved at: {final_output_in_script_dir.resolve()}")
    except Exception as e:
        script_logger.error(f"Failed to copy final audio to output directory {output_path.resolve()}: {e}")
        # final_mixed_audio_path might be a string or Path, ensure consistent logging
        final_mixed_log_path = str(final_mixed_audio_path) if final_mixed_audio_path else "N/A"
        print(f"\nERROR: Mixing complete at {final_mixed_log_path}, but failed to copy to {output_path.resolve()}.")

if __name__ == "__main__":
    main()


# # Basic usage
# python scripts/single_track_demo.py "Bohemian Rhapsody" "Queen"

# # With custom options
# python scripts/single_track_demo.py "Bohemian Rhapsody" "Queen" --intro_duration 12 --output_dir ./my_dj_mixes -v

# # Another example
# python scripts/single_track_demo.py "Hotel California" "Eagles" --intro_duration 15 --verbose