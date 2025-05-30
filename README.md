# AI DJ Radio Show Generator

An automated system that generates DJ radio shows by combining music tracks with AI-generated commentary and professional voice synthesis.

## Features

- Automated song metadata extraction and lyrics fetching.
- AI-generated DJ commentary scripts.
- **High-quality Text-to-Speech (TTS) Synthesis**:
    - Generates voiceovers for DJ scripts and other narrations.
    - Supports multiple languages and providers:
        - **English**: via ElevenLabs API.
        - **Chinese**: via MiniMax API.
- **Professional Audio Mixing**:
    - Combines DJ voiceovers (intros/outros) with music tracks.
    - Applies volume reduction ("ducking") to music under voice.
    - Implements smooth fade-in/fade-out effects for transitions.
- Optional video generation for Bilibili.

## Project Structure

```
ai-dj-radio/
├── backend/           # FastAPI backend and core logic
├── data/             # Audio and video storage
├── prompts/          # DJ script templates
├── scripts/          # Utility scripts
└── docker/           # Docker configuration
```

## Setup

1. Create a Python virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

   Key libraries include:
   - `fastapi`
   - `pydub`
   - `ffmpeg-python`
   - `lyricsgenius>=3.0.1`
   - `requests`
   - `beautifulsoup4`
   - `openai`
   - `python-dotenv`
   - `uvicorn`
   - `yt-dlp`

3. Copy `.env.example` to `.env` (if available, otherwise create it) and fill in your API keys:
```bash
cp .env.example .env
```
   Ensure the following API keys and identifiers are set in your `.env` file:
    - `OPENAI_API_KEY`: For OpenAI services (e.g., script generation).
    - `DEEPSEEK_API_KEY`: (If you plan to use DeepSeek models via an API)
    - `ELEVENLABS_API_KEY`: For ElevenLabs English TTS.
    - `MINIMAX_API_KEY`: For MiniMax Chinese TTS.
    - `MINIMAX_GROUP_ID`: Group ID for MiniMax API.
    - `SPOTIFY_CLIENT_ID`: Your Spotify App Client ID. Required for fetching song metadata.
    - `SPOTIFY_CLIENT_SECRET`: Your Spotify App Client Secret. Required for fetching song metadata.
    - `GENIUS_ACCESS_TOKEN`: Your Genius API Access Token. Required for fetching song lyrics.
    - (Refer to `backend/config.py` for a complete list of potential environment variables)

## Development

- Run the setup script to initialize the project structure:
```bash
python scripts/setup_project.py
```

## Usage

### Running a Single Track Demo

The `scripts/single_track_demo.py` script allows you to test the end-to-end processing of a single song through the AI DJ Radio system.

**Prerequisites:**
- Ensure you have completed the setup steps, including installing dependencies.
- Most importantly, ensure your `.env` file is configured with all necessary API keys (e.g., `OPENAI_API_KEY`, `ELEVENLABS_API_KEY`, `MINIMAX_API_KEY`, `MINIMAX_GROUP_ID`). The script relies on core components that require these keys.

**How to Run:**

Execute the script from the root directory of the project:

```bash
python scripts/single_track_demo.py "Song Title" "Artist Name" [OPTIONS]
```

**Example:**

```bash
python scripts/single_track_demo.py "Bohemian Rhapsody" "Queen" --intro_duration 12 --output_dir ./my_dj_mixes -v
```

**Arguments:**

*   **Required:**
    *   `title`: The title of the song (e.g., "Bohemian Rhapsody").
    *   `artist`: The artist of the song (e.g., "Queen").
*   **Optional:**
    *   `--intro_duration SECONDS`: Desired duration for the DJ intro segment in seconds (default: 10).
    *   `--output_dir DIRECTORY`: Directory where the final mixed song and script logs will be saved (default: "output_demos").
    *   `--voice_id_elevenlabs VOICE_ID`: Specific voice ID to use for ElevenLabs (English TTS).
    *   `--voice_id_minimax VOICE_ID`: Specific voice ID to use for MiniMax (Chinese TTS).
    *   `-v, --verbose`: Enable verbose logging for more detailed output from the script.

The script will download the song, generate a DJ intro, synthesize it using TTS, mix it with the song, and save the final output to the specified directory. Intermediate files (raw audio, TTS clips, etc.) will be stored in the project's `data/` subdirectories as configured in `backend/config.py`.

## License

MIT License