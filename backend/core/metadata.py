import requests
from typing import Optional, Dict, List, Tuple
import lyricsgenius 
import re 
import syncedlyrics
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
            "grant_type": "client_credentials",
            "client_id": settings.SPOTIFY_CLIENT_ID,
            "client_secret": settings.SPOTIFY_CLIENT_SECRET
        }
        auth_headers = {
            "Content-Type": "application/x-www-form-urlencoded"
        }
        
        if not settings.SPOTIFY_CLIENT_ID or not settings.SPOTIFY_CLIENT_SECRET:
            print("Error: SPOTIFY_CLIENT_ID or SPOTIFY_CLIENT_SECRET not configured in settings.")
            self.token = None
            return

        # print(f"Requesting Spotify access token with Client ID: {settings.SPOTIFY_CLIENT_ID}")
        
        try:
            response = requests.post(auth_url, data=auth_data, headers=auth_headers)
            response.raise_for_status() # Raises an HTTPError for bad responses (4XX or 5XX)
            self.token = response.json()["access_token"]
            print(f"Successfully obtained Spotify access token.")
        except requests.exceptions.HTTPError as http_err:
            print(f"HTTP error occurred while getting Spotify access token: {http_err}")
            print(f"Response status code: {response.status_code}")
            print(f"Response text: {response.text}")
            self.token = None
        except requests.exceptions.RequestException as req_err:
            print(f"Request exception occurred while getting Spotify access token: {req_err}")
            self.token = None
        except KeyError:
            print(f"Error: 'access_token' not found in Spotify response. Response: {response.text}")
            self.token = None
        except Exception as e:
            print(f"An unexpected error occurred while getting Spotify access token: {e}")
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
            
            # Extract album images
            album_images = []
            if "album" in track_data and "images" in track_data["album"]:
                for image in track_data["album"]["images"]:
                    album_images.append({
                        "url": image.get("url"),
                        "height": image.get("height"),
                        "width": image.get("width")
                    })
            
            # Extract additional track metadata
            album_info = track_data.get("album", {})
            
            return {
                "track_id": track_id,
                "name": track_data.get("name"),
                "duration_ms": track_data.get("duration_ms"),
                "popularity": track_data.get("popularity"),
                "explicit": track_data.get("explicit"),
                "preview_url": track_data.get("preview_url"),
                "external_urls": track_data.get("external_urls", {}),
                "album": {
                    "id": album_info.get("id"),
                    "name": album_info.get("name"),
                    "album_type": album_info.get("album_type"),
                    "release_date": album_info.get("release_date"),
                    "total_tracks": album_info.get("total_tracks"),
                    "images": album_images
                },
                "artists": [
                    {
                        "id": artist.get("id"),
                        "name": artist.get("name"),
                        "external_urls": artist.get("external_urls", {})
                    }
                    for artist in track_data.get("artists", [])
                ],
                "genres": genres
            }
        except Exception as e:
            print(f"Error getting track info: {e}")
            return None


