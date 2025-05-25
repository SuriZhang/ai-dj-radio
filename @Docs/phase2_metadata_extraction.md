# Phase 2: Song Metadata Extraction

## Overview
This phase implements the core functionality for extracting song metadata, including audio download from YouTube, lyrics fetching from Genius, and metadata extraction from Spotify.

## Components

### 1. Song Input Model (`backend/models/song.py`)
- **Purpose**: Defines the data structure for song input
- **Key Features**:
  - Pydantic model with title and artist fields
  - Input validation and type checking
  - Example data for API documentation
- **Usage Example**:
```python
song = SongInput(title="Bohemian Rhapsody", artist="Queen")
```

### 2. YouTube Downloader (`backend/core/youtube.py`)
- **Purpose**: Handles YouTube song search and audio download
- **Key Features**:
  - Song search using yt-dlp
  - Audio download in specified format/quality
  - Error handling and logging
- **Dependencies**:
  - yt-dlp
  - ffmpeg (for audio conversion)
- **Configuration**:
  - Audio format and quality from settings
  - Output directory from settings
- **Usage Example**:
```python
downloader = YouTubeDownloader()
video_id, audio_path = downloader.process_song("Bohemian Rhapsody", "Queen")
```

### 3. Lyrics Fetcher (`backend/core/lyrics.py`)
- **Purpose**: Retrieves song lyrics from Genius API
- **Key Features**:
  - Song search on Genius
  - HTML parsing of lyrics pages
  - Clean lyrics extraction and formatting
  - Error handling and API rate limiting
- **Dependencies**:
  - requests
  - beautifulsoup4
  - Genius API access token
- **Configuration**:
  - API credentials from settings
  - User agent identification
- **Usage Example**:
```python
fetcher = LyricsFetcher()
lyrics = fetcher.process_song("Bohemian Rhapsody", "Queen")
```

### 4. Spotify Metadata Fetcher (`backend/core/metadata.py`)
- **Purpose**: Retrieves song metadata from Spotify API
- **Key Features**:
  - Song search and track identification
  - Audio features extraction (tempo, energy, etc.)
  - Genre and mood tag generation
  - Automatic token management
- **Dependencies**:
  - requests
  - Spotify API credentials
- **Configuration**:
  - Client ID and Secret from settings
  - Audio feature thresholds for mood tags
- **Usage Example**:
```python
fetcher = SpotifyMetadataFetcher()
metadata = fetcher.process_song("Bohemian Rhapsody", "Queen")
# Returns: {
#     "genres": ["rock", "classic rock"],
#     "moods": ["high-energy", "danceable"],
#     "tempo": 144.0,
#     "energy": 0.85,
#     "danceability": 0.72,
#     "valence": 0.65
# }
```

## Implementation Status

### Completed
- ✅ Song input schema definition
- ✅ YouTube song search and download
- ✅ Genius API integration with HTML parsing
- ✅ Spotify metadata extraction
- ✅ Genre and mood tag generation

### In Progress
- 🔄 Error handling improvements
- 🔄 Rate limiting implementation

### Pending
- ⏳ Metadata caching system
- ⏳ Fallback to Last.fm API

## API Requirements

### Environment Variables
```env
# YouTube/FFmpeg
AUDIO_OUTPUT_FORMAT=mp3
AUDIO_QUALITY=320k

# Genius API
GENIUS_ACCESS_TOKEN=your_token_here

# Spotify API
SPOTIFY_CLIENT_ID=your_client_id_here
SPOTIFY_CLIENT_SECRET=your_client_secret_here
```

### Dependencies
```txt
yt-dlp>=2023.3.4
requests>=2.31.0
beautifulsoup4>=4.12.0
```

## Testing Notes
- YouTube downloader requires ffmpeg to be installed on the system
- Genius API requires a valid access token
- Spotify API requires valid client credentials
- Test with various song formats and languages
- Verify error handling for missing songs
- Test mood tag generation with different audio features

## Next Steps
1. Implement metadata caching system
2. Add Last.fm API as fallback
3. Add comprehensive error handling
4. Create test suite for metadata extraction
5. Add rate limiting for API calls 