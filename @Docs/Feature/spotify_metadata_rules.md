# Feature Rules: Spotify Metadata Extraction

## Design Rationale:
- As per `tasks.md` (Task 8), genre, mood tags, and tempo are required metadata for songs.
- Spotify API is specified as the primary source for this information.
- The system needs to handle cases where song metadata cannot be found on Spotify.

## Implementation Details:
- A `SpotifyMetadataFetcher` class is implemented in `backend/core/metadata.py`.
- It uses the official Spotify Web API.
- Requires `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` to be configured in environment variables for API authentication (client credentials flow).
- **Input:** Song `title` (str) and `artist` (str).
- **Output:** A dictionary containing genre list, mood tag list, tempo, and other audio features (energy, danceability, valence), or `None` if the song is not found or a critical error occurs.
- **Functionality:**
  - `_get_access_token()`: Retrieves an OAuth token from Spotify.
  - `search_song(title, artist)`: Finds a song on Spotify and returns its track ID.
  - `get_audio_features(track_id)`: Fetches detailed audio features (tempo, energy, valence, danceability, etc.).
  - `get_artist_genres(artist_id)`: Fetches genres associated with a Spotify artist ID.
  - `_get_mood_tags(features)`: Derives a list of mood tags (e.g., "high-energy", "chill", "danceable", "happy", "sad", "fast", "slow") based on the numerical audio features.
  - `process_song(title, artist)`: Orchestrates the search and fetching process, returning a consolidated dictionary of metadata.
- **Error Handling:**
  - If API credentials are not configured or token acquisition fails, metadata fetching is impacted.
  - Returns `None` from `process_song` if the track is not found or essential data cannot be retrieved.
