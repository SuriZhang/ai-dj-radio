import requests
from typing import Optional, Dict, List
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