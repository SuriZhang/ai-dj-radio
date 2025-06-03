import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from openai import OpenAI
from backend.config import settings
from backend.core.logger import playlist_logger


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
            
            # Convert double braces back to single braces for our format variables
            if filename in ["playlist_gen.txt", "script_gen.txt"]:
                # Replace our specific format variables from double braces to single braces
                template_content = template_content.replace("{{theme}}", "{theme}")
                template_content = template_content.replace("{{num_songs}}", "{num_songs}")
                template_content = template_content.replace("{{first_song}}", "{first_song}")
                
                # For script template, also handle playlist_json
                if filename == "script_gen.txt":
                    template_content = template_content.replace("{{playlist_json}}", "{playlist_json}")
            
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
            
            # Format the playlist generation prompt
            playlist_prompt = self.playlist_template.format(
                theme=theme,
                num_songs=num_songs,
                first_song=first_song
            )
            
            # Prepare messages for DeepSeek Reasoner
            messages = [
                {"role": "system", "content": self.playlist_gen_system_prompt},
                {"role": "user", "content": playlist_prompt}
            ]
            
            
            # Call DeepSeek Reasoner API
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=1.5 # Higher temperature for more creative responses
            )
            
            # Extract reasoning and content (specific to deepseek-reasoner)
            reasoning_content = response.choices[0].message.reasoning_content
            content = response.choices[0].message.content
            
            playlist_logger.info("DeepSeek reasoning process completed")
            playlist_logger.debug(f"Reasoning content: {reasoning_content}.")
            
            # Save reasoning content to file for analysis
            try:
                sanitized_theme = self._sanitize_filename(theme)
                timestamp = self._generate_timestamp()
                reasoning_filename = f"playlist_reasoning_{sanitized_theme}_{timestamp}.txt"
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
            
            # Parse the JSON response
            try:
                playlist_data = json.loads(content)
                playlist_logger.info(f"Successfully generated playlist with {len(playlist_data)} songs")
                return playlist_data
            except json.JSONDecodeError as e:
                playlist_logger.error(f"Failed to parse playlist JSON: {e}")
                playlist_logger.error(f"Raw content: {content}")
                
                # Attempt to fix common JSON formatting issues
                try:
                    # Try to find a valid JSON array in the content
                    content = content.strip()
                    if not content.startswith('['):
                        # Find the first '[' character
                        start_idx = content.find('[')
                        if start_idx >= 0:
                            content = content[start_idx:]
                            playlist_logger.debug(f"Trimmed content to start with '[': {content[:100]}...")
                    
                    # Ensure content ends with ']'
                    if not content.rstrip().endswith(']'):
                        end_idx = content.rfind(']')
                        if end_idx >= 0:
                            content = content[:end_idx+1]
                            playlist_logger.debug(f"Trimmed content to end with ']': {content[-100:]}...")
                    
                    # Try parsing again
                    playlist_data = json.loads(content)
                    playlist_logger.info(f"Successfully parsed playlist after fixing JSON format, {len(playlist_data)} songs")
                    return playlist_data
                except json.JSONDecodeError as e2:
                    playlist_logger.error(f"Failed to parse playlist JSON after attempted fixes: {e2}")
                    return None
            
        except Exception as e:
            playlist_logger.error(f"Error generating playlist: {str(e)}")
            playlist_logger.exception("Detailed traceback:")
            return None
    
    def generate_script(self, theme: str, num_songs: int, playlist_json: str) -> Optional[Dict]:
        """
        Generate DJ script based on playlist.
        
        Args:
            theme (str): Theme for the playlist
            num_songs (int): Number of songs
            playlist_json (str): JSON string of the playlist
            
        Returns:
            Optional[Dict]: Generated script as JSON dict or None if failed
        """
        try:
            playlist_logger.info(f"Generating script for theme: '{theme}'")
            
            # Format the script generation prompt
            script_prompt = self.script_template.format(
                theme=theme,
                num_songs=num_songs,
                playlist_json=playlist_json
            )
            
            # Prepare messages for DeepSeek Reasoner
            messages = [
                {"role": "system", "content": self.script_gen_system_prompt},
                {"role": "user", "content": script_prompt}
            ]
            
            # Call DeepSeek Reasoner API
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=1.5
            )
            
            # Extract reasoning and content (specific to deepseek-reasoner)
            reasoning_content = response.choices[0].message.reasoning_content
            content = response.choices[0].message.content
            
            playlist_logger.info("DeepSeek script generation completed")
            playlist_logger.debug(f"Reasoning content: {reasoning_content}.")
            
            # Save reasoning content to file for analysis
            try:
                sanitized_theme = self._sanitize_filename(theme)
                timestamp = self._generate_timestamp()
                reasoning_filename = f"script_reasoning_{sanitized_theme}_{timestamp}.txt"
                reasoning_path = settings.SCRIPT_DIR / reasoning_filename
                settings.SCRIPT_DIR.mkdir(parents=True, exist_ok=True)
                with open(reasoning_path, 'w', encoding='utf-8') as f:
                    f.write(reasoning_content)
                playlist_logger.info(f"Reasoning content saved: {reasoning_path}")
            except Exception as e:
                playlist_logger.error(f"Failed to save reasoning content: {e}")
            
            # Clean up the content if needed
            # Sometimes the API returns content with JSON embedded in text
            if '```json' in content:
                # Extract JSON part from markdown code block
                json_start = content.find('```json') + 7
                json_end = content.find('```', json_start)
                if json_end > json_start:
                    content = content[json_start:json_end].strip()
                    playlist_logger.debug("Extracted JSON from markdown code block")
            
            # Parse the JSON response
            try:
                script_data = json.loads(content)
                playlist_logger.info("Successfully generated DJ script")
                return script_data
            except json.JSONDecodeError as e:
                playlist_logger.error(f"Failed to parse script JSON: {e}")
                playlist_logger.error(f"Raw content: {content}")
                
                # save the raw content to a file for debugging
                filename = f"raw_script_{self._generate_timestamp()}_{theme}.txt"
                raw_script_path = settings.SCRIPT_DIR / filename
                settings.SCRIPT_DIR.mkdir(parents=True, exist_ok=True)
                with open(raw_script_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                playlist_logger.info(f"Raw script content saved for debugging: {raw_script_path}")
                
                # Attempt to fix common JSON formatting issues for script
                try:
                    # Fix missing "script": keys in transitions
                    import re
                    
                    # Pattern to find transitions missing "script": key
                    # Look for lines that start with quote but don't have a colon (missing key)
                    fixed_content = content
                    
                    # Find transitions array and fix missing script keys
                    transitions_match = re.search(r'"transitions":\s*\[(.*?)\]', fixed_content, re.DOTALL)
                    if transitions_match:
                        transitions_content = transitions_match.group(1)
                        
                        # Split by transition objects
                        transition_parts = re.split(r'},\s*{', transitions_content)
                        fixed_transitions = []
                        
                        for i, part in enumerate(transition_parts):
                            # Clean up the part
                            if i == 0:
                                part = part.lstrip('{').strip()
                            if i == len(transition_parts) - 1:
                                part = part.rstrip('}').strip()
                            
                            # Check if this part has a line that looks like content without a key
                            lines = part.split('\n')
                            fixed_lines = []
                            
                            for line in lines:
                                stripped = line.strip()
                                # If line starts with quote but doesn't contain colon, it might be missing "script":
                                if (stripped.startswith('"') and ':' not in stripped and 
                                    not stripped.startswith('"from"') and not stripped.startswith('"to"')):
                                    # Add "script": before the content
                                    fixed_lines.append(line.replace(stripped, f'"script": {stripped}'))
                                else:
                                    fixed_lines.append(line)
                            
                            fixed_transitions.append('\n'.join(fixed_lines))
                        
                        # Reconstruct the transitions
                        fixed_transitions_str = '{\n' + '\n    },\n    {\n'.join(fixed_transitions) + '\n    }'
                        fixed_content = fixed_content.replace(transitions_match.group(0), f'"transitions": [\n    {fixed_transitions_str}\n  ]')
                    
                    # Try parsing the fixed content
                    script_data = json.loads(fixed_content)
                    playlist_logger.info("Successfully parsed script after fixing JSON format")
                    return script_data
                    
                except json.JSONDecodeError as e2:
                    playlist_logger.error(f"Failed to parse script JSON after attempted fixes: {e2}")
                    return None
                except Exception as fix_error:
                    playlist_logger.error(f"Error during JSON fix attempt: {fix_error}")
                    return None
                
        except Exception as e:
            playlist_logger.error(f"Error generating script: {e}")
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
        Generate complete show with playlist and script.
        
        Args:
            theme (str): Theme for the playlist
            num_songs (int): Number of songs
            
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
        
        # Step 2: Generate script using the playlist
        playlist_json = json.dumps(playlist, ensure_ascii=False, indent=2)
        script = self.generate_script(theme, num_songs, playlist_json)
        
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