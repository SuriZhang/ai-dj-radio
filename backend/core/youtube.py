import yt_dlp
from pathlib import Path
from typing import Optional, Tuple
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

    def download_song(self, video_id: str) -> Optional[Path]:
        """
        Download a song from YouTube using its video ID.
        
        Args:
            video_id (str): The YouTube video ID
            
        Returns:
            Optional[Path]: Path to the downloaded audio file if successful, None otherwise
        """
        try:
            with yt_dlp.YoutubeDL(self.ydl_opts) as ydl:
                info = ydl.extract_info(video_id, download=True)
                if info:
                    # Get the filename from the info dict
                    filename = ydl.prepare_filename(info)
                    # Convert to the correct extension
                    audio_path = Path(filename).with_suffix(f'.{settings.AUDIO_OUTPUT_FORMAT}')
                    return audio_path if audio_path.exists() else None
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
            audio_path = self.download_song(video_id)
            return video_id, audio_path
        return None, None 