ai-dj-radio/
├── backend/
│   ├── api/                    # FastAPI endpoints
│   ├── core/                   # Core logic and services
│   │   ├── pipeline.py         # Main generation pipeline
│   │   ├── metadata.py         # Fetch song metadata, lyrics, mood
│   │   ├── script_gen.py       # Prompt + generate DJ script
│   │   ├── tts.py              # TTS synthesis and voice selection
│   │   ├── audio_mix.py        # Combine DJ speech and music
│   │   └── video_gen.py        # Optional: generate Bilibili-ready video
│   ├── models/                 # Pydantic models and response schemas
│   ├── tasks/                  # Celery background tasks
│   ├── utils/                  # Utilities (e.g., ffmpeg wrappers, time sync)
│   ├── config.py               # Environment and API keys config
│   └── main.py                 # FastAPI entrypoint
│
├── data/
│   ├── raw/                    # Downloaded raw music/audio files
│   ├── tts/                    # Synthesized speech files
│   ├── mixed/                  # Final audio mixes
│   ├── video/                  # Optional: final video files
│   └── cache.json              # Local metadata/song info cache
│
├── prompts/
│   ├── base.txt                # Generic DJ prompt template
│   ├── late_night.txt          # Theme-specific DJ persona prompt
│   └── high_energy.txt         # Another DJ mood/personality
│
├── frontend/                   # Optional: web interface (Next.js, Tauri, etc.)
│   └── ...                     # UI for playlist input, settings, playback
│
├── docker/
│   ├── Dockerfile.backend      # Dockerfile for backend
│   └── docker-compose.yml      # All services: FastAPI, Redis, etc.
│
├── scripts/
│   ├── single_track_demo.py    # CLI script to test 1-song end-to-end flow
│   └── bulk_generate.py        # CLI batch processing script
│
├── requirements.txt
├── README.md
└── .env.example                # API keys template

# Component Breakdown

## backend/core/
Main logic for the full DJ radio show generation process.

- **pipeline.py**: High-level orchestration of the end-to-end pipeline for a playlist.
- **metadata.py**: Handles music search, audio download, and metadata enrichment (e.g., genre, lyrics, mood tags) from Spotify, YouTube, Apple Music, etc.
- **script_gen.py**: Generates DJ commentary scripts using OpenAI or DeepSeek APIs based on metadata and selected style prompt.
- **tts.py**: Converts DJ scripts to speech using ElevenLabs (English), Azure TTS, or MiniMax (Chinese).
- **audio_mix.py**: Mixes DJ speech with music intros and outros using `pydub` or `ffmpeg`; handles timing, volume control, and fade effects.
- **video_gen.py**: (Optional) Generates visuals for the audio using `moviepy` or waveform overlays for Bilibili upload.

## backend/tasks/
Celery task queue definitions for running heavy or asynchronous jobs such as TTS generation and audio/video rendering.

## backend/utils/
Helper functions and wrappers used across services:
- `ffmpeg` wrapper functions
- beat detection and tempo estimation (`librosa`)
- audio segment alignment and volume adjustment tools

## backend/models/
Pydantic data models for:
- Input playlist schema
- Metadata representation
- DJ script format
- TTS task results
- Audio/video job output

## backend/api/
FastAPI endpoints for:
- Submitting a playlist for processing
- Querying job status
- Retrieving final audio/video results

## data/
Local storage for temporary or final artifacts:
- `raw/`: Raw audio tracks from YouTube/Spotify
- `tts/`: Generated DJ voice audio files
- `mixed/`: Final mixed audio tracks
- `video/`: Final exported video tracks
- `cache.json`: Local metadata cache to reduce redundant API calls

## prompts/
Prompt templates for different DJ personalities or moods:
- `base.txt`: Generic DJ prompt
- `late_night.txt`: Slow, introspective tone
- `high_energy.txt`: Upbeat, fast-talking radio style

## frontend/
(Optional) Web or desktop frontend to allow playlist upload, preview generated scripts/audio, and download the final radio show.

## scripts/
Standalone CLI tools for development and batch processing:
- `single_track_demo.py`: Processes one song end-to-end from input to final mix
- `bulk_generate.py`: Processes full playlists in batch mode

## docker/
Docker configuration for local development or deployment:
- `Dockerfile.backend`: Backend image
- `docker-compose.yml`: Runs FastAPI, Celery worker, Redis, and optionally the frontend
