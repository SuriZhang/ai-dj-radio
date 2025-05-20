import requests
from typing import Optional
from bs4 import BeautifulSoup
from ..config import settings

class LyricsFetcher:
    """
    Handles fetching lyrics from Genius API.
    
    This class provides methods to:
    1. Search for a song on Genius
    2. Fetch the lyrics for the best matching result
    3. Parse and clean the lyrics from HTML
    """
    
    def __init__(self):
        self.base_url = "https://api.genius.com"
        self.headers = {
            "Authorization": f"Bearer {settings.GENIUS_ACCESS_TOKEN}",
            "User-Agent": "AI-DJ-Radio/1.0"
        }

    def search_song(self, title: str, artist: str) -> Optional[str]:
        """
        Search for a song on Genius and return the best matching song ID.
        
        Args:
            title (str): The song title
            artist (str): The artist name
            
        Returns:
            Optional[str]: The Genius song ID if found, None otherwise
        """
        search_url = f"{self.base_url}/search"
        params = {
            "q": f"{title} {artist}"
        }
        
        try:
            response = requests.get(search_url, headers=self.headers, params=params)
            response.raise_for_status()
            
            data = response.json()
            if data["response"]["hits"]:
                # Get the first hit
                hit = data["response"]["hits"][0]
                return hit["result"]["id"]
        except Exception as e:
            print(f"Error searching for song on Genius: {e}")
            return None
        return None

    def _clean_lyrics(self, lyrics_html: str) -> str:
        """
        Clean and format lyrics from HTML.
        
        Args:
            lyrics_html (str): Raw HTML containing lyrics
            
        Returns:
            str: Cleaned lyrics text
        """
        soup = BeautifulSoup(lyrics_html, 'html.parser')
        
        # Find the lyrics container
        lyrics_div = soup.find('div', {'class': 'Lyrics__Container-sc-1ynbvzw-1'})
        if not lyrics_div:
            return ""
        
        # Extract and clean lyrics
        lyrics = []
        for element in lyrics_div.stripped_strings:
            # Skip section headers and other non-lyric content
            if not element.startswith('[') and not element.endswith(']'):
                lyrics.append(element)
        
        return '\n'.join(lyrics)

    def get_lyrics(self, song_id: str) -> Optional[str]:
        """
        Fetch lyrics for a song using its Genius ID.
        
        Args:
            song_id (str): The Genius song ID
            
        Returns:
            Optional[str]: The song lyrics if found, None otherwise
        """
        song_url = f"{self.base_url}/songs/{song_id}"
        
        try:
            response = requests.get(song_url, headers=self.headers)
            response.raise_for_status()
            
            data = response.json()
            if "response" in data and "song" in data["response"]:
                song = data["response"]["song"]
                # Get the lyrics URL
                lyrics_url = song["url"]
                
                # Fetch the actual lyrics page
                lyrics_response = requests.get(lyrics_url)
                lyrics_response.raise_for_status()
                
                # Parse and clean the lyrics
                lyrics = self._clean_lyrics(lyrics_response.text)
                if lyrics:
                    return lyrics
                else:
                    print(f"No lyrics found for {song['title']}")
                    return None
        except Exception as e:
            print(f"Error fetching lyrics: {e}")
            return None
        return None

    def process_song(self, title: str, artist: str) -> Optional[str]:
        """
        Process a song by searching and fetching its lyrics.
        
        Args:
            title (str): The song title
            artist (str): The artist name
            
        Returns:
            Optional[str]: The song lyrics if found, None otherwise
        """
        song_id = self.search_song(title, artist)
        if song_id:
            return self.get_lyrics(song_id)
        return None 