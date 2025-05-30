import requests
from typing import Optional, Dict, List
import lyricsgenius # Add this import
import re # Add this import for regex operations
from ..config import settings

class SpotifyMetadataFetcher:
    """
    Handles fetching song metadata from Spotify API.
    
    This class provides methods to:
    1. Search for a song on Spotify
    2. Fetch audio features (tempo, energy, etc.)
    3. Get genre and mood information
    """
    
    def __init__(self):
        self.base_url = "https://api.spotify.com/v1"
        self.token = None
        self._get_access_token()

    def _get_access_token(self) -> None:
        """
        Get Spotify API access token using client credentials.
        """
        auth_url = "https://accounts.spotify.com/api/token"
        auth_data = {
            "grant_type": "client_credentials"
        }
        auth_headers = {
            "Authorization": f"Basic {settings.SPOTIFY_CLIENT_ID}:{settings.SPOTIFY_CLIENT_SECRET}"
        }
        
        try:
            response = requests.post(auth_url, data=auth_data, headers=auth_headers)
            response.raise_for_status()
            self.token = response.json()["access_token"]
        except Exception as e:
            print(f"Error getting Spotify access token: {e}")
            self.token = None

    def search_song(self, title: str, artist: str) -> Optional[str]:
        """
        Search for a song on Spotify and return its ID.
        
        Args:
            title (str): The song title
            artist (str): The artist name
            
        Returns:
            Optional[str]: The Spotify track ID if found, None otherwise
        """
        if not self.token:
            return None
            
        search_url = f"{self.base_url}/search"
        headers = {"Authorization": f"Bearer {self.token}"}
        params = {
            "q": f"track:{title} artist:{artist}",
            "type": "track",
            "limit": 1
        }
        
        try:
            response = requests.get(search_url, headers=headers, params=params)
            response.raise_for_status()
            
            data = response.json()
            if data["tracks"]["items"]:
                return data["tracks"]["items"][0]["id"]
        except Exception as e:
            print(f"Error searching for song on Spotify: {e}")
            return None
        return None

    def get_audio_features(self, track_id: str) -> Optional[Dict]:
        """
        Get audio features for a track.
        
        Args:
            track_id (str): The Spotify track ID
            
        Returns:
            Optional[Dict]: Dictionary containing audio features
        """
        if not self.token:
            return None
            
        features_url = f"{self.base_url}/audio-features/{track_id}"
        headers = {"Authorization": f"Bearer {self.token}"}
        
        try:
            response = requests.get(features_url, headers=headers)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"Error getting audio features: {e}")
            return None

    def get_artist_genres(self, artist_id: str) -> List[str]:
        """
        Get genres associated with an artist.
        
        Args:
            artist_id (str): The Spotify artist ID
            
        Returns:
            List[str]: List of genres
        """
        if not self.token:
            return []
            
        artist_url = f"{self.base_url}/artists/{artist_id}"
        headers = {"Authorization": f"Bearer {self.token}"}
        
        try:
            response = requests.get(artist_url, headers=headers)
            response.raise_for_status()
            return response.json()["genres"]
        except Exception as e:
            print(f"Error getting artist genres: {e}")
            return []

    def _get_mood_tags(self, features: Dict) -> List[str]:
        """
        Generate mood tags based on audio features.
        
        Args:
            features (Dict): Audio features from Spotify
            
        Returns:
            List[str]: List of mood tags
        """
        moods = []
        
        # Energy level
        if features["energy"] > 0.8:
            moods.append("high-energy")
        elif features["energy"] < 0.3:
            moods.append("chill")
            
        # Danceability
        if features["danceability"] > 0.7:
            moods.append("danceable")
            
        # Valence (musical positiveness)
        if features["valence"] > 0.7:
            moods.append("happy")
        elif features["valence"] < 0.3:
            moods.append("sad")
            
        # Tempo
        if features["tempo"] > 150:
            moods.append("fast")
        elif features["tempo"] < 90:
            moods.append("slow")
            
        return moods

    def process_song(self, title: str, artist: str) -> Optional[Dict]:
        """
        Process a song to get all metadata.
        
        Args:
            title (str): The song title
            artist (str): The artist name
            
        Returns:
            Optional[Dict]: Dictionary containing all metadata
        """
        track_id = self.search_song(title, artist)
        if not track_id:
            return None
            
        features = self.get_audio_features(track_id)
        if not features:
            return None
            
        # Get track info to get artist ID
        track_url = f"{self.base_url}/tracks/{track_id}"
        headers = {"Authorization": f"Bearer {self.token}"}
        
        try:
            response = requests.get(track_url, headers=headers)
            response.raise_for_status()
            track_data = response.json()
            
            # Get artist genres
            artist_id = track_data["artists"][0]["id"]
            genres = self.get_artist_genres(artist_id)
            
            # Get mood tags
            moods = self._get_mood_tags(features)
            
            return {
                "genres": genres,
                "moods": moods,
                "tempo": features["tempo"],
                "energy": features["energy"],
                "danceability": features["danceability"],
                "valence": features["valence"]
            }
        except Exception as e:
            print(f"Error getting track info: {e}")
            return None 


