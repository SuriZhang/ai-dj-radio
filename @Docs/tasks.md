# MVP Build Plan: AI DJ Radio Show Generator

## Phase 1: Project Setup

### 1. Initialize Project Repo
- Create project directory in a secure manner, avoid leaking any API keys and potential issues when product goes live on public
- Set up `backend/`, `data/`, `scripts/`, `prompts/` folders

### 2. Create Python Virtual Environment
- Create virtual environment using `venv`
- Add `requirements.txt` with `fastapi`, `pydub`, `ffmpeg-python`

### 3. Add `.env` and `config.py`
- Define environment variables for API keys and defaults
- Create a `config.py` that reads from `.env`

---

## Phase 2: Song Metadata Extraction

### 4. Create Input Schema
- Define Pydantic model for a single song: `title`, `artist`

### 5. Search for Song on YouTube
- Use `yt-dlp` to search for a song and get video ID
- Output: video URL or ID

### 6. Download Song Audio
- Use `yt-dlp` to download audio as `.mp3` to `data/raw/`
- Validate audio file saved

### 7. Fetch Lyrics from Genius
- Use Genius API or scrape to get lyrics for song title + artist
- Save lyrics as string

### 8. Fetch Genre and Mood Tags
- Use Spotify API or Last.fm to get genre, mood, and tempo
- Output metadata object

---

## Phase 3: DJ Script Generation

### 9. Create Prompt Template
- Create base prompt with placeholders for title, artist, mood, genre
- Save to `prompts/base.txt`

### 10. Generate DJ Script
- Use OpenAI for English and  DeepSeek for Chinese to generate intro script using filled prompt. The length of the script is dependent on the length of the next song's intro, ideally the DJ speaks until the first word is sang.
- Output: text of DJ commentary

---

## Phase 4: Text-to-Speech

### 11. Generate English TTS with ElevenLabs
- Convert script to voice using ElevenLabs TTS API
- Save audio to `data/tts/`

### 12. Generate Chinese TTS with MiniMax
- If input is Chinese, use MiniMax TTS API instead
- Save audio to `data/tts/`

---

## Phase 5: Audio Mixing

### 13. Load Music + DJ Audio
- Use `pydub` to load song and DJ voice files

### 14. Overlay DJ Voice at Intro
- Trim first 10 seconds of music, lower volume
- Overlay DJ voice, export to `data/mixed/`

### 15. (Optional) Add Outro Commentary
- Repeat step 14 at song end if outro script exists

---

## Phase 6: Output + Demo

### 16. Stitch Song + Commentary to Full Show
- Combine intro, main song, outro if needed
- Export final `.mp3`

### 17. Create a CLI Script for One Song
- Build `scripts/single_track_demo.py` that runs end-to-end
- Input: JSON or TXT with one song (title, artist)

### 18. Test End-to-End Pipeline on One Song
- Verify: audio downloads, script generates, TTS works, output sounds right

---

## Phase 7: Video (Optional for Bilibili)

### 19. Generate Visual from Audio
- Use `moviepy` to combine waveform + song metadata into video
- Output: `.mp4` in `data/video/`

### 20. Add Title Card and Watermark
- Overlay text with song + DJ info
- Save new version

---

## Phase 8: Task Automation (Optional)

### 21. Add Celery + Redis for Async Tasks
- Configure basic Celery task queue for processing audio

### 22. Wrap Pipeline in FastAPI Endpoint
- POST `/generate` accepts a song input, triggers background job
- GET `/status/{id}` returns progress
