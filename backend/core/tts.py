import requests
from pathlib import Path
from backend.config import settings
import uuid
from typing import Optional
import os
import time
from backend.core.logger import tts_logger 
import datetime


class TTSGenerator:
    def __init__(self):
        self.elevenlabs_api_key = settings.ELEVENLABS_API_KEY
        self.elevenlabs_base_url = "https://api.elevenlabs.io/v1"
        self.minimax_api_key = settings.MINIMAX_API_KEY
        try:
            self.minimax_group_id = settings.MINIMAX_GROUP_ID
            if not self.minimax_group_id: # Check if it's an empty string
                 tts_logger.warning("MINIMAX_GROUP_ID is configured but is an empty string in settings. MiniMax TTS might not work as expected.")
        except AttributeError:
            tts_logger.error("MINIMAX_GROUP_ID is not configured in settings. MiniMax TTS will not work.")
            self.minimax_group_id = None # Set to None or a placeholder if it must exist
        
        self.minimax_base_url = "https://api.minimax.chat/v1"
        tts_logger.info("TTSGenerator initialized")

    def generate_minimax_tts(self, text: str, voice_id: str = "Chinese (Mandarin)_Radio_Host") -> Optional[tuple]:
        """
        Generates TTS audio using MiniMax API and saves it to a file.
        Returns tuple of (filepath, metadata) where metadata contains extra_info and trace_id.
        """
        tts_logger.info(f"Attempting to generate MiniMax TTS for voice_id: {voice_id}")
        if not self.minimax_group_id: # Check if group_id is None (due to previous error) or empty
            tts_logger.error("MiniMax Group ID is not available (None or empty). Cannot proceed with MiniMax TTS.")
            return None
        if not self.minimax_api_key:
            tts_logger.error("MiniMax API key is not configured.")
            return None

        url = f"{self.minimax_base_url}/t2a_v2?GroupId={self.minimax_group_id}"
        
        # Prepare headers but log a redacted version for API key
        logged_headers = {
            "Authorization": "Bearer REDACTED_MINIMAX_API_KEY",
            "Content-Type": "application/json"
        }
        tts_logger.debug(f"MiniMax request headers (key redacted): {logged_headers}")
        
        headers = {
            "Authorization": f"Bearer {self.minimax_api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "speech-02-hd",
            "text": text,
            "stream": False,  # Explicitly set to False for non-streaming
            "voice_setting": {
                "voice_id": voice_id,
                "speed": 1.0,
                "vol": 1.0,
                "pitch": 0,
                "emotion": "happy",
            },
            "audio_setting": {
                "sample_rate": 32000,
                "bitrate": 128000,
                "format": "mp3",
                "channel": 1
            }
        }
        
        # Log only non-sensitive parts of data or a summary
        tts_logger.debug(f"MiniMax request data: voice_id={voice_id}, model='speech-02-hd', text_length={len(text)}")

        try:
            response = requests.post(url, json=payload, headers=headers, timeout=60)
            
            if response.status_code == 200:
                try:
                    # Parse JSON response for non-streaming mode
                    response_data = response.json()
                    
                    # Check for MiniMax specific errors
                    if response_data.get("base_resp", {}).get("status_code") != 0:
                        error_msg = response_data.get('base_resp', {}).get('status_msg', 'Unknown MiniMax API error')
                        tts_logger.error(f"MiniMax API returned error in response body: {error_msg} (text: {text[:50]}...)")
                        return None
                    
                    # Extract audio data from response
                    if "data" in response_data and "audio" in response_data["data"]:
                        audio_hex = response_data["data"]["audio"]
                        # Convert hex string to bytes
                        audio_bytes = bytes.fromhex(audio_hex)
                        
                        audio_dir = Path(settings.TTS_AUDIO_DIR)
                        audio_dir.mkdir(parents=True, exist_ok=True) # Ensure directory exists
                        filename = f"minimax_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:10]}.mp3"
                        filepath = audio_dir / filename
                        
                        try:
                            with open(filepath, 'wb') as f:
                                f.write(audio_bytes)
                                creation_time = time.time()
                                os.utime(filepath, (creation_time, creation_time))
                                print(f"Audio file '{filepath}' saved with creation timestamp.")
                            # Extract metadata from response
                            metadata = {
                                "extra_info": response_data.get("extra_info", {}),
                                "trace_id": response_data.get("trace_id", ""),
                                "provider": "minimax"
                            }
                            
                            # Calculate cost based on usage_characters
                            extra_info = metadata["extra_info"]
                            cost_yuan = 0.0
                            if extra_info.get("usage_characters"):
                                usage_chars = extra_info["usage_characters"]
                                cost_yuan = (usage_chars / 10000) * 3.5  # 3.5 yuan per 10K characters
                                metadata["cost_yuan"] = cost_yuan
                            
                            # Log metadata
                            extra_info = metadata["extra_info"]
                            if extra_info:
                                tts_logger.info(f"MiniMax TTS metadata - Audio length: {extra_info.get('audio_length', 'N/A')}ms, "
                                              f"Size: {extra_info.get('audio_size', 'N/A')} bytes, "
                                              f"Usage Characters: {extra_info.get('usage_characters', 'N/A')}, "
                                              f"Trace ID: {metadata.get('trace_id', 'N/A')}")
                            
                            tts_logger.info(f"Successfully generated MiniMax TTS: {filepath}")
                            tts_logger.info(f"MiniMax TTS cost: {cost_yuan:.2f} yuan")
                            return (filepath, metadata)
                        except IOError as e:
                            tts_logger.error(f"Failed to save MiniMax TTS audio to {filepath}: {e} (text: {text[:50]}...)")
                            return None
                    else:
                        tts_logger.error(f"MiniMax API response missing audio data: {response_data} (text: {text[:50]}...)")
                        return None
                        
                except (requests.exceptions.JSONDecodeError, KeyError, ValueError) as e:
                    tts_logger.error(f"Failed to parse MiniMax API response: {e} (text: {text[:50]}...)")
                    return None
            else:
                tts_logger.error(f"MiniMax API request failed with HTTP status {response.status_code}: {response.text} (text: {text[:50]}...)")
                return None
        except requests.exceptions.RequestException as e:
            tts_logger.error(f"MiniMax TTS API request failed due to RequestException: {e} (text: {text[:50]}...)")
            return None
        except Exception as e:
            tts_logger.error(f"An unexpected error occurred during MiniMax TTS generation: {e} (text: {text[:50]}...)")
            return None

    def generate_elevenlabs_tts(self, text: str, voice_id: str = "21m00Tcm4TlvDq8ikWAM") -> Optional[tuple]:
        """
        Generates TTS audio using ElevenLabs API and saves it to a file.
        Returns tuple of (filepath, metadata) for consistency with MiniMax method.
        """
        tts_logger.info(f"Attempting to generate ElevenLabs TTS for voice_id: {voice_id}")
        url = f"{self.elevenlabs_base_url}/text-to-speech/{voice_id}"
        
        headers = {
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": "REDACTED_API_KEY" # Do not log the actual key
        }
        if self.elevenlabs_api_key: # Check if API key is present before making a call
             headers["xi-api-key"] = self.elevenlabs_api_key
        else:
            tts_logger.error("ElevenLabs API key is not configured.")
            return None

        data = {
            "text": text,
            "model_id": "eleven_multilingual_v2", 
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            }
        }
        
        try:
            response = requests.post(url, json=data, headers=headers, timeout=60)
            
            if response.status_code == 200:
                audio_dir = Path(settings.TTS_AUDIO_DIR)
                audio_dir.mkdir(parents=True, exist_ok=True) # Ensure directory exists
                filename = f"elevenlabs_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:10]}.mp3"
                filepath = audio_dir / filename
                try:
                    with open(filepath, 'wb') as f:
                        f.write(response.content)
                    
                    # Create metadata for consistency
                    metadata = {
                        "provider": "elevenlabs",
                        "extra_info": {},
                        "trace_id": ""
                    }
                    
                    tts_logger.info(f"Successfully generated ElevenLabs TTS: {filepath} (text: {text[:50]}...)")
                    return (filepath, metadata)
                except IOError as e:
                    tts_logger.error(f"Failed to save ElevenLabs TTS audio to {filepath}: {e} (text: {text[:50]}...)")
                    return None
            else:
                tts_logger.error(f"ElevenLabs API request failed with status {response.status_code}: {response.text} (text: {text[:50]}...)")
                return None
        except requests.exceptions.RequestException as e:
            tts_logger.error(f"ElevenLabs TTS API request failed: {e} (text: {text[:50]}...)")
            return None
        except Exception as e:
            tts_logger.error(f"An unexpected error occurred during ElevenLabs TTS generation: {e} (text: {text[:50]}...)")
            return None

    def generate_tts(self, text: str, language: str, voice_id: Optional[str] = None) -> Optional[tuple]:
        """
        Generates TTS audio based on the specified language.
        Returns tuple of (filepath, metadata).
        """
        provider = "Unknown"
        selected_voice_id_log = voice_id if voice_id else "default"

        if language == "en":
            provider = "ElevenLabs"
            # Log voice ID used, whether it's default or user-specified
            actual_voice_id = voice_id if voice_id else "21m00Tcm4TlvDq8ikWAM"
            tts_logger.info(f"Generating TTS for language '{language}' using {provider} with voice_id: {actual_voice_id} (requested: {selected_voice_id_log}) (text: {text[:50]}...)")
            return self.generate_elevenlabs_tts(text, voice_id=actual_voice_id)
        elif language == "zh":
            provider = "MiniMax"
            actual_voice_id = voice_id if voice_id else "Chinese (Mandarin)_Radio_Host"
            tts_logger.info(f"Generating TTS for language '{language}' using {provider} with voice_id: {actual_voice_id} (requested: {selected_voice_id_log}) (text: {text[:50]}...)")
            return self.generate_minimax_tts(text, voice_id=actual_voice_id)
        else:
            tts_logger.error(f"Unsupported language for TTS: '{language}' (text: {text[:50]}...)")
            return None

