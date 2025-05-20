from pydantic import BaseModel, Field
from typing import Optional

class SongInput(BaseModel):
    """
    Input model for a single song.
    
    Attributes:
        title (str): The title of the song
        artist (str): The artist/band name
    """
    title: str = Field(..., description="The title of the song")
    artist: str = Field(..., description="The artist/band name")

    class Config:
        schema_extra = {
            "example": {
                "title": "Bohemian Rhapsody",
                "artist": "Queen"
            }
        } 