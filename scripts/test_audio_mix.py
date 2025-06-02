import sys
from pathlib import Path

# Add the project root to the Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from backend.core.audio_mix import AudioMixer

def test_mixing():
    # Initialize the mixer
    mixer = AudioMixer()
    
    # Define your test files (update these paths to your actual files)
    music_path = Path("data/raw/周杰伦-夜曲.mp3")
    intro_voice_path = Path("data/tts/minimax_20250602_220352_7fc4a1f4ec.mp3")
    
    # Test different parameter combinations
    test_cases = [
        # {
        #     "name": "Quick intro",
        #     "params": {
        #         "intro_duration_ms": 5000,
        #         "music_fade_in_duration_ms": 2000,
        #         "music_start_delay_ms": 0,
        #         "intro_music_volume_reduction": 0.3,
        #         "target_music_lufs": -32.0
        #     }
        # },
        # {
        #     "name": "Delayed music start",
        #     "params": {
        #         "intro_duration_ms": 8000,
        #         "music_fade_in_duration_ms": 3000,
        #         "music_start_delay_ms": 3000,
        #         "intro_music_volume_reduction": 0.2,
        #         "target_music_lufs": -34.5
        #     }
        # },
        {
            "name": "short fade-in",
            "params": {
                "intro_duration_ms": 12000,
                "music_fade_in_duration_ms": 0,
                "music_start_delay_ms": 1000,
                "intro_music_volume_reduction": 0.1,
                "target_music_intro_lufs": -34.5,
                "target_remaining_music_lufs": -20.0,
                "fade_in_start_offset_ms": 5000
            }
        }
    ]
    
    for test_case in test_cases:
        print(f"\n--- Testing: {test_case['name']} ---")
        print(f"Parameters: {test_case['params']}")
        
        output_path = mixer.mix_song_with_dj(
            music_path=music_path,
            intro_voice_path=intro_voice_path,
            **test_case['params']
        )
        
        if output_path:
            print(f"✅ Success! Output saved to: {output_path}")
        else:
            print("❌ Failed to create mix")

if __name__ == "__main__":
    test_mixing()