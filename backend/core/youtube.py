import yt_dlp
from pathlib import Path
from typing import Optional, Tuple
import re
from ..config import settings

class YouTubeDownloader:
    """
    Handles YouTube song search and download functionality.
    
    This class provides methods to:
    1. Search for a song on YouTube
    2. Download the audio from the best matching video
    3. Save it in the appropriate format
    """
    
    def __init__(self):
        self.ydl_opts = {
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': settings.AUDIO_OUTPUT_FORMAT,
                'preferredquality': settings.AUDIO_QUALITY,
            }],
            'outtmpl': str(settings.RAW_AUDIO_DIR / '%(title)s.%(ext)s'),
            'quiet': True,
            'no_warnings': True,
        }

    def _sanitize_filename(self, text: str) -> str:
        """
        Sanitize text for use in filenames by removing/replacing problematic characters.
        """
        # Remove or replace characters that are problematic in filenames
        text = re.sub(r'[<>:"/\\|?*]', '', text)
        text = re.sub(r'\s+', ' ', text)  # Replace multiple spaces with single space
        return text.strip()

    def search_song(self, title: str, artist: str) -> Optional[str]:
        """
        Search for a song on YouTube and return the best matching video ID.
        
        Args:
            title (str): The song title
            artist (str): The artist name
            
        Returns:
            Optional[str]: The YouTube video ID if found, None otherwise
        """
        search_query = f"{artist} - {title} audio"
        
        with yt_dlp.YoutubeDL(self.ydl_opts) as ydl:
            try:
                # Search for the video
                result = ydl.extract_info(f"ytsearch1:{search_query}", download=False)
                if result and 'entries' in result and result['entries']:
                    return result['entries'][0]['id']
            except Exception as e:
                print(f"Error searching for song: {e}")
                return None
        return None

    def download_song(self, video_id: str, title: str, artist: str) -> Optional[Path]:
        """
        Download a song from YouTube using its video ID with custom filename.
        
        Args:
            video_id (str): The YouTube video ID
            title (str): The song title
            artist (str): The artist name
            
        Returns:
            Optional[Path]: Path to the downloaded audio file if successful, None otherwise
        """
        try:
            # Create custom filename
            sanitized_artist = self._sanitize_filename(artist)
            sanitized_title = self._sanitize_filename(title)
            custom_filename = f"{sanitized_artist}-{sanitized_title}"
            
            # Update ydl_opts with custom filename - use the target format directly
            custom_opts = self.ydl_opts.copy()
            custom_opts['outtmpl'] = str(settings.RAW_AUDIO_DIR / f'{custom_filename}.%(ext)s')
            
            with yt_dlp.YoutubeDL(custom_opts) as ydl:
                info = ydl.extract_info(video_id, download=True)
                if info:
                    # After post-processing, the file should have the target format extension
                    expected_path = settings.RAW_AUDIO_DIR / f"{custom_filename}.{settings.AUDIO_OUTPUT_FORMAT}"
                    
                    # Check if the file exists with the expected name
                    if expected_path.exists():
                        return expected_path
                    
                    # Fallback: search for any file with our custom filename pattern
                    pattern = f"{custom_filename}.*"
                    matching_files = list(settings.RAW_AUDIO_DIR.glob(pattern))
                    
                    if matching_files:
                        actual_file = matching_files[0]
                        print(f"Found downloaded file: {actual_file}")
                        
                        # If the extension doesn't match our target format, rename it
                        if actual_file.suffix.lstrip('.') != settings.AUDIO_OUTPUT_FORMAT:
                            target_path = settings.RAW_AUDIO_DIR / f"{custom_filename}.{settings.AUDIO_OUTPUT_FORMAT}"
                            try:
                                actual_file.rename(target_path)
                                print(f"Renamed {actual_file} to {target_path}")
                                return target_path
                            except Exception as rename_error:
                                print(f"Could not rename file: {rename_error}")
                                return actual_file  # Return the original file even if rename failed
                        else:
                            return actual_file
                    
                    print(f"No files found matching pattern: {pattern}")
                    return None
        except Exception as e:
            print(f"Error downloading song: {e}")
            return None
        return None

    def process_song(self, title: str, artist: str) -> Tuple[Optional[str], Optional[Path]]:
        """
        Process a song by searching and downloading it.
        
        Args:
            title (str): The song title
            artist (str): The artist name
            
        Returns:
            Tuple[Optional[str], Optional[Path]]: A tuple containing the video ID and the path to the downloaded file
        """
        video_id = self.search_song(title, artist)
        if video_id:
            audio_path = self.download_song(video_id, title, artist)
            return video_id, audio_path
        return None, None