class LyricsFetcher:
    """
    Handles fetching song lyrics and synced lyrics (LRC).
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

    def fetch_synced_lyrics(self, title: str, artist: str, save_to_file: bool = True) -> Optional[str]:
        """
        Fetches synced lyrics (LRC format) for a given song.

        Args:
            title (str): The title of the song.
            artist (str): The artist of the song.
            save_to_file (bool): Whether to save the LRC content to a file.

        Returns:
            Optional[str]: The LRC lyrics as a string if found, otherwise None.
        """
        try:
            # Clean title and artist for better search results
            clean_title = re.sub(r'\s*\(.*?\)\s*', '', title).strip()
            clean_artist = re.sub(r'\s*\(.*?\)\s*', '', artist).split('feat.')[0].split('with')[0].strip()
            
            print(f"Searching for synced lyrics: {clean_title} by {clean_artist}")
            
            # Use syncedlyrics to get LRC content
            lrc_content = syncedlyrics.search(f"{clean_title} {clean_artist}")
            
            if lrc_content:
                print(f"Found synced lyrics for {title} by {artist}")
                
                if save_to_file:
                    # Create safe filename
                    safe_title = re.sub(r'[<>:"/\\|?*]', '', clean_title)
                    safe_artist = re.sub(r'[<>:"/\\|?*]', '', clean_artist)
                    filename = f"{safe_artist} - {safe_title}.lrc"
                    
                    # Use the configured lyrics directory
                    file_path = settings.LYRICS_DIR / filename
                    
                    try:
                        with open(file_path, 'w', encoding='utf-8') as f:
                            f.write(lrc_content)
                        print(f"Saved LRC file: {file_path}")
                    except Exception as save_error:
                        print(f"Error saving LRC file: {save_error}")
                
                return lrc_content
            else:
                print(f"No synced lyrics found for {title} by {artist}")
                return None
                
        except Exception as e:
            print(f"Error fetching synced lyrics for {title} by {artist}: {type(e).__name__} - {e}")
            return None

    def parse_lrc_timing(self, lrc_content: str) -> Tuple[Optional[float], Optional[float]]:
        """
        Parse LRC content to find the first and last vocal timings.

        Args:
            lrc_content (str): The LRC lyrics content.

        Returns:
            Tuple[Optional[float], Optional[float]]: (first_vocal_time, last_vocal_time) in seconds,
                                                   or (None, None) if parsing fails.
        """
        if not lrc_content:
            return None, None

        try:
            # Regular expression to match LRC timestamps [mm:ss.xx] or [mm:ss]
            time_pattern = r'\[(\d{1,2}):(\d{2})(?:\.(\d{2,3}))?\]'
            
            vocal_times = []
            
            for line in lrc_content.split('\n'):
                line = line.strip()
                if not line:
                    continue
                
                # Find timestamp matches
                matches = re.findall(time_pattern, line)
                if matches:
                    # Get the text after the timestamp
                    text_after_timestamp = re.sub(time_pattern, '', line).strip()
                    
                    # Skip empty lines, metadata, or instrumental sections
                    if (text_after_timestamp and 
                        not text_after_timestamp.startswith('[') and
                        text_after_timestamp.lower() not in ['', 'instrumental', '♪', '♫'] and
                        not self._is_metadata_line(text_after_timestamp)):
                        
                        # Convert timestamp to seconds
                        for match in matches:
                            minutes = int(match[0])
                            seconds = int(match[1])
                            centiseconds = int(match[2] or 0)
                            
                            total_seconds = minutes * 60 + seconds + centiseconds / 100
                            vocal_times.append(total_seconds)
        
            if vocal_times:
                # Sort times and return first and last
                vocal_times.sort()
                return vocal_times[0], vocal_times[-1]
            else:
                return None, None
                
        except Exception as e:
            print(f"Error parsing LRC timing: {e}")
            return None, None

    def _is_metadata_line(self, text: str) -> bool:
        """
        Check if a line contains metadata rather than actual lyrics.
        
        Args:
            text (str): The text content after timestamp
            
        Returns:
            bool: True if this is metadata, False if it's likely actual lyrics
        """
        # Common metadata patterns in LRC files
        metadata_patterns = [
            r'作词\s*[:：]\s*',      # Lyricist
            r'作曲\s*[:：]\s*',      # Composer  
            r'编曲\s*[:：]\s*',      # Arranger
            r'Lyrics\s+By\s*[–-]\s*',
            r'Composed\s+By\s*[–-]\s*',
            r'Arranged\s+By\s*[–-]\s*',
            r'Producer\s*[–-]\s*',
            r'Mixed\s+By\s*[–-]\s*',
            r'Mastered\s+By\s*[–-]\s*',
            r'Recorded\s+By\s*[–-]\s*',
            r'Backing\s+Vocals\s*[–-]\s*',
            r'Guitar\s*[–-]\s*',
            r'Art\s+Direction\s*[–-]\s*',
            r'Creative\s+Director\s*[–-]\s*',
            r'Directed\s+By\s*[–-]\s*',
            r'Graphics.*Design\s*[–-]\s*',
            r'Management\s*[–-]\s*',
            r'Photography\s+By\s*[–-]\s*',
            r'Presenter\s*[–-]\s*',
            r'Production\s+Manager\s*[–-]\s*',
            r'Phonographic\s+Copyright\s*[–-]\s*',
            r'Copyright\s*\([^)]*\)\s*[–-]\s*',
            r'Distributed\s+By\s*[–-]\s*',
        ]
        
        # Check if the text matches any metadata pattern
        for pattern in metadata_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        
        # Additional checks for common metadata indicators
        if (text.lower().startswith(('作词', '作曲', '编曲', 'lyrics by', 'composed by', 'arranged by')) or
            '–' in text or '- ' in text or
            any(keyword in text.lower() for keyword in ['producer', 'mixed by', 'mastered by', 'recorded by', 
                                                        'copyright', 'phonographic', 'distributed by'])):
            return True
        
        return False

    def calculate_intro_outro_length(self, lrc_content: str, song_duration: Optional[float] = None) -> Dict[str, Optional[float]]:
        """
        Calculate intro and outro lengths based on LRC timing.

        Args:
            lrc_content (str): The LRC lyrics content.
            song_duration (Optional[float]): Total song duration in seconds. If None, outro length cannot be calculated.

        Returns:
            Dict[str, Optional[float]]: Dictionary with 'intro_length' and 'outro_length' in seconds.
        """
        first_vocal, last_vocal = self.parse_lrc_timing(lrc_content)
        
        result = {
            'intro_length': first_vocal,  # Time until first vocal
            'outro_length': None,
            'first_vocal_time': first_vocal,
            'last_vocal_time': last_vocal
        }
        
        # Calculate outro length if we have song duration and last vocal time
        if song_duration and last_vocal:
            result['outro_length'] = max(0, song_duration - last_vocal)
        
        return result


def get_song_metadata(title: str, artist: str, song_duration: Optional[float] = None) -> Optional[Dict]:
    """
    Fetches song metadata from Spotify and lyrics from Genius, plus synced lyrics timing.

    Args:
        title (str): The title of the song.
        artist (str): The artist of the song.
        song_duration (Optional[float]): Total song duration in seconds for outro calculation.

    Returns:
        Optional[Dict]: A dictionary containing song metadata, lyrics, and timing information,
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

    print(f"Fetching synced lyrics for {title} by {artist}...")
    synced_lyrics = lyrics_fetcher.fetch_synced_lyrics(title, artist)
    
    # Calculate intro/outro lengths if synced lyrics are available
    timing_info = {}
    if synced_lyrics:
        timing_info = lyrics_fetcher.calculate_intro_outro_length(synced_lyrics, song_duration)

    return {
        "title": title,
        "artist": artist,
        "spotify_metadata": spotify_data,
        "lyrics": lyrics_data,
        "synced_lyrics": synced_lyrics,
        "timing_info": timing_info
    }