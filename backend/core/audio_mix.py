from pathlib import Path
from typing import Optional
import uuid # Added for unique filenames
from pydub import AudioSegment
from pydub.exceptions import CouldntDecodeError
import os
import time
from backend.config import settings
from backend.core.logger import mixer_logger # Import the new logger
import datetime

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

    def overlay_intro(self, music_path: Path, voice_path: Path, 
                      intro_duration_ms: int = 10000, music_fade_len_ms: int = 1000, 
                      voice_gain_db: float = 0, music_reduction_db: float = 7) -> Optional[Path]:
        """
        Overlays a voice intro onto the beginning of a music track.

        Args:
            music_path (Path): Path to the music file.
            voice_path (Path): Path to the voice intro file.
            intro_duration_ms (int): Desired duration of the music intro segment under the voice.
            music_fade_len_ms (int): Duration for music fade in/out under the voice.
            voice_gain_db (float): Gain to apply to the voice segment (in dB).
            music_reduction_db (float): Reduction in music volume under the voice (in dB).

        Returns:
            Optional[Path]: Path to the mixed audio file, or None if an error occurs.
        """
        mixer_logger.info(f"Overlaying intro voice from {voice_path} onto {music_path}")

        music_segment = self.load_audio(music_path)
        voice_segment = self.load_audio(voice_path)

        if not music_segment:
            mixer_logger.error(f"Music segment from {music_path} could not be loaded. Aborting overlay.")
            return None
        if not voice_segment:
            mixer_logger.error(f"Voice segment from {voice_path} could not be loaded. Aborting overlay.")
            return None

        # Apply voice gain
        voice_segment = voice_segment + voice_gain_db
        mixer_logger.info(f"Applied {voice_gain_db}dB gain to voice segment.")

        # Prepare music intro segment
        if len(music_segment) < intro_duration_ms:
            mixer_logger.warning(
                f"Music segment ({len(music_segment)}ms) is shorter than requested intro_duration_ms ({intro_duration_ms}ms). "
                f"Adjusting intro duration to music length."
            )
            intro_duration_ms = len(music_segment)
        
        # Ensure fade length is not longer than the intro duration itself
        if music_fade_len_ms * 2 > intro_duration_ms: # *2 because fade_in and fade_out
            original_fade_len = music_fade_len_ms
            music_fade_len_ms = intro_duration_ms // 2
            mixer_logger.warning(
                f"Music fade length ({original_fade_len}ms) is too long for the intro duration ({intro_duration_ms}ms). "
                f"Adjusting fade length to {music_fade_len_ms}ms."
            )
            if music_fade_len_ms == 0 and intro_duration_ms > 0:
                 mixer_logger.warning("Intro duration is too short for any fading. Fading will be minimal or none.")


        intro_music_full_volume = music_segment[:intro_duration_ms]
        main_music_after_intro = music_segment[intro_duration_ms:]
        mixer_logger.info(f"Music intro segment: {len(intro_music_full_volume)}ms, Rest of music: {len(main_music_after_intro)}ms")

        # Reduce music volume and apply fades
        if intro_duration_ms > 0: # Only apply if there's an intro segment
            intro_music_reduced_volume = intro_music_full_volume - music_reduction_db
            # Pydub handles fade length > segment length by fading the whole segment.
            intro_music_faded = intro_music_reduced_volume.fade_in(music_fade_len_ms).fade_out(music_fade_len_ms)
            mixer_logger.info(f"Reduced volume of intro music by {music_reduction_db}dB and applied fades of {music_fade_len_ms}ms.")
        else: # No intro music to fade, e.g., if intro_duration_ms was 0
            intro_music_faded = AudioSegment.empty() # Create an empty segment
            mixer_logger.info("Intro duration is 0ms, using empty segment for faded intro music.")


        # Overlay voice
        if len(voice_segment) > len(intro_music_faded) and len(intro_music_faded) > 0 :
            mixer_logger.warning(
                f"Voice segment ({len(voice_segment)}ms) is longer than faded intro music segment ({len(intro_music_faded)}ms). "
                f"Truncating voice segment to fit."
            )
            voice_segment_to_overlay = voice_segment[:len(intro_music_faded)]
        elif len(intro_music_faded) == 0 and len(voice_segment) > 0:
            mixer_logger.warning("Intro music duration is 0ms, but voice segment exists. The voice segment will be placed at the beginning.")
            voice_segment_to_overlay = voice_segment # Overlay full voice if intro music is empty
        else:
            voice_segment_to_overlay = voice_segment

        if len(intro_music_faded) > 0:
            mixed_intro = intro_music_faded.overlay(voice_segment_to_overlay, position=0)
        else: # If intro_music_faded is empty, the "mixed_intro" is just the voice segment
            mixed_intro = voice_segment_to_overlay
            
        mixer_logger.info(f"Overlayed voice segment. Mixed intro duration: {len(mixed_intro)}ms")

        # Combine with the rest of the music
        final_song = mixed_intro + main_music_after_intro
        mixer_logger.info(f"Combined mixed intro with main music. Total duration: {len(final_song)}ms")

        # Export mixed audio
        output_format = music_path.suffix.lstrip('.') or 'mp3'
        output_filename = f"{music_path.stem}_intro_mixed_{uuid.uuid4().hex[:8]}.{output_format}"
        output_path = self.mixed_audio_dir / output_filename
        
        try:
            final_song.export(output_path, format=output_format)
            mixer_logger.info(f"Successfully exported intro mixed audio to: {output_path}")
            return output_path
        except Exception as e:
            mixer_logger.error(f"Failed to export mixed audio to {output_path}: {e}")
            return None

    def overlay_outro(self, music_path: Path, voice_path: Path, 
                      outro_duration_ms: int = 15000, music_fade_len_ms: int = 1000, 
                      voice_gain_db: float = 0, music_reduction_db: float = 7) -> Optional[Path]:
        """
        Overlays a voice outro onto the end of a music track.

        Args:
            music_path (Path): Path to the music file.
            voice_path (Path): Path to the voice outro file.
            outro_duration_ms (int): Desired duration of the music outro segment under the voice.
            music_fade_len_ms (int): Duration for music fade in/out under the voice.
            voice_gain_db (float): Gain to apply to the voice segment (in dB).
            music_reduction_db (float): Reduction in music volume under the voice (in dB).

        Returns:
            Optional[Path]: Path to the mixed audio file, or None if an error occurs.
        """
        mixer_logger.info(f"Overlaying outro voice from {voice_path} onto {music_path}")

        music_segment = self.load_audio(music_path)
        voice_segment = self.load_audio(voice_path)

        if not music_segment:
            mixer_logger.error(f"Music segment from {music_path} could not be loaded. Aborting overlay.")
            return None
        if not voice_segment:
            mixer_logger.error(f"Voice segment from {voice_path} could not be loaded. Aborting overlay.")
            return None

        # Apply voice gain
        voice_segment = voice_segment + voice_gain_db
        mixer_logger.info(f"Applied {voice_gain_db}dB gain to voice segment.")

        # Prepare music outro segment
        if len(music_segment) < outro_duration_ms:
            mixer_logger.warning(
                f"Music segment ({len(music_segment)}ms) is shorter than requested outro_duration_ms ({outro_duration_ms}ms). "
                f"Adjusting outro duration to music length."
            )
            outro_duration_ms = len(music_segment)

        # Handle zero duration for slicing
        music_before_outro = music_segment[:-outro_duration_ms if outro_duration_ms > 0 else len(music_segment)]
        outro_music_full_volume = music_segment[-outro_duration_ms if outro_duration_ms > 0 else 0:]
        mixer_logger.info(f"Music before outro: {len(music_before_outro)}ms, Outro music segment: {len(outro_music_full_volume)}ms")

        # Ensure fade length is not longer than the outro duration itself
        if music_fade_len_ms * 2 > outro_duration_ms: # *2 because fade_in and fade_out
            original_fade_len = music_fade_len_ms
            music_fade_len_ms = outro_duration_ms // 2
            mixer_logger.warning(
                f"Music fade length ({original_fade_len}ms) is too long for the outro duration ({outro_duration_ms}ms). "
                f"Adjusting fade length to {music_fade_len_ms}ms."
            )
            if music_fade_len_ms == 0 and outro_duration_ms > 0:
                 mixer_logger.warning("Outro duration is too short for any fading. Fading will be minimal or none.")
        
        # Reduce music volume and apply fades
        if outro_duration_ms > 0: # Only apply if there's an outro segment
            outro_music_reduced_volume = outro_music_full_volume - music_reduction_db
            outro_music_faded = outro_music_reduced_volume.fade_in(music_fade_len_ms).fade_out(music_fade_len_ms)
            mixer_logger.info(f"Reduced volume of outro music by {music_reduction_db}dB and applied fades of {music_fade_len_ms}ms.")
        else: # No outro music to fade
            outro_music_faded = AudioSegment.empty()
            mixer_logger.info("Outro duration is 0ms, using empty segment for faded outro music.")

        # Overlay voice
        if len(outro_music_faded) > 0:
            if len(voice_segment) > len(outro_music_faded):
                mixer_logger.warning(
                    f"Voice segment ({len(voice_segment)}ms) is longer than faded outro music segment ({len(outro_music_faded)}ms). "
                    f"Truncating voice segment to fit."
                )
                voice_segment_to_overlay = voice_segment[:len(outro_music_faded)]
            else:
                voice_segment_to_overlay = voice_segment
            mixed_outro = outro_music_faded.overlay(voice_segment_to_overlay, position=0)
        else: # If outro_music_faded is empty, the "mixed_outro" is just the (potentially truncated) voice segment
              # This case needs careful consideration: if outro music is 0ms, where does the voice go?
              # For now, if outro_music_faded is empty, mixed_outro will be empty too, unless we want to append voice.
              # The requirement is to overlay on "outro_music_faded". If it's empty, overlaying results in empty.
              # Let's assume if outro_duration_ms is 0, no voice is added at the end in this manner.
              # Or, if voice_segment exists and outro_music is empty, it implies voice should be appended.
              # The current logic: if outro_music_faded is empty, mixed_outro becomes empty.
              # If the goal is to append voice if music is 0ms, it needs different logic.
              # Sticking to "overlay on outro_music_faded":
            mixed_outro = outro_music_faded # which is AudioSegment.empty()
            if len(voice_segment) > 0 and outro_duration_ms == 0:
                mixer_logger.warning("Outro music duration is 0ms. Voice segment will not be overlaid in the typical fashion. Consider if voice should be appended separately.")


        mixer_logger.info(f"Overlayed voice segment. Mixed outro duration: {len(mixed_outro)}ms")

        # Combine with the rest of the music
        final_song = music_before_outro + mixed_outro
        mixer_logger.info(f"Combined music before outro with mixed outro. Total duration: {len(final_song)}ms")

        # Export mixed audio
        output_format = music_path.suffix.lstrip('.') or 'mp3'
        output_filename = f"{music_path.stem}_outro_mixed_{uuid.uuid4().hex[:8]}.{output_format}"
        output_path = self.mixed_audio_dir / output_filename
        
        try:
            final_song.export(output_path, format=output_format)
            mixer_logger.info(f"Successfully exported outro mixed audio to: {output_path}")
            return output_path
        except Exception as e:
            mixer_logger.error(f"Failed to export mixed audio: {e}")
            return None

    def mix_song_with_dj(self, music_path, intro_voice_path, outro_voice_path=None, 
             intro_duration_ms=10000, music_fade_in_duration_ms=1000, 
             intro_music_volume_reduction=0.3, music_start_delay_ms=0,
             target_voice_db=-14.0, min_voice_music_diff_db=6.0):
        """
        Mix song with DJ voice, applying smooth volume transitions and automatic volume balancing
        
        Args:
            music_fade_in_duration_ms: Duration for gradual music volume increase after intro
            intro_music_volume_reduction: Volume reduction factor during intro (0.0-1.0)
            music_start_delay_ms: Delay before music starts (for short intros)
            target_voice_db: Target RMS level for DJ voice in dB (default: -14.0)
            min_voice_music_diff_db: Minimum difference between voice and music levels in dB (default: 6.0)
        """
        from pydub import AudioSegment
        import math
        
        def get_rms_db(audio_segment):
            """Calculate RMS (Root Mean Square) level in dB, filtered to human voice frequency range"""
            if len(audio_segment) == 0:
                return -60.0
            
            # Filter to human voice frequency range (300Hz - 3400Hz)
            # This provides more accurate voice level measurement
            try:
                # Apply high-pass filter at 300Hz to remove low-frequency noise
                voice_filtered = audio_segment.high_pass_filter(300)
                # Apply low-pass filter at 3400Hz to focus on speech fundamentals
                voice_filtered = voice_filtered.low_pass_filter(3400)
                
                rms = voice_filtered.rms
                if rms == 0:
                    return -60.0
                return 20 * math.log10(rms / 32767.0)  # Normalize to 16-bit range
            except Exception as e:
                # Fallback to unfiltered RMS if filtering fails
                mixer_logger.warning(f"Voice frequency filtering failed, using unfiltered RMS: {e}")
                rms = audio_segment.rms
                if rms == 0:
                    return -60.0
                return 20 * math.log10(rms / 32767.0)

        def normalize_audio_to_target(audio_segment, target_db):
            """Normalize audio to target RMS level based on voice frequency content"""
            current_rms_db = get_rms_db(audio_segment)
            if current_rms_db == -60.0:  # Silent audio
                return audio_segment
            
            gain_needed = target_db - current_rms_db
            mixer_logger.info(f"Voice-filtered RMS: {current_rms_db:.1f}dB, Target: {target_db:.1f}dB, Gain needed: {gain_needed:.1f}dB")
            return audio_segment + gain_needed
        
        # Load audio files
        music = AudioSegment.from_file(music_path)
        intro_voice = AudioSegment.from_file(intro_voice_path)
        mixer_logger.info(f"Mixing song with DJ voice. Music: {music_path}, Intro voice: {intro_voice_path}")
        
        # Analyze audio levels
        music_rms_db = get_rms_db(music[:intro_duration_ms])
        voice_rms_db = get_rms_db(intro_voice)
        
        mixer_logger.info(f"Original levels - Music RMS: {music_rms_db:.1f}dB, Voice RMS: {voice_rms_db:.1f}dB")
        
        # Normalize DJ voice to target level
        intro_voice_normalized = normalize_audio_to_target(intro_voice, target_voice_db)
        voice_rms_after_norm = get_rms_db(intro_voice_normalized)
        
        # Calculate appropriate music volume reduction
        # Ensure voice is at least min_voice_music_diff_db louder than background music
        target_music_db = voice_rms_after_norm - min_voice_music_diff_db
        current_music_rms = get_rms_db(music[:intro_duration_ms])
        
        if current_music_rms > target_music_db:
            music_reduction_db = current_music_rms - target_music_db
            intro_music_volume_reduction_calculated = 10 ** (-music_reduction_db / 20)
            mixer_logger.info(f"Auto-calculated music volume reduction: {music_reduction_db:.1f}dB (factor: {intro_music_volume_reduction_calculated:.2f})")
        else:
            intro_music_volume_reduction_calculated = intro_music_volume_reduction
            music_reduction_db = 20 * math.log10(intro_music_volume_reduction_calculated) if intro_music_volume_reduction_calculated > 0 else -60
            mixer_logger.info(f"Using provided music volume reduction: {music_reduction_db:.1f}dB")
        
        # Convert volume reduction factor to decibels
        intro_music_volume_db = 20 * math.log10(intro_music_volume_reduction_calculated) if intro_music_volume_reduction_calculated > 0 else -60
        
        if music_start_delay_ms > 0:
            # Handle case where DJ talks before music starts
            mixer_logger.info(f"Music will start {music_start_delay_ms}ms after DJ begins")
            
            # Part 1: DJ voice only (no background music)
            voice_only_section = intro_voice_normalized[:music_start_delay_ms]
            
            # Part 2: DJ voice with background music
            remaining_voice = intro_voice_normalized[music_start_delay_ms:]
            music_under_voice_duration = len(remaining_voice)
            
            if music_under_voice_duration > 0:
                intro_music_section = music[:music_under_voice_duration] + intro_music_volume_db
                voice_with_music = intro_music_section.overlay(remaining_voice)
            else:
                voice_with_music = AudioSegment.empty()
            
            # Combine voice-only and voice-with-music sections
            intro_mixed = voice_only_section + voice_with_music
            
            # Rest of the music starts after the intro
            remaining_music_start_time = music_under_voice_duration
            
        else:
            # Original logic: music starts immediately with DJ voice
            intro_music_section = music[:intro_duration_ms] + intro_music_volume_db
            intro_mixed = intro_music_section.overlay(intro_voice_normalized)
            remaining_music_start_time = intro_duration_ms
        
        # Create smooth transition section for remaining music
        transition_start = remaining_music_start_time
        transition_end = remaining_music_start_time + music_fade_in_duration_ms
        
        if transition_end <= len(music):
            # Extract transition section
            transition_section = music[transition_start:transition_end]
            
            # Apply gradual volume increase
            fade_in_section = AudioSegment.silent(duration=0)
            step_duration = 100  # 100ms steps for smooth transition
            steps = music_fade_in_duration_ms // step_duration
            
            for i in range(steps):
                start_time = i * step_duration
                end_time = min((i + 1) * step_duration, music_fade_in_duration_ms)
                
                # Calculate volume for this step
                progress = i / steps
                current_volume_factor = intro_music_volume_reduction_calculated + (1.0 - intro_music_volume_reduction_calculated) * progress
                current_volume_db = 20 * math.log10(current_volume_factor) if current_volume_factor > 0 else -60
                
                step_audio = transition_section[start_time:end_time] + current_volume_db
                fade_in_section += step_audio
            
            # Remaining music at full volume
            remaining_music = music[transition_end:]
            
            # Combine all sections
            final_mix = intro_mixed + fade_in_section + remaining_music
        else:
            # If song is shorter than intro + transition, just use what we have
            final_mix = intro_mixed + music[remaining_music_start_time:]
        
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
        




import librosa 
import pyloudnorm as pyln

def gain_audio(fn, target_lufs=-34.5):
    y, sr = librosa.load(fn, sr=None)
    
    meter = pyln.Meter(sr)
    lufs = meter.integrated_loudness(y)

    lufs_gain = target_lufs - lufs
    y_gained = y * (10 ** (lufs_gain / 20))

    sf.write(fn.replace('.mp3', f'_gained.mp3'), y_gained, sr)

for audio_file in mp3_files:
    if audio_file == './data\tts.mp3':
        continue
    gain_audio(audio_file, target_lufs=-34.5)