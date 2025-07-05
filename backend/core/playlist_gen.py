import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from openai import OpenAI
from backend.config import settings
from backend.core.logger import playlist_logger
import re

class PlaylistGenerator:
    """
    Generates themed playlists and DJ scripts using DeepSeek Reasoner model.
    
    This class handles:
    1. Playlist generation based on theme and song count
    2. DJ script generation for the playlist
    3. Two-step process using prompt templates
    """
    
    def __init__(self):
        """Initialize the playlist generator with DeepSeek client and prompt templates."""
        self.client = OpenAI(
            api_key=settings.DEEPSEEK_API_KEY,
            base_url="https://api.deepseek.com"
        )
        self.model = "deepseek-reasoner"
        
        # Load prompt templates
        self.playlist_gen_system_prompt = self._load_prompt_template("system_playlist.txt")
        self.script_gen_system_prompt = self._load_prompt_template("system_script.txt")
        self.playlist_template = self._load_prompt_template("playlist_gen.txt")
        self.script_template = self._load_prompt_template("script_gen.txt")
        
        playlist_logger.info("PlaylistGenerator initialized with DeepSeek Reasoner")
    
    def _load_prompt_template(self, filename: str) -> str:
        """Load prompt template from prompts directory."""
        try:
            template_path = Path("prompts") / filename
            with open(template_path, 'r', encoding='utf-8') as f:
                template_content = f.read().strip()
            
            return template_content
        except FileNotFoundError:
            playlist_logger.error(f"Prompt template not found: {filename}")
            raise
        except Exception as e:
            playlist_logger.error(f"Error loading prompt template {filename}: {e}")
            raise
        
    def _generate_timestamp(self) -> str:
        """Generate timestamp string in format YYYYMMDD-HHMMSS."""
        return datetime.now().strftime("%Y%m%d-%H%M%S")
    
    def _sanitize_filename(self, text: str) -> str:
        """Sanitize text for use in filename."""
        # Replace invalid filename characters
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            text = text.replace(char, '_')
        return text.strip()
    
    def _parse_playlist_json(self, content: str, theme: str) -> Optional[List[Dict]]:
        """
        Parse and sanitize playlist JSON response with comprehensive error handling.
        
        Args:
            content (str): Raw JSON content from API response
            theme (str): Theme for debug file naming
            
        Returns:
            Optional[List[Dict]]: Parsed playlist data or None if failed
        """
        try:
            # First attempt - direct parsing
            playlist_data = json.loads(content)
            playlist_logger.info(f"Successfully generated playlist with {len(playlist_data)} songs")
            return playlist_data
        except json.JSONDecodeError as e:
            # playlist_logger.error(f"Failed to parse playlist JSON: {e}")
            # playlist_logger.error(f"Raw content: {content}")
            
            # Attempt to fix common JSON formatting issues
            try:
                import re
                
                # Store original content for debug
                original_content = content
                
                # Clean and sanitize the content
                content = content.strip()
                
                # Remove any leading/trailing text that's not part of JSON
                # Find the first occurrence of either '[' or '{'
                json_start = -1
                for i, char in enumerate(content):
                    if char in '[{':
                        json_start = i
                        break
                
                if json_start >= 0:
                    content = content[json_start:]
                    playlist_logger.debug(f"Trimmed content from position {json_start}")
                
                # Find the last occurrence of either ']' or '}'
                json_end = -1
                for i in range(len(content) - 1, -1, -1):
                    if content[i] in ']}':
                        json_end = i + 1
                        break
                
                if json_end >= 0:
                    content = content[:json_end]
                    playlist_logger.debug(f"Trimmed content to position {json_end}")
                
                # Now ensure we have proper array brackets for playlist
                content = content.strip()
                
                # Check if we already have proper array brackets
                has_opening_bracket = content.startswith('[')
                has_closing_bracket = content.endswith(']')
                
                # Only fix brackets if they're actually missing
                if content.startswith('{') and not has_opening_bracket:
                    # Multiple objects starting with { - wrap in array brackets
                    content = '[' + content
                    playlist_logger.debug("Added missing opening bracket")
                    
                if not has_closing_bracket and not content.endswith(']'):
                    content = content + ']'
                    playlist_logger.debug("Added missing closing bracket")
                
                # Fix missing commas between objects
                # Pattern to find object endings followed by object beginnings without comma
                # This looks for '}' followed by whitespace and '{' without a comma in between
                comma_pattern = r'}\s*(?=\s*{)'
                if re.search(comma_pattern, content):
                    content = re.sub(comma_pattern, '},', content)
                    playlist_logger.debug("Added missing commas between objects")
                
                # Fix common JSON syntax errors
                # Fix trailing commas before closing brackets/braces
                content = re.sub(r',(\s*[}\]])', r'\1', content)
                playlist_logger.debug("Removed trailing commas")
                
                # Fix missing quotes around keys (if any unquoted keys exist)
                # This pattern looks for unquoted keys followed by colon
                unquoted_key_pattern = r'(\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s*:'
                content = re.sub(unquoted_key_pattern, r'\1"\2":', content)
                
                # Fix single quotes to double quotes (JSON requires double quotes)
                # Be careful not to replace single quotes inside double-quoted strings
                content = re.sub(r"'([^']*)'(?=\s*[,}\]])", r'"\1"', content)
                
                # Try parsing the fixed content
                playlist_data = json.loads(content)
                playlist_logger.info(f"Successfully parsed playlist after fixing JSON format, {len(playlist_data)} songs")
                return playlist_data
                
            except json.JSONDecodeError as e2:
                playlist_logger.error(f"Failed to parse playlist JSON after attempted fixes: {e2}")
                playlist_logger.debug(f"Final sanitized content: {content}")
                
                # Save the problematic content for manual inspection
                try:
                    sanitized_theme = self._sanitize_filename(theme)
                    timestamp = self._generate_timestamp()
                    debug_filename = f"debug_playlist_{sanitized_theme}_{timestamp}.txt"
                    debug_path = settings.PLAYLIST_DIR / debug_filename
                    settings.PLAYLIST_DIR.mkdir(parents=True, exist_ok=True)
                    with open(debug_path, 'w', encoding='utf-8') as f:
                        f.write("=== ORIGINAL CONTENT ===\n")
                        f.write(original_content)
                        f.write("\n\n=== PROCESSED CONTENT ===\n")
                        f.write(content)
                        f.write(f"\n\n=== ERROR ===\n{str(e2)}")
                    playlist_logger.info(f"Debug content saved: {debug_path}")
                except Exception as debug_error:
                    playlist_logger.error(f"Failed to save debug content: {debug_error}")
                
                return None
            except Exception as fix_error:
                playlist_logger.error(f"Error during JSON sanitization: {fix_error}")
                return None
            
    def generate_playlist(self, theme: str, num_songs: int, first_song: str) -> Optional[List[Dict]]:
        """
        Generate a playlist based on theme and number of songs.
        
        Args:
            theme (str): Theme for the playlist
            num_songs (int): Number of songs to include
            
        Returns:
            Optional[List[Dict]]: Generated playlist as JSON list or None if failed
        """
        try:
            playlist_logger.info(f"Generating playlist for theme: '{theme}' with {num_songs} songs")
            
            # Use simple string replacement instead of .format() to avoid curly brace conflicts
            playlist_prompt = self.playlist_template.replace("{_theme_}", theme)
            playlist_prompt = playlist_prompt.replace("{_num_songs_}", str(num_songs))
            playlist_prompt = playlist_prompt.replace("{_first_song_}", first_song)
            
            # Prepare messages for DeepSeek Reasoner
            messages = [
                {"role": "system", "content": self.playlist_gen_system_prompt},
                {"role": "user", "content": playlist_prompt}
            ]
            
            # Call DeepSeek Reasoner API
            start_time = datetime.now()
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=1.5, # Higher temperature for more creative responses
                response_format={
                    'type': 'json_object'
                }
            )
            end_time = datetime.now()
            request_duration = end_time - start_time
            
            playlist_logger.info(f"DeepSeek API request completed in {request_duration.total_seconds():.2f} seconds")
            
            # Extract reasoning and content (specific to deepseek-reasoner)
            reasoning_content = response.choices[0].message.reasoning_content
            content = response.choices[0].message.content
            
            playlist_logger.info("DeepSeek reasoning process completed")
            playlist_logger.debug(f"Reasoning content: {reasoning_content}.")
            
            # Save reasoning content to file for analysis
            try:
                sanitized_theme = self._sanitize_filename(theme)
                timestamp = self._generate_timestamp()
                reasoning_filename = f"playlist_reasoning_{timestamp}_{sanitized_theme}.txt"
                reasoning_path = settings.PLAYLIST_DIR / reasoning_filename
                settings.PLAYLIST_DIR.mkdir(parents=True, exist_ok=True)
                with open(reasoning_path, 'w', encoding='utf-8') as f:
                    f.write(reasoning_content)
                playlist_logger.info(f"Reasoning content saved: {reasoning_path}")
            except Exception as e:
                playlist_logger.error(f"Failed to save reasoning content: {e}")
            playlist_logger.debug(f"Raw response content: {content}")
            
            # Clean up the content if needed
            # Sometimes the API returns content with JSON embedded in text
            if '```json' in content:
                # Extract JSON part from markdown code block
                json_start = content.find('```json') + 7
                json_end = content.find('```', json_start)
                if json_end > json_start:
                    content = content[json_start:json_end].strip()
                    playlist_logger.debug("Extracted JSON from markdown code block")
            
            # Parse the JSON response using dedicated playlist parser
            return self._parse_playlist_json(content, theme)
        
        except Exception as e:
            playlist_logger.error(f"Error generating playlist: {str(e)}")
            playlist_logger.exception("Detailed traceback:")
            return None
    
    def generate_script_iteratively(self, theme: str, playlist: List[Dict]) -> Optional[Dict]:
        """
        Generate DJ script iteratively - opening, transitions, and ending separately.
        
        Args:
            theme (str): Theme for the playlist
            playlist (List[Dict]): List of song dictionaries
            
        Returns:
            Optional[Dict]: Generated script as JSON dict or None if failed
        """
        try:
            playlist_logger.info(f"Generating script iteratively for theme: '{theme}'")
            
            # Initialize script structure
            script = {
                "opening": "",
                "transitions": [],
                "ending": ""
            }
            
            # Step 1: Generate opening
            opening = self._generate_opening(theme, playlist[0])
            if not opening:
                playlist_logger.error("Failed to generate opening")
                return None
            script["opening"] = opening
            
            # Step 2: Generate transitions
            for i in range(len(playlist) - 1):
                current_song = playlist[i]
                next_song = playlist[i + 1]
                
                transition = self._generate_transition(current_song, next_song)
                if not transition:
                    playlist_logger.error(f"Failed to generate transition from {current_song['artist']} - {current_song['title']} to {next_song['artist']} - {next_song['title']}")
                    return None
                    
                script["transitions"].append({
                    "from": f"{current_song['artist']} - {current_song['title']}",
                    "to": f"{next_song['artist']} - {next_song['title']}",
                    "script": transition
                })
            
            # Step 3: Generate ending
            ending = self._generate_ending(theme, playlist[-1])
            if not ending:
                playlist_logger.error("Failed to generate ending")
                return None
            script["ending"] = ending
            
            playlist_logger.info("Successfully generated complete script iteratively")
            return script
            
        except Exception as e:
            playlist_logger.error(f"Error generating script iteratively: {e}")
            return None

    def _generate_opening(self, theme: str, first_song: Dict) -> Optional[str]:
        """Generate opening section of the script."""
        try:
            opening_prompt = f"""你是一位资深的中文陪伴型电台DJ，声音温柔、文艺、富有画面感。请为主题为【{theme}】的节目生成开场白。

第一首歌是：{first_song['artist']} - {first_song['title']} ({first_song['year']})

要求：
- 内容长度控制在 **大约60秒语音播报长度**，即约280–320字中文
- 语气温柔、自然、具有情绪感染力
- 包含：
    - 自然向听众问好
    - 介绍你自己（可以用“我是今晚陪你听歌的 DJ 某某”）
    - 提及节目名称（如“你正在收听的是...”）
    - 引入今晚的主题，但**不要用“本期节目主题是...”这种写法**。应像朋友聊天般讲出你为何选这个主题，它带来什么感受
    - 插入一句贴近生活的互动提问（如“现在的你，是还在加班的地铁上？还是刚洗完澡躺在床上呢？”），鼓励听众在评论区/弹幕分享当下心情
    - 自然过渡至第一首歌（不要生硬）

请直接返回开场白文本，不要JSON格式，不要（背景音乐渐弱）等提示："""

            messages = [
                {"role": "system", "content": self.script_gen_system_prompt},
                {"role": "user", "content": opening_prompt}
            ]

            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                temperature=1.5,
            )

            opening = response.choices[0].message.content.strip()
            # Remove parentheses and their contents
            opening = re.sub(r'（[^）]*）', '', opening)
            playlist_logger.info("Successfully generated opening")
            return opening

        except Exception as e:
            playlist_logger.error(f"Error generating opening: {e}")
            return None

    def _generate_transition(self, current_song: Dict, next_song: Dict) -> Optional[str]:
        """Generate transition between two songs."""
        try:
            transition_prompt = f"""你是一位资深的中文陪伴型电台DJ。请为以下两首歌之间生成串词：

刚播放完：{current_song['artist']} - {current_song['title']} ({current_song['year']})
即将播放：{next_song['artist']} - {next_song['title']} ({next_song['year']})

要求：
- 长度控制在130-150字中文（约30秒语音长度）
- 第一人称视角，真实自然
- 语言可带轻微诗意，但不过度造作
- 不要以"接下来是..."或"这首歌是..."作为开头
- 可在结尾自然提及即将播放的歌曲名
- 串词要完整，不突兀，像一个情绪引导（而非功能性播报）
- 可在结尾自然提及即将播放的歌曲名

请直接返回串词文本，不要JSON格式："""

            messages = [
                {"role": "system", "content": self.script_gen_system_prompt},
                {"role": "user", "content": transition_prompt}
            ]

            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                temperature=1.5,
            )

            transition = response.choices[0].message.content.strip()
            playlist_logger.info(f"Successfully generated transition from {current_song['title']} to {next_song['title']}")
            return transition

        except Exception as e:
            playlist_logger.error(f"Error generating transition: {e}")
            return None

    def _generate_ending(self, theme: str, last_song: Dict) -> Optional[str]:
        """Generate ending section of the script."""
        try:
            ending_prompt = f"""你是一位资深的中文陪伴型电台DJ。请为主题为【{theme}】的节目生成结束语。

最后一首歌是：{last_song['artist']} - {last_song['title']} ({last_song['year']})

要求：
- 内容控制在约280-320字中文（60秒语音长度）
- 语气应有余韵、温柔
- 包含：
    - 回顾今晚歌单与主题
    - 对听众陪伴的感性回应
    - 自然引出“时间差不多了”的结束语境
    - 再次提及节目名称和你自己，如果听众喜欢本期节目，邀请他们为本期节目点赞、评论、分享
    - 鼓励听众在评论区分享今晚的感受或推荐歌曲
    - 表达下次再见的期待与祝福

请直接返回结束语文本，不要JSON格式："""

            messages = [
                {"role": "system", "content": self.script_gen_system_prompt},
                {"role": "user", "content": ending_prompt}
            ]

            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                temperature=1.5,
            )

            ending = response.choices[0].message.content.strip()
            # Remove parentheses and their contents
            ending = re.sub(r'（[^）]*）', '', ending)
            playlist_logger.info("Successfully generated ending")
            return ending

        except Exception as e:
            playlist_logger.error(f"Error generating ending: {e}")
            return None
    
    def save_playlist(self, playlist: List[Dict], theme: str, timestamp: str = None) -> Path:
        """
        Save playlist to the configured directory.
        
        Args:
            playlist: Generated playlist data
            theme: Theme of the playlist
            timestamp: Optional timestamp, will generate if not provided
            
        Returns:
            Path: Path to saved file
        """
        if timestamp is None:
            timestamp = self._generate_timestamp()
        
        sanitized_theme = self._sanitize_filename(theme)
        filename = f"playlist_{timestamp}_{sanitized_theme}.json"
        filepath = settings.PLAYLIST_DIR / filename
        
        # Ensure directory exists
        settings.PLAYLIST_DIR.mkdir(parents=True, exist_ok=True)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(playlist, f, ensure_ascii=False, indent=2)
        
        playlist_logger.info(f"Playlist saved to: {filepath}")
        return filepath
    
    def save_script(self, script: Dict, theme: str, timestamp: str = None) -> Path:
        """
        Save script to the configured directory.
        
        Args:
            script: Generated script data
            theme: Theme of the script
            timestamp: Optional timestamp, will generate if not provided
            
        Returns:
            Path: Path to saved file
        """
        if timestamp is None:
            timestamp = self._generate_timestamp()
        
        sanitized_theme = self._sanitize_filename(theme)
        filename = f"script_{timestamp}_{sanitized_theme}.json"
        filepath = settings.SCRIPT_DIR / filename
        
        # Ensure directory exists
        settings.SCRIPT_DIR.mkdir(parents=True, exist_ok=True)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(script, f, ensure_ascii=False, indent=2)
        
        playlist_logger.info(f"Script saved to: {filepath}")
        return filepath
    
    def generate_complete_show(self, theme: str, num_songs: int, first_song: str) -> Tuple[Optional[List[Dict]], Optional[Dict], Optional[str]]:
        """
        Generate complete show with playlist and script using iterative approach.
        
        Args:
            theme (str): Theme for the playlist
            num_songs (int): Number of songs
            first_song (str): First song to include
            
        Returns:
            Tuple[Optional[List[Dict]], Optional[Dict], Optional[str]]: (playlist, script, timestamp) or (None, None, None) if failed
        """
        # Generate timestamp for this session
        timestamp = self._generate_timestamp()
        
        # Step 1: Generate playlist
        playlist = self.generate_playlist(theme, num_songs, first_song)
        if not playlist:
            playlist_logger.error("Failed to generate playlist, cannot continue with script generation")
            return None, None, None
        
        # Step 2: Generate script using iterative approach
        script = self.generate_script_iteratively(theme, playlist)
        
        if not script:
            playlist_logger.error("Failed to generate script")
            # Save playlist even if script generation failed
            try:
                playlist_file = self.save_playlist(playlist, theme, timestamp)
                playlist_logger.info(f"Playlist saved despite script generation failure: {playlist_file}")
            except Exception as e:
                playlist_logger.error(f"Failed to save playlist: {e}")
            return playlist, None, timestamp
        
        # Step 3: Save both playlist and script to files
        try:
            # Save playlist
            playlist_file = self.save_playlist(playlist, theme, timestamp)
            playlist_logger.info(f"Playlist saved: {playlist_file}")
            
            # Save script
            script_file = self.save_script(script, theme, timestamp)
            playlist_logger.info(f"Script saved: {script_file}")
            
        except Exception as e:
            playlist_logger.error(f"Error saving files: {e}")
            # Still return the generated data even if saving failed
        
        return playlist, script, timestamp


