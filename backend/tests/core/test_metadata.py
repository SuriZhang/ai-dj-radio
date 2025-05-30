import unittest
from unittest.mock import patch, MagicMock

# Assuming settings are accessible for mocking, or we mock them directly where used.
# from backend.config import settings # This might be tricky if settings load .env
# Instead, we'll often patch 'backend.core.metadata.settings'

from backend.core.metadata import LyricsFetcher, SpotifyMetadataFetcher, get_song_metadata
import requests # For mocking requests.exceptions.Timeout

# Mock settings directly in the module where it's accessed if needed
# For LyricsFetcher, settings.GENIUS_ACCESS_TOKEN is used.
# For SpotifyMetadataFetcher, settings.SPOTIFY_CLIENT_ID and settings.SPOTIFY_CLIENT_SECRET are used.

class TestLyricsFetcher(unittest.TestCase):

    @patch('backend.core.metadata.settings')
    @patch('backend.core.metadata.lyricsgenius.Genius')
    def test_fetch_lyrics_success(self, MockGenius, mock_settings):
        mock_settings.GENIUS_ACCESS_TOKEN = "fake_token"
        
        mock_genius_instance = MockGenius.return_value
        mock_song = MagicMock()
        mock_song.lyrics = (
            "Artist - Test Song Lyrics\n"
            "[Verse 1]\n"
            "This is the first verse.\n"
            "[Chorus]\n"
            "This is the chorus.\n"
            "Some more chorus lines\n"
            "12345 Embed\n"
            "You might also like\n"
            "Some other song"
        )
        mock_genius_instance.search_song.return_value = mock_song
        
        fetcher = LyricsFetcher()
        lyrics = fetcher.fetch_lyrics("Test Song", "Artist")
        
        expected_lyrics = (
            "This is the first verse.\n"
            "This is the chorus.\n"
            "Some more chorus lines"
        )
        self.assertEqual(lyrics, expected_lyrics)
        mock_genius_instance.search_song.assert_called_once_with("Test Song", "Artist")

    @patch('backend.core.metadata.settings')
    @patch('backend.core.metadata.lyricsgenius.Genius')
    def test_fetch_lyrics_not_found(self, MockGenius, mock_settings):
        mock_settings.GENIUS_ACCESS_TOKEN = "fake_token"
        mock_genius_instance = MockGenius.return_value
        mock_genius_instance.search_song.return_value = None
        
        fetcher = LyricsFetcher()
        lyrics = fetcher.fetch_lyrics("Unknown Song", "Unknown Artist")
        
        self.assertIsNone(lyrics)
        mock_genius_instance.search_song.assert_called_once_with("Unknown Song", "Unknown Artist")

    @patch('backend.core.metadata.settings')
    @patch('backend.core.metadata.lyricsgenius.Genius') # Also mock Genius to prevent instantiation if token is None
    def test_genius_token_not_provided(self, MockGenius, mock_settings):
        mock_settings.GENIUS_ACCESS_TOKEN = None
        
        fetcher = LyricsFetcher() # Genius should not be initialized
        self.assertIsNone(fetcher.genius)
        
        lyrics = fetcher.fetch_lyrics("Any Song", "Any Artist")
        self.assertIsNone(lyrics)
        MockGenius.assert_not_called() # Genius() constructor should not be called

    @patch('backend.core.metadata.settings')
    @patch('backend.core.metadata.lyricsgenius.Genius')
    def test_fetch_lyrics_api_timeout(self, MockGenius, mock_settings):
        mock_settings.GENIUS_ACCESS_TOKEN = "fake_token"
        mock_genius_instance = MockGenius.return_value
        mock_genius_instance.search_song.side_effect = requests.exceptions.Timeout("API timed out")
        
        fetcher = LyricsFetcher()
        lyrics = fetcher.fetch_lyrics("Test Song", "Artist")
        
        self.assertIsNone(lyrics)
        mock_genius_instance.search_song.assert_called_once_with("Test Song", "Artist")

    @patch('backend.core.metadata.settings')
    @patch('backend.core.metadata.lyricsgenius.Genius')
    def test_fetch_lyrics_other_exception(self, MockGenius, mock_settings):
        mock_settings.GENIUS_ACCESS_TOKEN = "fake_token"
        mock_genius_instance = MockGenius.return_value
        mock_genius_instance.search_song.side_effect = Exception("Some other error")
        
        fetcher = LyricsFetcher()
        lyrics = fetcher.fetch_lyrics("Test Song", "Artist")
        
        self.assertIsNone(lyrics)

