import argparse
from pathlib import Path
import json # Potentially for metadata output
import logging # For the script's own logger
import shutil # For moving the final file

# Assuming backend is installed or PYTHONPATH is set correctly
from backend.config import settings
from backend.core import (
    YouTubeDownloader, 
    # SpotifyMetadataFetcher, # Not yet implemented
    # LyricsFetcher, # Not yet implemented
    ScriptGenerator, 
    TTSGenerator, 
    AudioMixer
)
# from backend.models import SongInput # Not strictly needed if using title/artist from args

# Placeholder for SpotifyMetadataFetcher and LyricsFetcher if not yet available
class SpotifyMetadataFetcher:
    def __init__(self):
        logging.getLogger("SingleTrackDemo").info("SpotifyMetadataFetcher placeholder initialized.")
    def process_song(self, title: str, artist: str):
        logging.getLogger("SingleTrackDemo").warning(f"SpotifyMetadataFetcher.process_song called for {title} by {artist} - returning placeholder data.")
        return {"genres": ["placeholder genre"], "moods": ["placeholder mood"], "tempo": 120.0}

class LyricsFetcher:
    def __init__(self):
        logging.getLogger("SingleTrackDemo").info("LyricsFetcher placeholder initialized.")
    def process_song(self, title: str, artist: str):
        logging.getLogger("SingleTrackDemo").warning(f"LyricsFetcher.process_song called for {title} by {artist} - returning placeholder lyrics.")
        return "This is placeholder lyrics for the song."


def main():
    parser = argparse.ArgumentParser(description="AI DJ Radio Single Track Demo - Processes a single song end-to-end.")
    
    parser.add_argument("title", type=str, help="The title of the song.")
    parser.add_argument("artist", type=str, help="The artist of the song.")
    
    parser.add_argument("--intro_duration", type=int, default=10, 
                        help="Desired duration for the DJ intro in seconds (default: 10s).")
    parser.add_argument("--output_dir", type=str, default="output_demos", 
                        help="Directory to save final mixed song and intermediate files (default: output_demos).")
    parser.add_argument("--voice_id_elevenlabs", type=str, default="21m00Tcm4TlvDq8ikWAM", 
                        help="Voice ID for ElevenLabs (English TTS).")
    parser.add_argument("--voice_id_minimax", type=str, default="male-qn-qingse", 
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
    script_logger.info("Step 2: Downloading song audio...")
    downloaded_video_id, song_audio_path = youtube_downloader.process_song(title, artist)
    if not song_audio_path or not Path(song_audio_path).exists(): # Ensure Path object for exists check
        script_logger.error("Failed to download song audio. Exiting.")
        return
    script_logger.info(f"Song audio downloaded: {song_audio_path} (Video ID: {downloaded_video_id or 'N/A'})")

    # D. Step 3: Fetch Metadata
    script_logger.info("Step 3: Fetching song metadata...")
    # Ensure intro_duration from args (seconds) is part of the metadata for script generator
    song_metadata = {"title": title, "artist": artist, "lyrics": None, 
                     "genres": [], "moods": [], "tempo": None, 
                     "intro_duration": args.intro_duration} 
    
    spotify_data = spotify_fetcher.process_song(title, artist)
    if spotify_data:
        song_metadata.update(spotify_data)
        script_logger.info(f"Fetched Spotify metadata: Genres - {spotify_data.get('genres')}, Moods - {spotify_data.get('moods')}, Tempo - {spotify_data.get('tempo')}")
    else:
        script_logger.warning("Could not fetch Spotify metadata (using placeholder or default).")
    
    lyrics = lyrics_fetcher.process_song(title, artist)
    if lyrics:
        song_metadata["lyrics"] = lyrics
        script_logger.info("Fetched lyrics successfully (using placeholder or default).")
    else:
        script_logger.warning("Could not fetch lyrics (using placeholder or default).")
    
    script_logger.debug(f"Song metadata for script generation: {json.dumps(song_metadata, indent=2)}")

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
    tts_audio_path = tts_generator.generate_tts(dj_script_text, script_lang, voice_id=voice_id)
    if not tts_audio_path or not Path(tts_audio_path).exists(): # Ensure Path object
        script_logger.error("Failed to generate TTS audio. Exiting.")
        return
    script_logger.info(f"TTS audio generated: {tts_audio_path}")

    # G. Step 6: Mix DJ voice with Song
    script_logger.info("Step 6: Mixing DJ voice with song...")
    intro_duration_ms = args.intro_duration * 1000
    # For this demo, we are only using the intro voice. Outro is not generated by ScriptGenerator currently.
    final_mixed_audio_path = audio_mixer.mix_song_with_dj(
        music_path=Path(song_audio_path), # Ensure Path object
        intro_voice_path=Path(tts_audio_path), # Ensure Path object
        outro_voice_path=None, # No outro voice in this demo flow yet
        intro_duration_ms=intro_duration_ms
        # Other parameters like outro_duration_ms, music_fade_len_ms etc., will use defaults
    )
    if not final_mixed_audio_path or not Path(final_mixed_audio_path).exists(): # Ensure Path object
        script_logger.error("Failed to mix audio. Exiting.")
        return
    script_logger.info(f"Audio mixed successfully: {final_mixed_audio_path}")

    # H. Step 7: Output Result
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
