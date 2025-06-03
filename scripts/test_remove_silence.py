import logging
from pathlib import Path
from pydub import AudioSegment
from typing import Optional, List

def concatenate_audio_files(
    audio_files: List[Path], 
    # opening_audio: Optional[Path] = None,
    ending_audio: Optional[Path] = None,
    crossfade_duration_ms: int = 500,
    logger: Optional[logging.Logger] = None
) -> Optional[AudioSegment]:
    """
    Concatenate multiple audio files with smooth transitions and remove long silences.
    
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
        
        # Remove long silences (>3 seconds)
        logger.info("Removing long silences (>3 seconds)...")
        combined_audio = remove_long_silences(combined_audio, max_silence_ms=3000, logger=logger)
        
        logger.info(f"Combined audio duration: {len(combined_audio)/1000/60:.2f} minutes")
        return combined_audio
        
    except Exception as e:
        logger.error(f"Error concatenating audio files: {e}")
        return None


def remove_long_silences(
    audio: AudioSegment, 
    max_silence_ms: int = 3000,
    silence_threshold: int = -50,
    logger: Optional[logging.Logger] = None
) -> AudioSegment:
    """
    Remove silence longer than the specified duration from audio.
    
    Args:
        audio: AudioSegment to process
        max_silence_ms: Maximum allowed silence duration in milliseconds
        silence_threshold: Silence threshold in dB (default: -50dB)
        logger: Logger instance
        
    Returns:
        AudioSegment with long silences removed
    """
    if logger is None:
        logger = logging.getLogger("RadioShowGenerator")
    
    try:
        from pydub.silence import detect_nonsilent
        
        original_duration = len(audio)
        logger.info(f"Original audio duration: {original_duration/1000:.2f} seconds")
        
        # Detect non-silent chunks
        nonsilent_chunks = detect_nonsilent(
            audio,
            min_silence_len=max_silence_ms,
            silence_thresh=silence_threshold
        )
        
        if not nonsilent_chunks:
            logger.warning("No non-silent chunks detected, returning original audio")
            return audio
        
        # Reconstruct audio without long silences
        processed_audio = AudioSegment.empty()
        
        for i, (start_ms, end_ms) in enumerate(nonsilent_chunks):
            chunk = audio[start_ms:end_ms]
            processed_audio += chunk
            
            # Add a small gap between chunks (except for the last one)
            if i < len(nonsilent_chunks) - 1:
                processed_audio += AudioSegment.silent(duration=500)  # 0.5 second gap
        
        final_duration = len(processed_audio)
        removed_duration = original_duration - final_duration
        
        logger.info(f"Processed audio duration: {final_duration/1000:.2f} seconds")
        logger.info(f"Removed {removed_duration/1000:.2f} seconds of long silence")
        
        return processed_audio
        
    except Exception as e:
        logger.error(f"Error removing long silences: {e}")
        logger.info("Returning original audio")
        return audio

def test_with_file(input_file: str):
    # Setup logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    logger = logging.getLogger("SilenceRemovalTest")
    
    try:
        # Load existing audio file
        logger.info(f"Loading audio file: {input_file}")
        audio = AudioSegment.from_file(input_file)
        
        # Process with silence removal
        processed_audio = remove_long_silences(audio, max_silence_ms=3000, logger=logger)
        
        # Save result
        output_file = f"processed_{Path(input_file).stem}.mp3"
        processed_audio.export(output_file, format="mp3")
        
        logger.info(f"Processed file saved as: {output_file}")
        
    except Exception as e:
        logger.error(f"Test failed: {e}")

if __name__ == "__main__":
    # Replace with path to your test audio file
    test_with_file("./data/mixed/陈奕迅-好久不见_dj_mixed_20250603_193740_1904d70b.mp3")