# Phase 3: DJ Script Generation

## Overview
This phase implements the AI-powered DJ script generation system that creates contextual commentary for songs. The system uses different language models for English and Chinese content, with script length dynamically adjusted based on song intro duration.

## Components

### 1. Prompt Template System (`prompts/base.txt`)
- **Purpose**: Define the base structure for DJ commentary generation
- **Key Features**:
  - Placeholder variables for song metadata
  - Style and tone guidelines
  - Language-specific templates
- **Template Variables**:
  - `{title}`: Song title
  - `{artist}`: Artist name
  - `{genres}`: List of genres
  - `{moods}`: List of mood tags
  - `{tempo}`: Song tempo
  - `{intro_duration}`: Duration of song intro in seconds

### 2. Script Generator (`backend/core/script_gen.py`)
- **Purpose**: Generate DJ commentary using AI models
- **Key Features**:
  - Language detection and model selection
  - Dynamic script length based on intro duration
  - Context-aware generation using song metadata
  - Error handling and retry logic
- **Language Detection Logic**:
  - Determines DJ language based on song content and artist
  - Uses Chinese DJ if:
    - Artist is identified as Chinese (keywords: "chinese", "mandarin", "cantonese", "hong kong", "taiwan")
    - Lyrics are detected as Chinese (zh-cn or zh-tw)
  - Uses English DJ for all other cases
  - Falls back to English if detection fails
- **Dependencies**:
  - OpenAI API (English)
  - DeepSeek API (Chinese)
  - Language detection library
- **Configuration**:
  - API keys from settings
  - Model parameters
  - Style presets

### 3. DJ Style System (`backend/core/dj_styles.py`)
- **Purpose**: Manage different DJ personalities and styles
- **Key Features**:
  - Multiple DJ style presets
  - Style-specific prompt generation
  - Easy style selection and customization
- **Available Styles**:
  - Chill: Calm, night-radio style (default)
  - Professional: Standard radio DJ style
  - Energetic: High-energy, enthusiastic style
  - Knowledgeable: Focus on music history and facts
  - Humorous: Witty and entertaining style
- **Style Characteristics**:
  - Tone
  - Energy level
  - Focus areas
  - Language style
  - Transition style

### 4. Logging System (`backend/core/logger.py`)
- **Purpose**: Track script generation process and errors
- **Key Features**:
  - File and console logging
  - Different log levels (INFO, ERROR, DEBUG)
  - Structured log format
  - Automatic log file rotation
- **Log Categories**:
  - Script generation attempts
  - Model API calls
  - Error handling
  - Performance metrics

## Implementation Details

### Prompt Template Structure
```text
You are a professional radio DJ. Create an engaging introduction for the following song:

Title: {title}
Artist: {artist}
Genres: {genres}
Mood: {moods}
Tempo: {tempo} BPM

Guidelines:
- Keep the introduction under {intro_duration} seconds when spoken
- Match the mood and energy of the song
- Include interesting facts or context about the artist/song
- End smoothly before the first lyrics
- Use natural, conversational language
```

### Model Integration
1. **OpenAI (English Content)**:
   - Uses GPT-4 for English script generation
   - Handles professional, natural-sounding commentary
   - Configurable temperature and token limits

2. **DeepSeek (Chinese Content)**:
   - Uses DeepSeek API for Chinese script generation
   - Chinese-specific system prompt
   - Fallback to OpenAI if DeepSeek fails
   - 30-second timeout for API calls

3. **Model Selection**:
   - Based on detected language
   - Consistent style application across models
   - Error handling and retries for both models

### Script Generation Process
1. **Input Processing**:
   - Receive song metadata
   - Detect language of title/artist
   - Calculate intro duration

2. **Model Selection**:
   - English: OpenAI GPT-4
   - Chinese: DeepSeek
   - Fallback options if primary model fails

3. **Generation Parameters**:
   - Temperature: 0.7 (creative but coherent)
   - Max tokens: Based on intro duration
   - Stop sequences: ["[END]", "First lyrics:"]

4. **Output Format**:
```json
{
    "script": "string",
    "language": "en|zh",
    "duration": "float",
    "model_used": "string"
}
```

### Language Detection Process
1. **Artist Analysis**:
   - Checks artist name for Chinese-related keywords
   - Case-insensitive matching
   - Keywords include: "chinese", "mandarin", "cantonese", "hong kong", "taiwan"

2. **Lyrics Analysis**:
   - Uses `langdetect` library to detect language
   - Considers lyrics as Chinese if detected as zh-cn or zh-tw
   - Handles missing lyrics gracefully

3. **Decision Logic**:
   - Chinese DJ if either artist or lyrics indicate Chinese content
   - English DJ for all other cases
   - Safe fallback to English on detection errors

### Style Integration Process
1. **Style Selection**:
   - Default to Chill style (calm, night-radio)
   - Allow style override in generate_script
   - Consistent style application across all content

2. **Prompt Enhancement**:
   - Combine base prompt with style guidelines
   - Adjust tone and focus based on style
   - Maintain consistency with song mood

3. **Style Application**:
   - Apply style characteristics to generation
   - Match style to song context
   - Ensure smooth transitions

### Error Handling
1. **Exception Hierarchy**:
   - `ScriptGenerationError`: Base exception
   - `ModelError`: API and model-specific errors
   - `PromptError`: Template and formatting errors

2. **Error Recovery**:
   - Retry logic for API calls
   - Fallback to alternative models
   - Graceful degradation
   - Detailed error messages

3. **Logging Strategy**:
   - INFO: Major operations and successes
   - ERROR: Failed operations and exceptions
   - DEBUG: Detailed operation information
   - WARNING: Retry attempts and fallbacks

## Implementation Status

### Completed
- ✅ Prompt template creation
- ✅ Script generator implementation
- ✅ Language detection
- ✅ Duration calculation
- ✅ Style system implementation
- ✅ DeepSeek API integration
- ✅ Error handling
- ✅ Logging system

### In Progress
- 🔄 Performance optimization

### Pending
- ⏳ Script caching

## API Requirements

### Environment Variables
```env
# OpenAI API
OPENAI_API_KEY=your_key_here
OPENAI_MODEL=gpt-4

# DeepSeek API
DEEPSEEK_API_KEY=your_key_here
DEEPSEEK_MODEL=deepseek-chat

# Generation Settings
DEFAULT_TEMPERATURE=0.7
MAX_RETRIES=3

# Logging
LOG_LEVEL=INFO
LOG_DIR=logs
```

### Dependencies
```txt
openai>=1.0.0
langdetect>=1.0.9
requests>=2.31.0
```

## Testing Notes
- Test with songs in different languages
- Verify script length matches intro duration
- Check natural transitions to song
- Validate error handling
- Test with various genres and moods
- Verify DeepSeek API integration
- Test fallback to OpenAI
- Check timeout handling
- Verify logging output
- Test error recovery

## Next Steps
1. Implement script caching
2. Optimize performance
3. Add comprehensive tests 