# Placeholder for SpotifyMetadataFetcher tests
class TestSpotifyMetadataFetcher(unittest.TestCase):

    @patch('backend.core.metadata.settings')
    @patch('backend.core.metadata.requests.post')
    @patch('backend.core.metadata.requests.get')
    def test_process_song_success(self, mock_requests_get, mock_requests_post, mock_settings):
        mock_settings.SPOTIFY_CLIENT_ID = "fake_id"
        mock_settings.SPOTIFY_CLIENT_SECRET = "fake_secret"

        # Mock token response
        mock_token_response = MagicMock()
        mock_token_response.json.return_value = {"access_token": "fake_spotify_token"}
        mock_token_response.raise_for_status = MagicMock()
        
        # Mock search response
        mock_search_response = MagicMock()
        mock_search_response.json.return_value = {
            "tracks": {"items": [{"id": "track123", "artists": [{"id": "artist456"}]}]}
        }
        mock_search_response.raise_for_status = MagicMock()

        # Mock audio features response
        mock_features_response = MagicMock()
        mock_features_response.json.return_value = {
            "tempo": 120.0, "energy": 0.8, "danceability": 0.7, "valence": 0.6
        }
        mock_features_response.raise_for_status = MagicMock()

        # Mock artist details response (for genres)
        mock_artist_response = MagicMock()
        mock_artist_response.json.return_value = {"genres": ["pop", "rock"]}
        mock_artist_response.raise_for_status = MagicMock()
        
        # Mock track details response (needed for artist ID, though already in search for this mock)
        mock_track_response = MagicMock()
        mock_track_response.json.return_value = {"artists": [{"id": "artist456"}]} # Ensure this matches
        mock_track_response.raise_for_status = MagicMock()

        # Configure side_effect for requests.get based on URL
        def get_side_effect(url, headers, params=None):
            if "api.spotify.com/v1/search" in url:
                return mock_search_response
            elif "api.spotify.com/v1/audio-features/track123" in url:
                return mock_features_response
            elif "api.spotify.com/v1/artists/artist456" in url: # Make sure artist ID matches
                return mock_artist_response
            elif "api.spotify.com/v1/tracks/track123" in url: # Track call for artist ID
                return mock_track_response
            return MagicMock(status_code=404) # Default fallback

        mock_requests_post.return_value = mock_token_response # For _get_access_token
        mock_requests_get.side_effect = get_side_effect

        fetcher = SpotifyMetadataFetcher()
        # Manually set token because _get_access_token is complex to fully mock here if it has its own try/except
        fetcher.token = "fake_spotify_token" 
        
        metadata = fetcher.process_song("Test Song", "Test Artist")
        
        self.assertIsNotNone(metadata)
        self.assertEqual(metadata["tempo"], 120.0)
        self.assertIn("pop", metadata["genres"])
        self.assertIn("rock", metadata["genres"])
        self.assertIn("high-energy", metadata["moods"]) # Based on logic in _get_mood_tags

    @patch('backend.core.metadata.settings')
    @patch('backend.core.metadata.requests.post') # For token
    @patch('backend.core.metadata.requests.get') # For search
    def test_process_song_not_found(self, mock_requests_get, mock_requests_post, mock_settings):
        mock_settings.SPOTIFY_CLIENT_ID = "fake_id"
        mock_settings.SPOTIFY_CLIENT_SECRET = "fake_secret"

        mock_token_response = MagicMock()
        mock_token_response.json.return_value = {"access_token": "fake_spotify_token"}
        mock_token_response.raise_for_status = MagicMock()
        mock_requests_post.return_value = mock_token_response
        
        mock_search_response = MagicMock()
        mock_search_response.json.return_value = {"tracks": {"items": []}} # No items found
        mock_search_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_search_response # Only search is called

        fetcher = SpotifyMetadataFetcher()
        fetcher.token = "fake_spotify_token" # Assume token is fine
        metadata = fetcher.process_song("Unknown Song", "Unknown Artist")
        
        self.assertIsNone(metadata)

    @patch('backend.core.metadata.settings')
    @patch('backend.core.metadata.requests.post')
    @patch('backend.core.metadata.requests.get')
    def test_process_song_audio_features_fail(self, mock_requests_get, mock_requests_post, mock_settings):
        mock_settings.SPOTIFY_CLIENT_ID = "fake_id"
        mock_settings.SPOTIFY_CLIENT_SECRET = "fake_secret"

        mock_token_response = MagicMock()
        mock_token_response.json.return_value = {"access_token": "fake_spotify_token"}
        mock_requests_post.return_value = mock_token_response
        
        mock_search_response = MagicMock()
        mock_search_response.json.return_value = {
            "tracks": {"items": [{"id": "track123", "artists": [{"id": "artist456"}]}]}
        }
        
        # Simulate failure for audio features call
        mock_features_error_response = MagicMock()
        mock_features_error_response.raise_for_status.side_effect = requests.exceptions.HTTPError("API Error")

        def get_side_effect(url, headers, params=None):
            if "search" in url:
                return mock_search_response
            elif "audio-features" in url:
                return mock_features_error_response # This call will fail
            return MagicMock(status_code=404)
        
        mock_requests_get.side_effect = get_side_effect

        fetcher = SpotifyMetadataFetcher()
        fetcher.token = "fake_spotify_token"
        metadata = fetcher.process_song("Test Song", "Test Artist")
        self.assertIsNone(metadata)

    @patch('backend.core.metadata.settings')
    @patch('backend.core.metadata.requests.post')
    def test_spotify_token_acquisition_failure(self, mock_requests_post, mock_settings):
        mock_settings.SPOTIFY_CLIENT_ID = "fake_id"
        mock_settings.SPOTIFY_CLIENT_SECRET = "fake_secret"
        
        # Simulate failure during token acquisition
        mock_requests_post.side_effect = requests.exceptions.RequestException("Failed to connect to auth")
        
        fetcher = SpotifyMetadataFetcher() # Token acquisition happens in __init__
        self.assertIsNone(fetcher.token)
        
        # process_song should also fail or return None as it relies on token
        # We can assert that sub-methods that need token are not called or return None quickly
        # For this test, simply checking token is None after init is a good indicator.
        # A more thorough test would call process_song and ensure it doesn't proceed.
        metadata = fetcher.process_song("Test Song", "Test Artist")
        self.assertIsNone(metadata) # As search_song will return None if token is None


