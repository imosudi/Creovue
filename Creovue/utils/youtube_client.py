"""YouTube Data API v3 client factory."""

from googleapiclient.discovery import build
from Creovue.app_secrets import creo_api_key


def get_youtube_client():
    """Return an authenticated YouTube Data API v3 client."""
    if not creo_api_key:
        raise ValueError("CREO_API_KEY is not configured.")
    return build("youtube", "v3", developerKey=creo_api_key)
