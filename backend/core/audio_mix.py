from pathlib import Path
from typing import Optional
import uuid # Added for unique filenames
from pydub import AudioSegment
from pydub.exceptions import CouldntDecodeError
from backend.config import settings
from backend.core.logger import mixer_logger # Import the new logger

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

    def mix_song_with_dj(self, music_path: Path, 
                         intro_voice_path: Optional[Path] = None, outro_voice_path: Optional[Path] = None,
                         intro_duration_ms: int = 10000, outro_duration_ms: int = 15000,
                         music_fade_len_ms: int = 1000, voice_gain_db: float = 0,
                         music_reduction_db: float = 7) -> Optional[Path]:
        """
        Mixes a song with optional DJ voiceovers for intro and/or outro.

        Args:
            music_path (Path): Path to the original music file.
            intro_voice_path (Optional[Path]): Path to the intro voiceover file.
            outro_voice_path (Optional[Path]): Path to the outro voiceover file.
            intro_duration_ms (int): Duration for the intro music segment under voice.
            outro_duration_ms (int): Duration for the outro music segment under voice.
            music_fade_len_ms (int): Duration for music fade in/out.
            voice_gain_db (float): Gain to apply to voice segments.
            music_reduction_db (float): Reduction in music volume under voice.

        Returns:
            Optional[Path]: Path to the final mixed audio file, or the original music path
                            if no mixing was performed or all attempts failed.
                            Returns None if a critical error occurs (e.g., initial music load fails).
        """
        mixer_logger.info(f"Starting DJ mix for {music_path}")

        # It's crucial to load the initial music first. If this fails, we can't proceed.
        initial_music_segment = self.load_audio(music_path)
        if not initial_music_segment:
            mixer_logger.error(f"Initial music load failed for {music_path}. Aborting DJ mix.")
            return None # Cannot proceed without the base music.
        
        # current_music_path will track the path of the latest version of the audio
        # It starts as the original music path. If any mixing operation creates a new file,
        # current_music_path will be updated to point to that new file.
        current_music_path = music_path
        
        # This flag helps determine if any new mixed file was actually created.
        # A bit redundant if we just check current_music_path != music_path at the end,
        # but can be useful for more complex logic if intermediate files need cleanup.
        # For now, let's rely on comparing current_music_path with the original music_path.

        # Handle Intro
        if intro_voice_path:
            mixer_logger.info(f"Processing intro overlay for {current_music_path} with voice {intro_voice_path}")
            # We pass current_music_path to overlay_intro. If current_music_path is the original music,
            # overlay_intro will load it. If it's an intermediate file (e.g. from a previous step, though not in this simple version),
            # it would load that.
            intro_mixed_path = self.overlay_intro(
                current_music_path, intro_voice_path, 
                intro_duration_ms, music_fade_len_ms, 
                voice_gain_db, music_reduction_db
            )
            if intro_mixed_path:
                current_music_path = intro_mixed_path # Update to the new mixed file path
                mixer_logger.info(f"Intro overlay successful. New intermediate path: {current_music_path}")
            else:
                mixer_logger.error(f"Intro overlay failed for {music_path} using voice {intro_voice_path}. Proceeding without intro mix.")
                # current_music_path remains unchanged (either original or from a previous step)

        # Handle Outro
        # This uses current_music_path, which might be the original music or the result of the intro mix.
        if outro_voice_path:
            mixer_logger.info(f"Processing outro overlay for {current_music_path} with voice {outro_voice_path}")
            outro_mixed_path = self.overlay_outro(
                current_music_path, outro_voice_path, 
                outro_duration_ms, music_fade_len_ms, 
                voice_gain_db, music_reduction_db
            )
            if outro_mixed_path:
                current_music_path = outro_mixed_path # Update to the new mixed file path
                mixer_logger.info(f"Outro overlay successful. Final mixed path: {current_music_path}")
            else:
                mixer_logger.error(f"Outro overlay failed for {current_music_path} using voice {outro_voice_path}. Proceeding without outro mix.")
                # current_music_path remains unchanged (it could be original or result of intro mix)

        # Finalization
        if current_music_path != music_path:
            # This means at least one overlay operation was successful and created a new file.
            mixer_logger.info(f"DJ Mix processing complete. Final audio at: {current_music_path}")
            return current_music_path
        else:
            # This means no overlay operation was successful in creating a new file,
            # or no voiceover paths were provided.
            mixer_logger.info(f"No voiceovers successfully processed or no voice paths provided. Returning original music path: {music_path}")
            # Optional: If consistent output in mixed_audio_dir is desired even for no-ops,
            # we could copy the original file here.
            # For now, just return the original path as no new file was created by this method.
            return music_path

if __name__ == '__main__':
    # Example of how to initialize AudioMixer
    # This also helps to confirm that pydub is installed and discoverable.
    try:
        mixer = AudioMixer()
        mixer_logger.info("AudioMixer instance created successfully for testing.")
        # Test if pydub/ffmpeg is working by trying to load a dummy silent segment
        # This requires ffmpeg to be installed on the system.
        try:
            # Create a short silent segment
            silence = AudioSegment.silent(duration=100) # 100 ms of silence
            mixer_logger.info("pydub AudioSegment.silent() test successful.")
        except Exception as e:
            mixer_logger.error(f"pydub AudioSegment.silent() test failed. This might indicate an issue with pydub or its dependencies (like ffmpeg). Error: {e}")
            mixer_logger.warning("Please ensure ffmpeg is installed and accessible in your system's PATH.")
            mixer_logger.warning("On Debian/Ubuntu: sudo apt-get install ffmpeg")
            mixer_logger.warning("On macOS (using Homebrew): brew install ffmpeg")


    except ImportError as e:
        mixer_logger.error(f"Failed to import pydub or its dependencies: {e}")
        mixer_logger.error("Please ensure pydub is installed: pip install pydub")
    except Exception as e:
        mixer_logger.error(f"An unexpected error occurred during AudioMixer initialization for testing: {e}")