class LyricsFetcher:
    """
    Handles fetching song lyrics.
    """
    def __init__(self):
        """
        Initializes the LyricsFetcher.
        Sets up API keys or configurations for Genius.
        """
        if settings.GENIUS_ACCESS_TOKEN:
            self.genius = lyricsgenius.Genius(settings.GENIUS_ACCESS_TOKEN, 
                                              verbose=False, 
                                              remove_section_headers=True,
                                              timeout=15, # Increased timeout
                                              retries=2) # Added retries
        else:
            self.genius = None
            print("GENIUS_ACCESS_TOKEN not found. Lyrics fetching will be disabled.")

    def fetch_lyrics(self, title: str, artist: str) -> Optional[str]:
        """
        Fetches lyrics for a given song title and artist using Genius.

        Args:
            title (str): The title of the song.
            artist (str): The artist of the song.

        Returns:
            Optional[str]: The lyrics as a single string if found, otherwise None.
        """
        if not self.genius:
            print("LyricsFetcher not initialized. Skipping lyrics search.")
            return None
        try:
            # Sanitize title and artist to improve search results
            # Remove content in parentheses and common terms like "feat." or "with"
            clean_title = re.sub(r'\s*\(.*?\)\s*', '', title).strip()
            clean_artist = re.sub(r'\s*\(.*?\)\s*', '', artist).split('feat.')[0].split('with')[0].strip()

            song = self.genius.search_song(clean_title, clean_artist)
            if song:
                lyrics = song.lyrics
                # Remove the first line if it's typically "Artist - Title Lyrics" or similar
                # and also remove song structure annotations like [Chorus], [Verse], etc.
                # and common "Embed" text.
                lines = lyrics.split('\n')
                if lines:
                    # Check if the first line is a title header
                    if clean_title.lower() in lines[0].lower() and clean_artist.lower() in lines[0].lower() and "lyrics" in lines[0].lower():
                        lines = lines[1:]
                
                processed_lyrics = []
                for line in lines:
                    # Remove section headers like [Chorus], [Verse 1], etc.
                    cleaned_line = re.sub(r'^\[.*?\]$', '', line.strip())
                    # Remove "Embed" and anything after it (often view counts or junk)
                    if "embed" in cleaned_line.lower(): # case-insensitive check for "embed"
                        cleaned_line = cleaned_line.lower().split("embed")[0].strip()
                    # Filter out lines that are just numbers (often view counts left over)
                    if not cleaned_line.isdigit():
                        processed_lyrics.append(cleaned_line)
                
                lyrics = "\n".join(filter(None, processed_lyrics)) # Remove empty lines

                # Remove "You might also like" sections
                if "you might also like" in lyrics.lower(): # case-insensitive check
                    lyrics = lyrics.lower().split("you might also like")[0].strip()
                
                # Final cleanup of bracketed text and ensure it's not just whitespace
                lyrics = re.sub(r'\[.*?\]', '', lyrics).strip()
                
                return lyrics if lyrics else None
            else:
                print(f"Lyrics not found for {title} by {artist} (Searched for: {clean_title} by {clean_artist}).")
                return None
        except requests.exceptions.Timeout:
            print(f"Timeout while fetching lyrics for {title} by {artist}. Genius API might be slow or down.")
            return None
        except Exception as e:
            # Log the full error for debugging but return a generic message to the user
            print(f"Error fetching lyrics for {title} by {artist}: {type(e).__name__} - {e}")
            return None


def get_song_metadata(title: str, artist: str) -> Optional[Dict]:
    """
    Fetches song metadata from Spotify and lyrics from Genius.

    Args:
        title (str): The title of the song.
        artist (str): The artist of the song.

    Returns:
        Optional[Dict]: A dictionary containing song metadata and lyrics,
                         or None if essential Spotify metadata cannot be fetched.
    """
    spotify_fetcher = SpotifyMetadataFetcher()
    lyrics_fetcher = LyricsFetcher()

    print(f"Fetching Spotify metadata for {title} by {artist}...")
    spotify_data = spotify_fetcher.process_song(title, artist)

    if spotify_data is None:
        print(f"Could not fetch critical metadata from Spotify for {title} by {artist}. Aborting.")
        return None

    print(f"Fetching lyrics for {title} by {artist}...")
    lyrics_data = lyrics_fetcher.fetch_lyrics(title, artist)

    return {
        "title": title,
        "artist": artist,
        "spotify_metadata": spotify_data,
        "lyrics": lyrics_data
    }