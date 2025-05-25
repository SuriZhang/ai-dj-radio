import os
from typing import Dict, Optional, Tuple
from pathlib import Path
import openai
import requests
from langdetect import detect
from ..config import settings
from .dj_styles import DJStyle, DJStyleManager
from .logger import script_logger

class ScriptGenerationError(Exception):
    """Base exception for script generation errors"""
    pass

class ModelError(ScriptGenerationError):
    """Exception for model-specific errors"""
    pass

class PromptError(ScriptGenerationError):
    """Exception for prompt-related errors"""
    pass

class ScriptGenerator:
    """
    Generates DJ commentary scripts using AI models.
    
    This class handles:
    1. Language detection
    2. Model selection (OpenAI/DeepSeek)
    3. Script generation with proper length
    4. Error handling and retries
    5. DJ style management
    """
    
    def __init__(self):
        self.openai_client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
        self.prompt_template = self._load_prompt_template()
        self.max_retries = int(settings.MAX_RETRIES)
        self.temperature = float(settings.DEFAULT_TEMPERATURE)
        self.style_manager = DJStyleManager()
        self.default_style = DJStyle.CHILL  # Default to calm, night-radio style
        self.deepseek_api_key = settings.DEEPSEEK_API_KEY
        self.deepseek_api_url = "https://api.deepseek.com/v1/chat/completions"
        script_logger.info("ScriptGenerator initialized")

    def _load_prompt_template(self) -> str:
        """
        Load the base prompt template from file.
        
        Returns:
            str: The prompt template
            
        Raises:
            PromptError: If template file cannot be loaded
        """
        template_path = Path(settings.BASE_DIR) / "prompts" / "base.txt"
        try:
            with open(template_path, "r", encoding="utf-8") as f:
                template = f.read()
                script_logger.debug(f"Loaded prompt template from {template_path}")
                return template
        except Exception as e:
            error_msg = f"Error loading prompt template: {e}"
            script_logger.error(error_msg)
            raise PromptError(error_msg)

    def _detect_language(self, metadata: Dict) -> str:
        """
        Detect the language for DJ commentary based on song lyrics and artist.
        
        Args:
            metadata (Dict): Song metadata including lyrics and artist
            
        Returns:
            str: Language code ('en' or 'zh')
            
        Raises:
            ScriptGenerationError: If language detection fails
        """
        try:
            # Check if artist is Chinese
            artist = metadata.get("artist", "").lower()
            is_chinese_artist = any(keyword in artist for keyword in ["chinese", "mandarin", "cantonese", "hong kong", "taiwan"])
            
            # Check lyrics language
            lyrics = metadata.get("lyrics", "")
            if lyrics:
                try:
                    lyrics_lang = detect(lyrics)
                    is_chinese_lyrics = lyrics_lang in ["zh-cn", "zh-tw"]
                except:
                    is_chinese_lyrics = False
            else:
                is_chinese_lyrics = False
                
            language = 'zh' if (is_chinese_artist or is_chinese_lyrics) else 'en'
            script_logger.info(f"Detected language: {language} for artist: {artist}")
            return language
            
        except Exception as e:
            error_msg = f"Error detecting language: {e}"
            script_logger.error(error_msg)
            raise ScriptGenerationError(error_msg)

    def _calculate_max_tokens(self, intro_duration: float) -> int:
        """
        Calculate maximum tokens based on intro duration.
        Assuming average speaking rate of 150 words per minute.
        
        Args:
            intro_duration (float): Duration in seconds
            
        Returns:
            int: Maximum tokens for generation
        """
        words_per_second = 2.5  # 150 words per minute
        max_words = int(intro_duration * words_per_second)
        max_tokens = max_words * 1.5  # Approximate tokens per word
        script_logger.debug(f"Calculated max tokens: {max_tokens} for duration: {intro_duration}s")
        return max_tokens

    def _generate_with_openai(self, prompt: str, max_tokens: int) -> Optional[str]:
        """
        Generate script using OpenAI API.
        
        Args:
            prompt (str): The formatted prompt
            max_tokens (int): Maximum tokens for generation
            
        Returns:
            Optional[str]: Generated script or None if failed
            
        Raises:
            ModelError: If OpenAI API call fails
        """
        try:
            script_logger.info("Generating script with OpenAI")
            response = self.openai_client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": "You are a professional radio DJ."},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.temperature,
                max_tokens=max_tokens,
                stop=["[END]", "First lyrics:"]
            )
            script = response.choices[0].message.content.strip()
            script_logger.info("Successfully generated script with OpenAI")
            return script
        except Exception as e:
            error_msg = f"Error generating with OpenAI: {e}"
            script_logger.error(error_msg)
            raise ModelError(error_msg)

    def _generate_with_deepseek(self, prompt: str, max_tokens: int) -> Optional[str]:
        """
        Generate script using DeepSeek API.
        
        Args:
            prompt (str): The formatted prompt
            max_tokens (int): Maximum tokens for generation
            
        Returns:
            Optional[str]: Generated script or None if failed
            
        Raises:
            ModelError: If DeepSeek API call fails
        """
        try:
            script_logger.info("Generating script with DeepSeek")
            headers = {
                "Authorization": f"Bearer {self.deepseek_api_key}",
                "Content-Type": "application/json"
            }
            
            data = {
                "model": settings.DEEPSEEK_MODEL,
                "messages": [
                    {"role": "system", "content": "你是一位专业的电台DJ。"},
                    {"role": "user", "content": prompt}
                ],
                "temperature": self.temperature,
                "max_tokens": max_tokens,
                "stop": ["[END]", "First lyrics:"]
            }
            
            response = requests.post(
                self.deepseek_api_url,
                headers=headers,
                json=data,
                timeout=30  # 30 second timeout
            )
            
            if response.status_code == 200:
                result = response.json()
                script = result["choices"][0]["message"]["content"].strip()
                script_logger.info("Successfully generated script with DeepSeek")
                return script
            else:
                error_msg = f"DeepSeek API error: {response.status_code} - {response.text}"
                script_logger.error(error_msg)
                raise ModelError(error_msg)
                
        except requests.Timeout:
            error_msg = "DeepSeek API request timed out"
            script_logger.error(error_msg)
            raise ModelError(error_msg)
        except Exception as e:
            error_msg = f"Error generating with DeepSeek: {e}"
            script_logger.error(error_msg)
            raise ModelError(error_msg)

    def _format_prompt(self, metadata: Dict, style: Optional[DJStyle] = None) -> str:
        """
        Format the prompt template with song metadata and style.
        
        Args:
            metadata (Dict): Song metadata including title, artist, etc.
            style (Optional[DJStyle]): DJ style to use, defaults to chill style
            
        Returns:
            str: Formatted prompt
            
        Raises:
            PromptError: If prompt formatting fails
        """
        try:
            # Use default style if none specified
            style = style or self.default_style
            
            # Get base prompt
            base_prompt = self.prompt_template.format(
                title=metadata.get("title", ""),
                artist=metadata.get("artist", ""),
                genres=", ".join(metadata.get("genres", [])),
                moods=", ".join(metadata.get("moods", [])),
                tempo=metadata.get("tempo", 0),
                intro_duration=metadata.get("intro_duration", 10)
            )
            
            # Add style-specific prompt
            style_prompt = self.style_manager.get_style_prompt(style)
            
            prompt = f"{base_prompt}\n\n{style_prompt}"
            script_logger.debug(f"Formatted prompt for style: {style.value}")
            return prompt
            
        except Exception as e:
            error_msg = f"Error formatting prompt: {e}"
            script_logger.error(error_msg)
            raise PromptError(error_msg)

    def generate_script(self, metadata: Dict, style: Optional[DJStyle] = None) -> Tuple[Optional[str], str, str]:
        """
        Generate a DJ script for a song.
        
        Args:
            metadata (Dict): Song metadata including title, artist, etc.
            style (Optional[DJStyle]): DJ style to use, defaults to chill style
            
        Returns:
            Tuple[Optional[str], str, str]: (script, language, model_used)
            
        Raises:
            ScriptGenerationError: If script generation fails
        """
        try:
            script_logger.info(f"Generating script for: {metadata.get('title')} by {metadata.get('artist')}")
            
            # Detect language based on lyrics and artist
            language = self._detect_language(metadata)
            
            # Calculate max tokens based on intro duration
            max_tokens = self._calculate_max_tokens(metadata.get("intro_duration", 10))
            
            # Format prompt with style
            prompt = self._format_prompt(metadata, style)
            
            # Generate script with appropriate model
            script = None
            model_used = ""
            
            if language == 'en':
                for attempt in range(self.max_retries):
                    try:
                        script = self._generate_with_openai(prompt, max_tokens)
                        if script:
                            model_used = "openai"
                            break
                    except ModelError as e:
                        script_logger.warning(f"OpenAI attempt {attempt + 1} failed: {e}")
                        if attempt == self.max_retries - 1:
                            raise
            else:
                for attempt in range(self.max_retries):
                    try:
                        script = self._generate_with_deepseek(prompt, max_tokens)
                        if script:
                            model_used = "deepseek"
                            break
                    except ModelError as e:
                        script_logger.warning(f"DeepSeek attempt {attempt + 1} failed: {e}")
                        if attempt == self.max_retries - 1:
                            # Try OpenAI as fallback
                            try:
                                script = self._generate_with_openai(prompt, max_tokens)
                                if script:
                                    model_used = "openai"
                                    break
                            except ModelError as e:
                                script_logger.error(f"OpenAI fallback failed: {e}")
                                raise
            
            if not script:
                error_msg = "Failed to generate script after all retries"
                script_logger.error(error_msg)
                raise ScriptGenerationError(error_msg)
            
            script_logger.info(f"Successfully generated script using {model_used}")
            return script, language, model_used
            
        except Exception as e:
            error_msg = f"Error generating script: {e}"
            script_logger.error(error_msg)
            raise ScriptGenerationError(error_msg) 