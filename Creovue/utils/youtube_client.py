"""YouTube Data API v3 client factory."""

from googleapiclient.discovery import build
from Creovue.utils.runtime_config import get_youtube_api_key


def get_youtube_client():
    """Return an authenticated YouTube Data API v3 client."""
    api_key = get_youtube_api_key()
    if not api_key:
        raise ValueError("CREO_API_KEY is not configured.")
    return build("youtube", "v3", developerKey=api_key)
