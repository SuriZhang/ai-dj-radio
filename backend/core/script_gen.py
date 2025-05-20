import os
from typing import Dict, Optional, Tuple
from pathlib import Path
import openai
from langdetect import detect
from ..config import settings
from .dj_styles import DJStyle, DJStyleManager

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

    def _load_prompt_template(self) -> str:
        """
        Load the base prompt template from file.
        
        Returns:
            str: The prompt template
        """
        template_path = Path(settings.BASE_DIR) / "prompts" / "base.txt"
        try:
            with open(template_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            print(f"Error loading prompt template: {e}")
            return ""

    def _detect_language(self, metadata: Dict) -> str:
        """
        Detect the language for DJ commentary based on song lyrics and artist.
        
        Args:
            metadata (Dict): Song metadata including lyrics and artist
            
        Returns:
            str: Language code ('en' or 'zh')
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
            
            # If either lyrics or artist is Chinese, use Chinese DJ
            return 'zh' if (is_chinese_artist or is_chinese_lyrics) else 'en'
        
        except Exception as e:
            print(f"Error detecting language: {e}")
            return 'en'  # Default to English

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
        return max_words * 1.5  # Approximate tokens per word

    def _generate_with_openai(self, prompt: str, max_tokens: int) -> Optional[str]:
        """
        Generate script using OpenAI API.
        
        Args:
            prompt (str): The formatted prompt
            max_tokens (int): Maximum tokens for generation
            
        Returns:
            Optional[str]: Generated script or None if failed
        """
        try:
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
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"Error generating with OpenAI: {e}")
            return None

    def _generate_with_deepseek(self, prompt: str, max_tokens: int) -> Optional[str]:
        """
        Generate script using DeepSeek API.
        
        Args:
            prompt (str): The formatted prompt
            max_tokens (int): Maximum tokens for generation
            
        Returns:
            Optional[str]: Generated script or None if failed
        """
        # TODO: Implement DeepSeek API integration
        # For now, return None to indicate not implemented
        return None

    def _format_prompt(self, metadata: Dict, style: Optional[DJStyle] = None) -> str:
        """
        Format the prompt template with song metadata and style.
        
        Args:
            metadata (Dict): Song metadata including title, artist, etc.
            style (Optional[DJStyle]): DJ style to use, defaults to chill style
            
        Returns:
            str: Formatted prompt
        """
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
        
        return f"{base_prompt}\n\n{style_prompt}"

    def generate_script(self, metadata: Dict, style: Optional[DJStyle] = None) -> Tuple[Optional[str], str, str]:
        """
        Generate a DJ script for a song.
        
        Args:
            metadata (Dict): Song metadata including title, artist, etc.
            style (Optional[DJStyle]): DJ style to use, defaults to professional
            
        Returns:
            Tuple[Optional[str], str, str]: (script, language, model_used)
        """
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
            for _ in range(self.max_retries):
                script = self._generate_with_openai(prompt, max_tokens)
                if script:
                    model_used = "openai"
                    break
        else:
            for _ in range(self.max_retries):
                script = self._generate_with_deepseek(prompt, max_tokens)
                if script:
                    model_used = "deepseek"
                    break
        
        return script, language, model_used 