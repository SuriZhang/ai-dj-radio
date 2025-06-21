from pathlib import Path
from typing import Optional
import uuid # Added for unique filenames
from pydub import AudioSegment
from pydub.exceptions import CouldntDecodeError
import math
import os
import time
from backend.config import settings
from backend.core.logger import mixer_logger # Import the new logger
import datetime
import librosa 
import pyloudnorm as pyln
import soundfile as sf

class AudioMixer:
    def __init__(self):
        """
        Initializes the AudioMixer.
        Sets up the directory for mixed audio output.
        """
        self.mixed_audio_dir = Path(settings.MIXED_AUDIO_DIR)
        
        # The settings.py already creates this directory.
        # Adding a check here is redundant but harmless.
        # self.mixed_audio_dir.mkdir(parents=True, exist_ok=True) 
        
        mixer_logger.info(f"AudioMixer initialized. Mixed audio will be saved to: {self.mixed_audio_dir}")

    def load_audio(self, file_path: Path) -> Optional[AudioSegment]:
        """
        Loads an audio file into an AudioSegment object.

        Args:
            file_path (Path): The path to the audio file.

        Returns:
            Optional[AudioSegment]: The loaded audio segment, or None if loading fails.
        """
        mixer_logger.info(f"Loading audio from: {file_path}")
        try:
            # Determine file extension for explicit format, if necessary
            # Pydub usually infers this, but can be specified:
            # file_format = file_path.suffix.lstrip('.')
            # audio = AudioSegment.from_file(file_path, format=file_format)
            audio = AudioSegment.from_file(file_path)
            mixer_logger.info(f"Successfully loaded audio from: {file_path}")
            return audio
        except CouldntDecodeError as e:
            mixer_logger.error(f"Could not decode audio file {file_path}: {e}")
            return None
        except FileNotFoundError as e:
            # This is more specific than just "FileNotFoundError" from pydub, 
            # it's a Python built-in if the path object itself is invalid or file doesn't exist.
            mixer_logger.error(f"Audio file not found at path {file_path}: {e}")
            return None
        except Exception as e:
            # Catching a broad exception for any other pydub/ffmpeg related issues
            mixer_logger.error(f"An unexpected error occurred while loading {file_path}: {e}")
            return None
    
    def remove_long_silences(
        self,
        audio: AudioSegment, 
        max_silence_ms: int = 3000,
        silence_threshold: int = -50
    ) -> AudioSegment:
        """
        Remove silence longer than the specified duration from audio.
        
        Args:
            audio: AudioSegment to process
            max_silence_ms: Maximum allowed silence duration in milliseconds
            silence_threshold: Silence threshold in dB (default: -50dB)
            mixer_logger: mixer_logger instance
            
        Returns:
            AudioSegment with long silences removed
        """
        try:
            from pydub.silence import detect_nonsilent
            
            original_duration = len(audio)
            mixer_logger.info(f"Original audio duration: {original_duration/1000:.2f} seconds")
            
            # Detect non-silent chunks
            nonsilent_chunks = detect_nonsilent(
                audio,
                min_silence_len=max_silence_ms,
                silence_thresh=silence_threshold
            )
            
            if not nonsilent_chunks:
                mixer_logger.warning("No non-silent chunks detected, returning original audio")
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
            
            mixer_logger.info(f"Processed audio duration: {final_duration/1000:.2f} seconds")
            mixer_logger.info(f"Removed {removed_duration/1000:.2f} seconds of long silence")
            
            return processed_audio
            
        except Exception as e:
            mixer_logger.error(f"Error removing long silences: {e}")
            mixer_logger.info("Returning original audio")
            return audio

    def mix_song_with_dj(self, music_path, intro_voice_path, outro_voice_path=None, 
             intro_duration_ms=10000, music_fade_in_duration_ms=0,  music_start_delay_ms=0, intro_music_volume_reduction=0.2,
             target_music_intro_lufs=-34.5, 
             target_remaining_music_lufs=-22.0,
             fade_in_start_offset_ms = 5000):
        """
        Mix song with DJ voice, applying smooth volume transitions and automatic volume balancing
        
        Args:
            music_fade_in_duration_ms: Duration for gradual music volume increase after intro
            intro_music_volume_reduction: Volume reduction factor during intro (0.0-1.0)
            music_start_delay_ms: Delay before music starts (for short intros)
            target_music_lufs: Target LUFS level for background music (default: -34.5)
        """
        
        def get_rms_db(audio_segment):
            """Calculate RMS in dB for an AudioSegment"""
            return audio_segment.dBFS
        
        # Load audio files
        music = AudioSegment.from_file(music_path)
        intro_voice = AudioSegment.from_file(intro_voice_path)
        mixer_logger.info(f"Mixing song with DJ voice. Music: {music_path}, Intro voice: {intro_voice_path}")
        
        # Apply LUFS-based gain to music intro section
        def apply_lufs_gain_to_music(music_segment, target_lufs=-34.5):
            """Apply LUFS-based gain to music segment"""
            try:
                # Export to temporary file for librosa processing
                temp_music_path = self.mixed_audio_dir / f"temp_music_{uuid.uuid4().hex[:8]}.wav"
                music_segment.export(temp_music_path, format="wav")
                
                # Apply gain using librosa/pyloudnorm
                y, sr = librosa.load(temp_music_path, sr=None)
            
                meter = pyln.Meter(sr)
                lufs = meter.integrated_loudness(y)

                lufs_gain = target_lufs - lufs
                gained_audio = y * (10 ** (lufs_gain / 20))
                
                # Convert back to AudioSegment
                temp_gained_path = self.mixed_audio_dir / f"temp_gained_{uuid.uuid4().hex[:8]}.wav"
                sf.write(str(temp_gained_path), gained_audio, sr)
                music_gained = AudioSegment.from_file(temp_gained_path)
                
                # Clean up temp files
                temp_music_path.unlink()
                temp_gained_path.unlink()
                
                mixer_logger.info(f"Applied LUFS gain to music: target {target_lufs} LUFS")
                return music_gained
                
            except Exception as e:
                mixer_logger.warning(f"Failed to apply LUFS gain to music: {e}. Using fallback volume reduction.")
                # Fallback to original volume reduction method
                intro_music_volume_db = 20 * math.log10(intro_music_volume_reduction) if intro_music_volume_reduction > 0 else -60
                return music_segment + intro_music_volume_db
        
        if music_start_delay_ms > 0:
            # Handle case where DJ talks before music starts
            mixer_logger.info(f"Music will start {music_start_delay_ms/1000}s after DJ begins")
            
            # Part 1: DJ voice only (no background music)
            voice_only_section = intro_voice[:music_start_delay_ms]
            
            # Part 2: DJ voice with background music
            remaining_voice = intro_voice[music_start_delay_ms:]
            music_under_voice_duration = len(remaining_voice)
            
            if music_under_voice_duration > 0:
                intro_music_section = music[:music_under_voice_duration]
                # Apply LUFS gain to the music section
                intro_music_gained = apply_lufs_gain_to_music(intro_music_section, target_music_intro_lufs)
                voice_with_music = intro_music_gained.overlay(remaining_voice)
            else:
                voice_with_music = AudioSegment.empty()
            
            # Combine voice-only and voice-with-music sections
            intro_mixed = voice_only_section + voice_with_music
            
            # Rest of the music starts after the intro
            remaining_music_start_time = music_start_delay_ms + music_under_voice_duration
            
        else:
            # Original logic: music starts immediately with DJ voice
            intro_music_section = music[:intro_duration_ms]
            # Apply LUFS gain to the music section
            intro_music_gained = apply_lufs_gain_to_music(intro_music_section, target_music_intro_lufs)
            intro_mixed = intro_music_gained.overlay(intro_voice)
            remaining_music_start_time = intro_duration_ms
        
        # Create smooth transition section for remaining music
        # Start fade-in before DJ voice ends for smoother transition
        transition_start = max(0, remaining_music_start_time - fade_in_start_offset_ms)
        transition_end = remaining_music_start_time + music_fade_in_duration_ms
        
        if transition_end <= len(music):
            # Apply LUFS gain to the entire remaining music segment first
            remaining_music_full = music[transition_start:]
            remaining_music_gained = apply_lufs_gain_to_music(remaining_music_full, target_lufs=target_remaining_music_lufs)
            
            # Extract transition section (including the overlap with DJ voice)
            transition_section = remaining_music_gained[transition_start:transition_end]
            
            # Apply gradual volume increase
            fade_in_section = AudioSegment.silent(duration=0)
            step_duration = 100  # 100ms steps for smooth transition
            total_fade_duration = transition_end - transition_start
            steps = int(total_fade_duration // step_duration)
            
            # Get the dB level of the gained music for smooth transition
            try:
                gained_music_db = intro_mixed.dBFS
            except:
                gained_music_db = target_music_intro_lufs
            
            for i in range(steps):
                start_time = i * step_duration
                end_time = min((i + 1) * step_duration, total_fade_duration)
                
                # Calculate volume for this step
                # Start from gained level and gradually increase to full volume
                progress = i / steps
                current_volume_db = gained_music_db + (0 - gained_music_db) * progress
                
                step_audio = transition_section[start_time:end_time] + current_volume_db
                fade_in_section += step_audio
            
            # Handle the overlapping part with DJ voice
            if transition_start < remaining_music_start_time:
                # Split fade-in section: overlap part and post-DJ part
                overlap_duration = remaining_music_start_time - transition_start
                overlap_section = fade_in_section[:overlap_duration]
                post_dj_section = fade_in_section[overlap_duration:]
                
                # Overlay the overlap section with the intro_mixed
                intro_mixed_extended = intro_mixed.overlay(overlap_section, position=len(intro_mixed) - overlap_duration)
                
                # Remaining music at full volume
                remaining_music = remaining_music_gained[transition_end:]
                
                # Combine all sections
                final_mix = intro_mixed_extended + post_dj_section + remaining_music
            else:
                # No overlap case (shouldn't happen with 2s offset, but keeping for safety)
                remaining_music = remaining_music_gained[transition_end:]
                final_mix = intro_mixed + fade_in_section + remaining_music
        else:
            # If song is shorter than intro + transition, just use what we have
            final_mix = intro_mixed + music[remaining_music_start_time:]
            
        # Remove long silences from the final mix
        final_mix = self.remove_long_silences(final_mix, max_silence_ms=3000, silence_threshold=-50)
        
        # Final level check and logging
        final_mix_rms = get_rms_db(final_mix[:len(intro_mixed)])
        mixer_logger.info(f"Final mix intro section RMS: {final_mix_rms:.1f}dB")
        
        # Export mixed audio
        output_format = music_path.suffix.lstrip('.') or 'mp3'
        output_filename = f"{music_path.stem}_dj_mixed_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.{output_format}"
        output_path = self.mixed_audio_dir / output_filename
        
        try:
            final_mix.export(output_path, format=output_format)
            creation_time = time.time()
            os.utime(output_path, (creation_time, creation_time))
            mixer_logger.info(f"Successfully exported DJ mixed audio to: {output_path}")
            return output_path
        except Exception as e:
            mixer_logger.error(f"Failed to export mixed audio to {output_path}: {e}")
            return None
