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

3. Copy `.env.example` to `.env` and fill in your API keys:
```bash
cp .env.example .env
```
   Ensure the following API keys and identifiers are set in your `.env` file:
    - `OPENAI_API_KEY`: For OpenAI services (e.g., script generation).
    - `ELEVENLABS_API_KEY`: For ElevenLabs English TTS.
    - `MINIMAX_API_KEY`: For MiniMax Chinese TTS.
    - `MINIMAX_GROUP_ID`: Group ID for MiniMax API.
    - `SPOTIFY_CLIENT_ID`: For Spotify integration (if used).
    - `SPOTIFY_CLIENT_SECRET`: For Spotify integration (if used).
    - `GENIUS_ACCESS_TOKEN`: For Genius lyrics fetching (if used).

## Development

- Run the setup script to initialize the project structure:
```bash
python scripts/setup_project.py
```

## License

MIT License 