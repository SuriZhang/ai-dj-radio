# TTS Implementation Log - YYYY-MM-DD

## Feature Implemented
Text-to-Speech (TTS) generation functionality was implemented to convert text scripts into spoken audio.

## Core Component
-   **File Created**: `backend/core/tts.py`
-   **Class**: `TTSGenerator`

## Key Functionality
-   **English TTS**: Implemented using the ElevenLabs API (`generate_elevenlabs_tts` method).
-   **Chinese TTS**: Implemented using the MiniMax API (`generate_minimax_tts` method).
-   **Generic TTS Method**: A primary method `generate_tts(text, language, voice_id=None)` was created to select the appropriate TTS provider based on the language specified (`en` for ElevenLabs, `zh` for MiniMax).
-   **Configuration**: API keys (`ELEVENLABS_API_KEY`, `MINIMAX_API_KEY`) and MiniMax Group ID (`MINIMAX_GROUP_ID`) are managed via `backend/config.py` and loaded from the `.env` file.
-   **Output**: Generated audio files (MP3) are saved to the directory specified by `settings.TTS_AUDIO_DIR` (e.g., `data/tts/`).
-   **Error Handling & Logging**: Robust error handling and logging (using `tts_logger` from `backend.core.logger`) were implemented for all API interactions and file operations.

## Key Decisions Made
-   **Centralized Class**: A single `TTSGenerator` class was chosen to encapsulate all TTS logic, making it easier to manage and extend in the future.
-   **Provider Selection**: Decided to use ElevenLabs for its high-quality English voices and MiniMax for Chinese language support based on assumed project requirements or availability.
-   **Configuration Management**: Leveraged the existing `Settings` class in `backend/config.py` for managing API keys and other configurations, ensuring consistency.
-   **Unique Filenames**: Used `uuid` to generate unique filenames for saved audio files to prevent overwrites.

## Issues Encountered & Resolutions
-   **`MINIMAX_GROUP_ID` Requirement**: Initially, `MINIMAX_GROUP_ID` was not part of the configuration. It was identified as a requirement for the MiniMax API.
    -   **Resolution**: `MINIMAX_GROUP_ID` was added to the `Settings` class in `backend/config.py` and its initialization was updated in `TTSGenerator`. The `tts.py` now expects this to be available via `settings.MINIMAX_GROUP_ID`.
-   **Logging Implementation**: Ensuring consistent and secure logging (especially avoiding logging API keys) required careful implementation across different methods and error states.
    -   **Resolution**: Redacted API keys in log messages, added specific logging for API errors, request exceptions, and file I/O issues. Text snippets were added to error logs for better context.
-   **Large Diff Issues during Development**: Multiple attempts to apply large diffs for logging enhancements failed.
    -   **Resolution**: Broke down changes into smaller, more focused diffs targeting specific methods or sections of the code. Regularly read the file state before applying new diffs to ensure accuracy.

## Outcome
The `TTSGenerator` class provides a functional and robust solution for generating TTS audio in English and Chinese, with a clear path for future expansion to other languages or providers.
