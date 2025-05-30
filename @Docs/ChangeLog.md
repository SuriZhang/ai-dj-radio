# Change Log

## Version 0.2.0 (2024-07-25)
### Added
- Implemented `LyricsFetcher` to retrieve song lyrics from Genius API (`lyricsgenius` library).
- Added `get_song_metadata` function in `backend.core.metadata` to consolidate Spotify metadata and lyrics.
- New dependency: `lyricsgenius>=3.0.1`.
- Documentation for Lyrics Extraction and Spotify Metadata features (`@Docs/Feature/`).
- Development log for metadata fetcher implementation (`@Docs/DevLog/`).

### Changed
- `SpotifyMetadataFetcher` was reviewed and confirmed to meet existing requirements for genre, mood, and tempo. No code changes made to the class itself.
- `README.md` updated with new dependency and required environment variables (`GENIUS_ACCESS_TOKEN`).

---
