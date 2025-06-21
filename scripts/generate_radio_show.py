import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from pydub import AudioSegment

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Import required components from backend
from backend.config import settings
from backend.core import (
    YouTubeDownloader,
    TTSGenerator,
    AudioMixer,
    PlaylistGenerator
)
from backend.core.metadata import get_song_metadata

def setup_logger(verbose: bool = False) -> logging.Logger:
    """Set up and return the script logger."""
    logger = logging.getLogger("RadioShowGenerator")
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    return logger

def sanitize_for_search(text: str) -> str:
    """Sanitize text for filename pattern matching."""
    import re
    text = re.sub(r'[<>:"/\\|?*]', '', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def find_existing_song(title: str, artist: str, logger: logging.Logger) -> Optional[str]:
    """
    Find existing song in raw audio directory.
    
    Args:
        title: Song title
        artist: Song artist
        logger: Logger instance
        
    Returns:
        Path to existing song or None if not found
    """
    sanitized_artist = sanitize_for_search(artist)
    sanitized_title = sanitize_for_search(title)
    
    potential_audio_files = []
    
    if settings.RAW_AUDIO_DIR.exists():
        # Try exact match first
        exact_pattern = f"{sanitized_artist}-{sanitized_title}"
        potential_audio_files.extend(settings.RAW_AUDIO_DIR.glob(f"{exact_pattern}.mp3"))
        
        # Try flexible patterns if exact match not found
        if not potential_audio_files:
            potential_audio_files.extend(settings.RAW_AUDIO_DIR.glob(f"*{sanitized_artist}*{sanitized_title}*.mp3"))
            potential_audio_files.extend(settings.RAW_AUDIO_DIR.glob(f"*{sanitized_title}*{sanitized_artist}*.mp3"))
    
    if potential_audio_files:
        song_path = str(potential_audio_files[0])
        logger.info(f"Found existing song: {song_path}")
        return song_path
    
    return None

def process_song_with_dj_script(
    title: str,
    artist: str,
    youtube_downloader: YouTubeDownloader,
    audio_mixer: AudioMixer,
    tts_audio_path: Path,
    script_language: str = "zh",
    voice_id: str = "Chinese (Mandarin)_Radio_Host",
    logger: Optional[logging.Logger] = None
) -> Optional[Path]:
    """
    Process a single song with DJ script overlay.
    
    Args:
        title: Song title
        artist: Song artist
        dj_script: DJ script to overlay
        tts_generator: TTSGenerator instance
        youtube_downloader: YouTubeDownloader instance
        audio_mixer: AudioMixer instance
        script_language: Language of the script
        voice_id: Voice ID for TTS
        logger: Logger instance
        
    Returns:
        Path to processed audio file or None if processing failed
    """
    if logger is None:
        logger = logging.getLogger("RadioShowGenerator")
    
    # 1. Find existing or download song
    song_audio_path = find_existing_song(title, artist, logger)
    
    if not song_audio_path:
        logger.info(f"Downloading song: {title} by {artist}...")
        _, song_audio_path = youtube_downloader.process_song(title, artist)
        if not song_audio_path or not Path(song_audio_path).exists():
            logger.error(f"Failed to download song: {title} by {artist}")
            return None
        logger.info(f"Song audio downloaded: {song_audio_path}")
    
    # 2. Get song metadata and timing info
    logger.info(f"Getting metadata for: {title} by {artist}")
    try:
        audio = AudioSegment.from_file(song_audio_path)
        song_duration = len(audio) / 1000.0  # Convert to seconds
        logger.info(f"Song duration: {song_duration:.2f} seconds")
    except Exception as e:
        logger.warning(f"Could not determine song duration: {e}")
        song_duration = None
    
    song_metadata = get_song_metadata(title, artist, song_duration)
    if song_metadata is None:
        logger.error(f"Could not fetch metadata for: {title} by {artist}")
        song_metadata = {"title": title, "artist": artist}
    
    # 3. Use pre-generated TTS audio
    if not tts_audio_path.exists():
        logger.error(f"Pre-generated TTS audio file not found: {tts_audio_path}")
        return None
    
    logger.info(f"Using pre-generated TTS audio: {tts_audio_path}")
    
    # 4. Get intro duration from TTS audio file
    try:
        tts_audio = AudioSegment.from_file(tts_audio_path)
        intro_duration_ms = len(tts_audio)
        logger.info(f"Intro duration from pre-generated TTS: {intro_duration_ms / 1000:.2f} seconds")
    except Exception as e:
        logger.error(f"Failed to determine TTS audio duration: {e}")
        logger.info("Using default intro duration of 10 seconds")
        intro_duration_ms = 15000  # Default 15 seconds
    
    # 5. Calculate music start delay based on detected intro length
    music_start_delay_ms = 0
    timing_info = song_metadata.get("timing_info", {})
    if timing_info.get("intro_length"):
        detected_intro = timing_info["intro_length"]
        logger.info(f"Detected intro length: {detected_intro:.2f} seconds")
        
        # Ensure DJ always finishes before first vocal
        detected_intro_ms = detected_intro * 1000
        if intro_duration_ms > detected_intro_ms:
            music_start_delay_ms = intro_duration_ms - detected_intro_ms
            logger.info(f"Music will start {music_start_delay_ms/1000:.2f}s after DJ begins")
    
    # 6. Mix DJ voice with song
    logger.info("Mixing DJ voice with song...")
    mixed_audio_path = audio_mixer.mix_song_with_dj(
        music_path=Path(song_audio_path),
        intro_voice_path=Path(tts_audio_path),
        outro_voice_path=None,
        intro_duration_ms=intro_duration_ms,
        music_fade_in_duration_ms=1000,
        intro_music_volume_reduction=0.2,
        music_start_delay_ms=music_start_delay_ms
    )
    
    if not mixed_audio_path or not Path(mixed_audio_path).exists():
        logger.error("Failed to mix audio")
        return None
    
    logger.info(f"Song processed successfully: {mixed_audio_path}")
    return Path(mixed_audio_path)

def generate_show_scripts(theme: str, num_songs: int, first_song: str, logger: logging.Logger) -> Tuple[Optional[List[Dict]], Optional[Dict]]:
    """
    Generate playlist and scripts using PlaylistGenerator.
    
    Args:
        theme: Theme for the playlist
        num_songs: Number of songs
        first_song: First song to include in the playlist
        logger: Logger instance
        
    Returns:
        Tuple of (playlist, script) or (None, None) if failed
    """
    logger.info(f"Generating playlist and scripts for theme: '{theme}' with {num_songs} songs. First song is '{first_song}'")
    
    try:
        playlist_generator = PlaylistGenerator()
        playlist, script, timestamp = playlist_generator.generate_complete_show(theme, num_songs, first_song)
        
        if not playlist or not script:
            logger.error("Failed to generate playlist or script")
            return None, None
        
        logger.info(f"Generated playlist with {len(playlist)} songs")
        logger.info(f"Generated script with opening, {len(script.get('transitions', []))} transitions, and ending")
        
        return playlist, script
        
    except Exception as e:
        logger.error(f"Error generating show scripts: {e}")
        return None, None

def concatenate_audio_files(
    audio_files: List[Path], 
    # opening_audio: Optional[Path] = None,
    ending_audio: Optional[Path] = None,
    crossfade_duration_ms: int = 500,
    logger: Optional[logging.Logger] = None
) -> Optional[AudioSegment]:
    """
    Concatenate multiple audio files with smooth transitions.
    
    Args:
        audio_files: List of audio file paths to concatenate
        opening_audio: Optional opening audio file
        ending_audio: Optional ending audio file
        crossfade_duration_ms: Duration for crossfade between tracks
        logger: Logger instance
        
    Returns:
        Combined AudioSegment or None if failed
    """
    if logger is None:
        logger = logging.getLogger("RadioShowGenerator")
    
    logger.info(f"Concatenating {len(audio_files)} audio files")
    
    try:
        combined_audio = AudioSegment.empty()
        
        # Add opening if provided
        # if opening_audio and opening_audio.exists():
        #     logger.info("Adding opening audio")
        #     opening = AudioSegment.from_file(opening_audio)
        #     combined_audio += opening
        #     # Add small gap after opening
        #     combined_audio += AudioSegment.silent(duration=500)  # 0.5 second gap
        
        # Add songs with crossfade
        for i, audio_file in enumerate(audio_files):
            if not audio_file.exists():
                logger.warning(f"Audio file not found: {audio_file}")
                continue
                
            logger.info(f"Adding song {i+1}/{len(audio_files)}: {audio_file.name}")
            song_audio = AudioSegment.from_file(audio_file)
            
            if len(combined_audio) == 0:
                # First song, no crossfade
                combined_audio = song_audio
            else:
                # Apply crossfade for smooth transition
                combined_audio = combined_audio.append(song_audio, crossfade=crossfade_duration_ms)
        
        # Add ending if provided
        if ending_audio and ending_audio.exists():
            logger.info("Adding ending audio")
            # Add small gap before ending
            combined_audio += AudioSegment.silent(duration=500)  # 0.5 second gap
            ending = AudioSegment.from_file(ending_audio)
            combined_audio += ending
        
        logger.info(f"Combined audio duration: {len(combined_audio)/1000/60:.2f} minutes")
        return combined_audio
        
    except Exception as e:
        logger.error(f"Error concatenating audio files: {e}")
        return None

def generate_timestamped_rundown(
    playlist: List[Dict], 
    script: Dict, 
    tts_files: Dict, 
    processed_songs: List[Path],
    crossfade_duration_ms: int = 500,
    logger: Optional[logging.Logger] = None
) -> Dict:
    """
    Generate timestamped rundown for the radio show.
    
    Args:
        playlist: Generated playlist
        script: Generated script data
        tts_files: Dictionary of TTS file paths
        processed_songs: List of processed song file paths
        crossfade_duration_ms: Crossfade duration between songs
        logger: Logger instance
        
    Returns:
        Dict containing timestamped show information
    """
    if logger is None:
        logger = logging.getLogger("RadioShowGenerator")
        
    logger.info("Generating timestamped rundown...")
    
    current_time = 0  # Start at 0:00:00
    timestamps = []
    
    try:
        # Opening segment
        if script.get("opening") and tts_files.get("opening"):
            try:
                opening_audio = AudioSegment.from_file(tts_files["opening"])
                opening_duration = len(opening_audio) / 1000.0  # Convert to seconds
            except Exception as e:
                logger.warning(f"Could not get opening duration: {e}")
                # Estimate based on text length (approx 5 chars per second in Chinese)
                opening_duration = len(script["opening"]) / 5.0
            
            timestamps.append({
                "time": _format_timestamp(current_time),
                "type": "opening",
                "content": "Opening / DJ Introduction",
                "duration": opening_duration,
                "text_preview": script["opening"][:100] + "..." if len(script["opening"]) > 100 else script["opening"]
            })
            current_time += opening_duration
        
        # Songs and transitions
        for i, song in enumerate(playlist):
            # Add transition before song (except for first song)
            if i > 0 and i-1 < len(script.get("transitions", [])):
                transition = script["transitions"][i-1]
                
                # Get transition duration from TTS file
                transition_duration = 30.0  # Default 30 seconds
                if i-1 < len(tts_files.get("transitions", [])):
                    try:
                        transition_audio = AudioSegment.from_file(tts_files["transitions"][i-1])
                        transition_duration = len(transition_audio) / 1000.0
                    except Exception as e:
                        logger.warning(f"Could not get transition {i-1} duration: {e}")
                        # Estimate based on text length
                        transition_duration = len(transition["script"]) / 5.0
                
                timestamps.append({
                    "time": _format_timestamp(current_time),
                    "type": "transition",
                    "content": f"Transition: {transition['from']} → {transition['to']}",
                    "duration": transition_duration,
                    "text_preview": transition["script"][:100] + "..." if len(transition["script"]) > 100 else transition["script"]
                })
                current_time += transition_duration
            
            # Add song
            song_duration = _get_song_duration(processed_songs[i] if i < len(processed_songs) else None, logger)
            
            timestamps.append({
                "time": _format_timestamp(current_time),
                "type": "song",
                "content": f"{song['artist']} - {song['title']} ({song['year']})",
                "duration": song_duration,
                "album": song.get('album', ''),
                "reason": song.get('reason', '')
            })
            current_time += song_duration
            
            # Subtract crossfade from next segment (since songs overlap)
            if i < len(playlist) - 1:  # Not the last song
                current_time -= crossfade_duration_ms / 1000.0
        
        # Ending segment
        if script.get("ending") and tts_files.get("ending"):
            try:
                ending_audio = AudioSegment.from_file(tts_files["ending"])
                ending_duration = len(ending_audio) / 1000.0
            except Exception as e:
                logger.warning(f"Could not get ending duration: {e}")
                ending_duration = len(script["ending"]) / 5.0
            
            # Add small gap before ending (as done in concatenate_audio_files)
            current_time += 0.5  # 0.5 second gap
            
            timestamps.append({
                "time": _format_timestamp(current_time),
                "type": "ending",
                "content": "Ending / DJ Farewell",
                "duration": ending_duration,
                "text_preview": script["ending"][:100] + "..." if len(script["ending"]) > 100 else script["ending"]
            })
            current_time += ending_duration
        
        total_duration = current_time
        
        return {
            "total_duration": total_duration,
            "total_duration_formatted": _format_timestamp(total_duration),
            "timestamps": timestamps,
            "summary": {
                "total_songs": len(playlist),
                "total_transitions": len(script.get("transitions", [])),
                "has_opening": bool(script.get("opening")),
                "has_ending": bool(script.get("ending")),
                "crossfade_duration_ms": crossfade_duration_ms
            }
        }
        
    except Exception as e:
        logger.error(f"Error generating timestamped rundown: {e}")
        return {}

def _format_timestamp(seconds: float) -> str:
    """Format seconds as HH:MM:SS timestamp."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"

def _get_song_duration(song_path: Optional[Path], logger: logging.Logger) -> float:
    """Get actual song duration from audio file."""
    if not song_path or not song_path.exists():
        logger.warning("Song file not found, using default duration of 3.5 minutes")
        return 210.0  # Default 3.5 minutes
    
    try:
        audio = AudioSegment.from_file(song_path)
        duration = len(audio) / 1000.0  # Convert to seconds
        return duration
    except Exception as e:
        logger.warning(f"Could not get duration for {song_path}: {e}")
        return 210.0  # Default fallback

def print_timestamped_rundown(timestamped_info: Dict):
    """Print formatted timestamped rundown to console."""
    if not timestamped_info:
        print("No timestamped information available")
        return
        
    print("\n" + "="*60)
    print("📻 RADIO SHOW RUNDOWN 📻")
    print("="*60)
    print(f"Total Duration: {timestamped_info['total_duration_formatted']}")
    print(f"Songs: {timestamped_info['summary']['total_songs']}")
    print(f"Transitions: {timestamped_info['summary']['total_transitions']}")
    print(f"Crossfade: {timestamped_info['summary']['crossfade_duration_ms']}ms")
    print("-"*60)
    
    for i, segment in enumerate(timestamped_info['timestamps']):
        if segment['type'] == 'opening':
            print(f"{segment['time']} 🎙️  {segment['content']}")
            print(f"         Duration: {segment['duration']:.1f}s")
        elif segment['type'] == 'transition':
            print(f"{segment['time']} 🔄 {segment['content']}")
            print(f"         Duration: {segment['duration']:.1f}s")
        elif segment['type'] == 'song':
            print(f"{segment['time']} 🎵 {segment['content']}")
            print(f"         Duration: {segment['duration']:.1f}s ({segment['duration']/60:.1f}min)")
            if segment.get('album'):
                print(f"         Album: {segment['album']}")
        elif segment['type'] == 'ending':
            print(f"{segment['time']} 🎙️  {segment['content']}")
            print(f"         Duration: {segment['duration']:.1f}s")
        
        if i < len(timestamped_info['timestamps']) - 1:
            print()
    
    print("="*60)

def save_timestamped_info(timestamped_info: Dict, output_path: Path, theme: str) -> Path:
    """Save timestamped information to JSON file."""
    sanitized_theme = sanitize_for_search(theme)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    filename = f"show_breakdown_{timestamp}_{sanitized_theme}.json"
    filepath = output_path / filename
    
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(timestamped_info, f, ensure_ascii=False, indent=2)
    
    return filepath

def main():
    # Set UTF-8 encoding for stdout/stderr
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    
    parser = argparse.ArgumentParser(description="AI DJ Radio Show Generator - Generate complete radio show from theme")
    
    parser.add_argument("theme", type=str, help="Theme for the radio show (e.g., '深夜听歌', '青春回忆')")
    parser.add_argument("num_songs", type=int, help="Number of songs to include in the show")
    parser.add_argument("first_song", type=str, default="孙燕姿 - 我怀念的",
                        help="First song to include in the playlist (default: 孙燕姿 - 我怀念的)")
    
    parser.add_argument("--output_dir", type=str, default="./data/radio_shows", 
                        help="Directory to save the final radio show (default: ./data/radio_shows)")
    parser.add_argument("--voice_id_minimax", type=str, default="Chinese (Mandarin)_Radio_Host", 
                        help="Voice ID for MiniMax (Chinese TTS)")
    parser.add_argument("--voice_id_elevenlabs", type=str, default="21m00Tcm4TlvDq8ikWAM", 
                        help="Voice ID for ElevenLabs (English TTS)")
    parser.add_argument("--crossfade_duration", type=int, default=500,
                        help="Crossfade duration between songs in milliseconds (default: 500)")
    parser.add_argument("-v", "--verbose", action="store_true", 
                        help="Enable verbose logging")
    
    args = parser.parse_args()
    
    print("Starting Radio Show Generation with parameters:")
    print(f"  Theme: {args.theme}")
    print(f"  Number of Songs: {args.num_songs}")
    print(f"  Output Directory: {args.output_dir}")
    print(f"  Crossfade Duration: {args.crossfade_duration}ms")
    print(f"  Verbose: {args.verbose}")
    
    # Setup logging
    logger = setup_logger(args.verbose)
    
    # Create output directory
    output_path = Path(args.output_dir)
    try:
        output_path.mkdir(parents=True, exist_ok=True)
        logger.info(f"Output directory: {output_path.resolve()}")
    except Exception as e:
        logger.error(f"Failed to create output directory: {e}")
        return
    
    # Initialize core components
    logger.info("Initializing core components...")
    try:
        youtube_downloader = YouTubeDownloader()
        tts_generator = TTSGenerator()
        audio_mixer = AudioMixer()
        logger.info("Core components initialized")
    except Exception as e:
        logger.error(f"Failed to initialize core components: {e}")
        logger.error("Please ensure all API keys are configured in .env file")
        return
    
    # Step 1: Generate playlist and scripts
    playlist, script = generate_show_scripts(args.theme, args.num_songs, args.first_song, logger)
    if not playlist or not script:
        logger.error("Failed to generate show content")
        return
    
    # Step 2: Generate TTS for opening, transitions, and ending
    logger.info("Generating TTS for show segments...")
    
    # Create temporary directory for TTS files
    temp_tts_dir = output_path / "temp_tts"
    temp_tts_dir.mkdir(exist_ok=True)
    
    tts_files = {}
    
    # Generate opening TTS
    if script.get("opening"):
        logger.info("Generating opening TTS...")
        opening_tts = tts_generator.generate_tts(
            script["opening"].replace("。", "<#0.5#>"), 
            "zh", 
            voice_id=args.voice_id_minimax
        )
        if opening_tts:
            tts_files["opening"] = Path(opening_tts[0])
            logger.info(f"Opening TTS generated: {tts_files['opening']}")
    
    # Generate transition TTS
    tts_files["transitions"] = []
    for i, transition in enumerate(script.get("transitions", [])):
        logger.info(f"Generating transition {i+1} TTS...")
        transition_tts = tts_generator.generate_tts(
            transition["script"].replace("。", "<#0.5#>"), 
            "zh", 
            voice_id=args.voice_id_minimax
        )
        if transition_tts:
            tts_files["transitions"].append(Path(transition_tts[0]))
            logger.info(f"Transition {i+1} TTS generated: {tts_files['transitions'][-1]}")
    
    # Generate ending TTS
    if script.get("ending"):
        logger.info("Generating ending TTS...")
        ending_tts = tts_generator.generate_tts(
            script["ending"].replace("。", "<#0.5#>"), 
            "zh", 
            voice_id=args.voice_id_minimax
        )
        if ending_tts:
            tts_files["ending"] = Path(ending_tts[0])
            logger.info(f"Ending TTS generated: {tts_files['ending']}")
    
    logger.info(f"TTS files generated: {list(tts_files)}")
    
    # Step 3: Process each song with its corresponding transition script
    logger.info("Processing songs with DJ transitions...")
    
    processed_songs = []
    temp_tracks_dir = output_path / "temp_tracks"
    temp_tracks_dir.mkdir(exist_ok=True)
    
    for i, song in enumerate(playlist):
        title = song["title"]
        artist = song["artist"]
        
        # Get the corresponding transition script (if available)
        transition_script = ""
        if i == 0:
            # First song uses opening script
            transition_script = script.get("opening", "")
            tts_audio_path = tts_files.get("opening")
        elif (i-1) <= len(script.get("transitions", [])):
            transition_script = script["transitions"][i-1]["script"]
            tts_audio_path = tts_files["transitions"][i-1] if i-1 < len(tts_files["transitions"]) else None
            
        logger.info(f"Processing song {i+1}/{len(playlist)}: {title} by {artist}")
        
        if transition_script:
            # Process song with DJ transition
            processed_path = process_song_with_dj_script(
                title=title,
                artist=artist,
                youtube_downloader=youtube_downloader,
                audio_mixer=audio_mixer,
                tts_audio_path=tts_audio_path,
                script_language="zh",
                voice_id=args.voice_id_minimax,
                logger=logger
            )
        else:
            # No transition script, just get the original song
            song_path = find_existing_song(title, artist, logger)
            if not song_path:
                logger.info(f"Downloading song without transition: {title} by {artist}")
                _, song_path = youtube_downloader.process_song(title, artist)
            
            processed_path = Path(song_path) if song_path else None
        
        if processed_path and processed_path.exists():
            processed_songs.append(processed_path)
            logger.info(f"Song {i+1} processed successfully")
        else:
            logger.error(f"Failed to process song {i+1}: {title} by {artist}")
    
    if not processed_songs:
        logger.error("No songs were processed successfully")
        return
    
    # Step 4: Generate timestamped rundown
    logger.info("Generating timestamped rundown...")
    timestamped_info = generate_timestamped_rundown(
        playlist=playlist,
        script=script,
        tts_files=tts_files,
        processed_songs=processed_songs,
        crossfade_duration_ms=args.crossfade_duration,
        logger=logger
    )
    
    # Print rundown to console
    print_timestamped_rundown(timestamped_info)
    
    # Save timestamped info to file
    if timestamped_info:
        timestamp_file = save_timestamped_info(timestamped_info, output_path, args.theme)
        logger.info(f"Timestamped rundown saved to: {timestamp_file}")
    
    # Step 5: Concatenate all audio into final radio show
    logger.info("Creating final radio show...")
    
    final_audio = concatenate_audio_files(
        audio_files=processed_songs,
        ending_audio=tts_files.get("ending"),
        crossfade_duration_ms=args.crossfade_duration,
        logger=logger
    )
    
    if not final_audio:
        logger.error("Failed to create final radio show")
        return
    
    # Step 6: Export final radio show
    sanitized_theme = sanitize_for_search(args.theme)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    final_filename = f"radio_show_{sanitized_theme}_{args.num_songs}songs_{timestamp}.mp3"
    final_path = output_path / final_filename
    
    try:
        logger.info(f"Exporting final radio show: {final_path}")
        final_audio.export(final_path, format="mp3", bitrate="320k") # bitrate=320k for higher quality
        
        # Set file timestamp
        creation_time = time.time()
        final_path.touch()
        
        logger.info(f"Radio show exported successfully: {final_path}")
        logger.info(f"Final duration: {len(final_audio)/1000/60:.2f} minutes")
        
        print(f"\n🎉 SUCCESS: Radio show generated successfully!")
        print(f"📁 Location: {final_path.resolve()}")
        print(f"⏱️  Duration: {len(final_audio)/1000/60:.2f} minutes")
        print(f"🎵 Songs: {len(processed_songs)}")
        
    except Exception as e:
        logger.error(f"Failed to export final radio show: {e}")
        return

    logger.info(f"Individual track files kept in: {temp_tracks_dir}")
    logger.info(f"TTS files kept in: {temp_tts_dir}")

if __name__ == "__main__":
    main()
    
# Generate a 8-song radio show with 深夜听歌 theme
# python scripts/generate_radio_show.py "落日之前，我想起了你" 10 "孙燕姿 - 我怀念的"

# # Generate with custom settings
# python scripts/generate_radio_show.py "青春回忆" 6 "孙燕姿 - 我怀念的" --output_dir ./my_shows --crossfade_duration 2000 --keep_individual_tracks -v

# # Generate with specific voice settings
# python scripts/generate_radio_show.py "雨夜心情" 5 --voice_id_minimax "Chinese (Mandarin)_Radio_Host" --verbose