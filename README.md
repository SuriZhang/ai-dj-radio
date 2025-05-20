# AI DJ Radio Show Generator

An automated system that generates DJ radio shows by combining music tracks with AI-generated commentary and professional voice synthesis.

## Features

- Automated song metadata extraction and lyrics fetching
- AI-generated DJ commentary scripts
- High-quality text-to-speech synthesis
- Professional audio mixing of music and voice
- Optional video generation for Bilibili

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

## Development

- Run the setup script to initialize the project structure:
```bash
python scripts/setup_project.py
```

## License

MIT License 