# Placeholder for get_song_metadata tests
class TestGetSongMetadata(unittest.TestCase):

    @patch('backend.core.metadata.LyricsFetcher')
    @patch('backend.core.metadata.SpotifyMetadataFetcher')
    def test_get_song_metadata_success(self, MockSpotifyFetcher, MockLyricsFetcher):
        # Setup mock instances and their return values
        mock_spotify_instance = MockSpotifyFetcher.return_value
        mock_spotify_instance.process_song.return_value = {
            "genres": ["pop"], "moods": ["happy"], "tempo": 120.0
        }
        
        mock_lyrics_instance = MockLyricsFetcher.return_value
        mock_lyrics_instance.fetch_lyrics.return_value = "La la la lyrics"
        
        result = get_song_metadata("Test Song", "Test Artist")
        
        expected_result = {
            "title": "Test Song",
            "artist": "Test Artist",
            "spotify_metadata": {"genres": ["pop"], "moods": ["happy"], "tempo": 120.0},
            "lyrics": "La la la lyrics"
        }
        self.assertEqual(result, expected_result)
        mock_spotify_instance.process_song.assert_called_once_with("Test Song", "Test Artist")
        mock_lyrics_instance.fetch_lyrics.assert_called_once_with("Test Song", "Test Artist")

    @patch('backend.core.metadata.LyricsFetcher')
    @patch('backend.core.metadata.SpotifyMetadataFetcher')
    def test_get_song_metadata_spotify_fails(self, MockSpotifyFetcher, MockLyricsFetcher):
        mock_spotify_instance = MockSpotifyFetcher.return_value
        mock_spotify_instance.process_song.return_value = None # Spotify data is critical
        
        mock_lyrics_instance = MockLyricsFetcher.return_value
        # lyrics_fetcher.fetch_lyrics might not even be called if spotify_data is None early.
        # If it is, its return value doesn't matter for this specific test case's primary assertion.
        mock_lyrics_instance.fetch_lyrics.return_value = "Some lyrics" 

        result = get_song_metadata("Test Song", "Test Artist")
        
        self.assertIsNone(result)
        mock_spotify_instance.process_song.assert_called_once_with("Test Song", "Test Artist")
        # Depending on implementation, fetch_lyrics might not be called if spotify fails first.
        # For robustness, we can check it's either not called or called.
        # In the current implementation of get_song_metadata, it IS called after process_song.
        # However, the problem states "If spotify_metadata is None ... function should return None"
        # The current code returns None *after* trying to fetch lyrics.
        # For this test, we primarily care that the final result is None.
        # The `get_song_metadata` was modified to return None *before* lyrics fetching if spotify fails.
        # So, fetch_lyrics should NOT be called.
        # Re-checking the implementation of get_song_metadata, lyrics are fetched *after* spotify.
        # And if spotify_data is None, it returns. So fetch_lyrics is NOT called.
        mock_lyrics_instance.fetch_lyrics.assert_not_called()


    @patch('backend.core.metadata.LyricsFetcher')
    @patch('backend.core.metadata.SpotifyMetadataFetcher')
    def test_get_song_metadata_lyrics_missing(self, MockSpotifyFetcher, MockLyricsFetcher):
        mock_spotify_instance = MockSpotifyFetcher.return_value
        mock_spotify_instance.process_song.return_value = {
            "genres": ["electronic"], "moods": ["energetic"], "tempo": 128.0
        }
        
        mock_lyrics_instance = MockLyricsFetcher.return_value
        mock_lyrics_instance.fetch_lyrics.return_value = None # Lyrics are not found
        
        result = get_song_metadata("Another Song", "Another Artist")
        
        expected_result = {
            "title": "Another Song",
            "artist": "Another Artist",
            "spotify_metadata": {"genres": ["electronic"], "moods": ["energetic"], "tempo": 128.0},
            "lyrics": None
        }
        self.assertEqual(result, expected_result)
        mock_spotify_instance.process_song.assert_called_once_with("Another Song", "Another Artist")
        mock_lyrics_instance.fetch_lyrics.assert_called_once_with("Another Song", "Another Artist")


if __name__ == '__main__':
    unittest.main()
