# Technical Debt Tracker

## Metadata Fetching (2024-07-25)
- **API Key Management**: The system currently relies on environment variables for `GENIUS_ACCESS_TOKEN`, `SPOTIFY_CLIENT_ID`, and `SPOTIFY_CLIENT_SECRET`. Robust error handling for invalid or missing keys at runtime could be improved (e.g., more informative messages, graceful degradation of service).
- **Lyric Fetching Fallbacks**: `LyricsFetcher` currently only uses Genius. Could be enhanced with fallback strategies (e.g., other lyric providers, local cache) if Genius fails or lyrics are unavailable.
- **Spotify Rate Limiting**: Current `SpotifyMetadataFetcher` does basic error handling but doesn't explicitly manage Spotify API rate limits. For high-volume use, this might need to be addressed.
- **Configuration Validation**: Consider adding more explicit configuration validation at startup (e.g., using Pydantic for settings) to catch missing API keys or misconfigurations early.
- **Caching**: Implement caching for Spotify and Genius API responses to reduce redundant calls and improve performance, especially for frequently requested songs. This would also help mitigate rate limiting issues.