if __name__ == '__main__':
    # This is an example of how to use the TTSGenerator
    # Ensure you have your API keys set in your environment or .env file
    
    tts_generator = TTSGenerator()
    
    # --- Test ElevenLabs (English) ---
    print("Testing ElevenLabs TTS (English)...")
    sample_text_en = "Hello, this is a test of the ElevenLabs TTS integration."
    audio_path_en = tts_generator.generate_tts(sample_text_en, language="en")
    
    if audio_path_en:
        print(f"English audio (ElevenLabs) saved to: {audio_path_en}")
    else:
        print("Failed to generate English audio with ElevenLabs.")

    # --- Test MiniMax (Chinese) ---
    print("\nTesting MiniMax TTS (Chinese)...")
    sample_text_zh = "你好，这是一个测试MiniMax语音合成服务的示例。" 
    
    audio_path_zh_default = tts_generator.generate_tts(sample_text_zh, language="zh")
    if audio_path_zh_default:
        print(f"Chinese audio (MiniMax, default voice) saved to: {audio_path_zh_default}")
    else:
        print("Failed to generate Chinese audio with MiniMax (default voice). Ensure API key and Group ID are configured.")

    # --- Test Unsupported Language ---
    print("\nTesting unsupported language...")
    audio_unsupported = tts_generator.generate_tts(text="Hola, esto es una prueba.", language="es") # Spanish
    if not audio_unsupported:
        print("Correctly handled unsupported language (es).")
    else:
        print(f"Unexpectedly generated audio for unsupported language: {audio_unsupported}")
