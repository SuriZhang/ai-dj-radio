# Feature Rules: Lyrics Extraction

## Design Rationale:
- As per `tasks.md` (Task 7), lyrics are a required piece of metadata for songs.
- Genius.com is specified as the primary source for lyrics.
- The system needs to be resilient to missing lyrics or errors during fetching.

## Implementation Details:
- A `LyricsFetcher` class is implemented in `backend/core/metadata.py`.
- It uses the `lyricsgenius` Python library, which acts as a wrapper for the Genius API.
- Requires a `GENIUS_ACCESS_TOKEN` to be configured in the environment variables (via `backend/config.py` and `.env` file).
- **Input:** Song `title` (str) and `artist` (str).
- **Output:** Lyrics as a single string, or `None` if not found or an error occurs.
- **Processing:**
  - Input `title` and `artist` strings are sanitized (e.g., removing content in parentheses) to improve search accuracy on Genius.
  - Fetched lyrics undergo cleaning to remove:
    - Song metadata lines (e.g., "Artist - Title Lyrics").
    - Section headers (e.g., "[Chorus]", "[Verse]").
    - "Embed" tags and associated numeric strings.
    - Lines containing only numbers.
    - "You might also like" promotional text.
    - Any remaining text within square brackets.
  - Empty lines are removed from the final output.
- **Error Handling:**
  - If `GENIUS_ACCESS_TOKEN` is not provided, the fetcher is disabled.
  - Timeouts and retries are configured for API calls.
  - Returns `None` and logs an error message if lyrics are not found or if any exception occurs during fetching.
