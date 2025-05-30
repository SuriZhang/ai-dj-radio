# Development Log - 2024-07-25: Metadata Fetchers

## Progress:
- Implemented `LyricsFetcher` class in `backend/core/metadata.py` to fetch song lyrics using the `lyricsgenius` library which interfaces with the Genius API.
  - The fetcher includes sanitization of input (title, artist) and cleaning of fetched lyrics (removing headers, embed tags, etc.).
  - Handles cases where lyrics are not found or API errors occur.
  - Added `lyricsgenius>=3.0.1` to `requirements.txt`.
- Reviewed existing `SpotifyMetadataFetcher` in `backend/core/metadata.py`.
  - Confirmed it already meets requirements for fetching genre, mood tags, and tempo from Spotify API (Task 8 of `tasks.md`). No modifications were needed for its core fetching logic.
- Implemented a new top-level function `get_song_metadata(title: str, artist: str)` in `backend/core/metadata.py`.
  - This function orchestrates calls to both `SpotifyMetadataFetcher.process_song()` and `LyricsFetcher.fetch_lyrics()`.
  - It combines the gathered information (Spotify metadata and lyrics) into a single dictionary.
  - Returns `None` if essential Spotify metadata cannot be fetched.

## Issues:
- The `LyricsFetcher` relies on `settings.GENIUS_ACCESS_TOKEN`. This token needs to be configured in the environment for lyrics fetching to work.
- The `SpotifyMetadataFetcher` relies on `settings.SPOTIFY_CLIENT_ID` and `settings.SPOTIFY_CLIENT_SECRET`. These also need to be configured.

## Solutions/Decisions:
- Used `lyricsgenius` library for robust access to Genius.
- Decided that core Spotify metadata is essential, so `get_song_metadata` returns `None` if it's missing. Lyrics are optional.