def main():
    """Command line interface for playlist generation."""
    parser = argparse.ArgumentParser(description="Generate themed playlists and DJ scripts")
    parser.add_argument("theme", type=str, help="Theme for the playlist (e.g., '深夜听歌', '青春回忆')")
    parser.add_argument("num_songs", type=int, help="Number of songs to include in the playlist")
    parser.add_argument("first_song", type=str, help="first song to include in the playlist")
    parser.add_argument("--custom-output-dir", type=str, 
                       help="Custom directory to save files (overrides default settings)")
    parser.add_argument("--playlist-only", action="store_true", 
                       help="Generate only playlist, skip script generation")
    parser.add_argument("-v", "--verbose", action="store_true", 
                       help="Enable verbose logging")
    
    args = parser.parse_args()
    
    # Setup logging
    import logging

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    
    print(f"Generating playlist with theme: '{args.theme}' ({args.num_songs} songs)")
    
    try:
        # Initialize generator
        generator = PlaylistGenerator()
        
        if args.playlist_only:
            # Generate only playlist
            playlist = generator.generate_playlist(args.theme, args.num_songs, args.first_song)
            if playlist:
                if args.custom_output_dir:
                    # Save to custom directory with timestamp
                    output_path = Path(args.custom_output_dir)
                    output_path.mkdir(parents=True, exist_ok=True)
                    timestamp = generator._generate_timestamp()
                    sanitized_theme = generator._sanitize_filename(args.theme)
                    playlist_file = output_path / f"playlist_{sanitized_theme}_{timestamp}.json"
                    with open(playlist_file, 'w', encoding='utf-8') as f:
                        json.dump(playlist, f, ensure_ascii=False, indent=2)
                else:
                    # Save to configured directory
                    playlist_file = generator.save_playlist(playlist, args.theme)
                
                print(f"Playlist saved to: {playlist_file}")
                
                # Display playlist summary
                print("\n=== Generated Playlist ===")
                for i, song in enumerate(playlist, 1):
                    print(f"{i}. {song['artist']} - {song['title']} ({song['year']})")
                    print(f"   Reason: {song['reason']}")
                    print(f"   Link: {song['link']}")
                    print()
            else:
                print("Failed to generate playlist")
                sys.exit(1)
        else:
            # Generate complete show
            playlist, script, timestamp = generator.generate_complete_show(args.theme, args.num_songs, args.first_song)
            
            if playlist:
                if args.custom_output_dir:
                    # Save to custom directory
                    output_path = Path(args.custom_output_dir)
                    output_path.mkdir(parents=True, exist_ok=True)
                    sanitized_theme = generator._sanitize_filename(args.theme)
                    playlist_file = output_path / f"playlist_{sanitized_theme}_{timestamp}.json"
                    with open(playlist_file, 'w', encoding='utf-8') as f:
                        json.dump(playlist, f, ensure_ascii=False, indent=2)
                else:
                    # Save to configured directory
                    playlist_file = generator.save_playlist(playlist, args.theme, timestamp)
                
                print(f"Playlist saved to: {playlist_file}")
                
                # Display playlist summary
                print("\n=== Generated Playlist ===")
                for i, song in enumerate(playlist, 1):
                    print(f"{i}. {song['artist']} - {song['title']} ({song['year']})")
                    print(f"   Reason: {song['reason']}")
                    print(f"   Link: {song['link']}")
                    print()
            
            if script:
                if args.custom_output_dir:
                    # Save to custom directory
                    output_path = Path(args.custom_output_dir)
                    sanitized_theme = generator._sanitize_filename(args.theme)
                    script_file = output_path / f"script_{sanitized_theme}_{timestamp}.json"
                    with open(script_file, 'w', encoding='utf-8') as f:
                        json.dump(script, f, ensure_ascii=False, indent=2)
                else:
                    # Save to configured directory
                    script_file = generator.save_script(script, args.theme, timestamp)
                
                print(f"DJ script saved to: {script_file}")
                
                # Display script summary
                print("\n=== Generated DJ Script ===")
                print(f"Opening: {script['opening'][:100]}...")
                print(f"Transitions: {len(script['transitions'])} segments")
                print(f"Ending: {script['ending'][:100]}...")
            
            if not playlist and not script:
                print("Failed to generate playlist and script")
                sys.exit(1)
            elif not script:
                print("Generated playlist but failed to generate script")
                sys.exit(1)
    
    except KeyboardInterrupt:
        print("\nOperation cancelled by user")
        sys.exit(1)
    except Exception as e:
        playlist_logger.error(f"Unexpected error: {e}")
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
    
# # Generate complete show (playlist + script)
# python -m backend.core.playlist_gen "深夜听歌" 4 "周杰伦-稻香"

# # Generate only playlist
# python backend/core/playlist_gen.py "青春回忆" 6 --playlist-only

# # Verbose output
# python backend/core/playlist_gen.py "雨夜心情" 5 -v