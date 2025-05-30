from typing import Dict, List
from enum import Enum

class DJStyle(Enum):
    """Enum for different DJ personality styles"""
    CHILL = "chill"              # Relaxed, night-radio style
    PROFESSIONAL = "professional"  # Standard professional radio DJ
    ENERGETIC = "energetic"       # High-energy, enthusiastic style
    KNOWLEDGEABLE = "knowledgeable"  # Focus on music history and facts
    HUMOROUS = "humorous"        # Witty and entertaining style

class DJStyleManager:
    """Manages DJ style presets and their characteristics"""
    
    def __init__(self):
        self.styles = {
            DJStyle.CHILL: {
                "tone": "calm and soothing",
                "energy": "low",
                "focus": "song mood and atmosphere",
                "language": "gentle and reflective",
                "transitions": "smooth and natural"
            },
            DJStyle.PROFESSIONAL: {
                "tone": "professional and polished",
                "energy": "moderate",
                "focus": "song quality and artist background",
                "language": "clear and articulate",
                "transitions": "smooth and professional"
            },
            DJStyle.ENERGETIC: {
                "tone": "excited and enthusiastic",
                "energy": "high",
                "focus": "song energy and audience engagement",
                "language": "dynamic and expressive",
                "transitions": "energetic and engaging"
            },
            DJStyle.KNOWLEDGEABLE: {
                "tone": "informed and educational",
                "energy": "moderate",
                "focus": "music history and technical details",
                "language": "precise and informative",
                "transitions": "contextual and educational"
            },
            DJStyle.HUMOROUS: {
                "tone": "witty and entertaining",
                "energy": "moderate to high",
                "focus": "entertainment and engagement",
                "language": "playful and clever",
                "transitions": "fun and surprising"
            }
        }
    
    def get_style_prompt(self, style: DJStyle) -> str:
        """
        Get the style-specific prompt for the given DJ style.
        
        Args:
            style (DJStyle): The DJ style to use
            
        Returns:
            str: Style-specific prompt
        """
        style_config = self.styles[style]
        
        prompt = f"""Style Guidelines:
- Tone: {style_config['tone']}
- Energy Level: {style_config['energy']}
- Focus: {style_config['focus']}
- Language: {style_config['language']}
- Transitions: {style_config['transitions']}

Remember to:
- Maintain consistent style throughout the introduction
- Match the style to the song's mood and genre
- Keep the introduction engaging and authentic
- Ensure smooth transition into the song
"""
        return prompt
    
    def get_available_styles(self) -> List[str]:
        """Get list of available DJ styles"""
        return [style.value for style in DJStyle]

# Create a DJ_STYLES dictionary for easy access
DJ_STYLES = {
    "chill": DJStyle.CHILL,
    "professional": DJStyle.PROFESSIONAL,
    "energetic": DJStyle.ENERGETIC,
    "knowledgeable": DJStyle.KNOWLEDGEABLE,
    "humorous": DJStyle.HUMOROUS
}

# Or if you prefer the styles dictionary from DJStyleManager
# Create a default instance for easy access
_default_manager = DJStyleManager()
DJ_STYLES = _default_manager.styles

# Make sure to export everything needed
__all__ = ["DJStyle", "DJStyleManager", "DJ_STYLES"]