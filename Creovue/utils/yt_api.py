"""Module: yt_api.py."""
import logging
import requests
from Creovue.app_secrets import creo_base_url
from Creovue.utils.runtime_config import get_youtube_api_key

logger = logging.getLogger(__name__)


def fetch_youtube_analytics(channel_id, max_videos=10):
    """
    Fetch real public channel statistics and recent video performance
    from the YouTube Data API v3.
    """
    api_key = get_youtube_api_key()
    if not api_key:
        raise ValueError("CREO_API_KEY is not configured.")
    if not channel_id:
        raise ValueError("No YouTube channel ID provided.")

    base_url = creo_base_url or "https://www.googleapis.com/youtube/v3"
    url = f"{base_url}/channels"
    params = {
        "part": "snippet,statistics,contentDetails",
        "id": channel_id,
        "key": api_key,
    }

    response = requests.get(url, params=params, timeout=15)
    data = response.json()

    if response.status_code != 200:
        msg = data.get("error", {}).get("message", "Unknown API error")
        raise RuntimeError(f"YouTube API Error ({response.status_code}): {msg}")

    items = data.get("items", [])
    if not items:
        raise ValueError(f"No channel found for ID '{channel_id}'.")

    channel = items[0]
    snippet = channel.get("snippet", {})
    stats = channel.get("statistics", {})
    uploads_playlist = (
        channel.get("contentDetails", {})
        .get("relatedPlaylists", {})
        .get("uploads")
    )

    total_views = int(stats.get("viewCount", 0))
    subscriber_count = int(stats.get("subscriberCount", 0))
    video_count = int(stats.get("videoCount", 0))

    recent_videos = []
    if uploads_playlist:
        try:
            pl_resp = requests.get(
                f"{base_url}/playlistItems",
                params={
                    "part": "contentDetails",
                    "playlistId": uploads_playlist,
                    "maxResults": max_videos,
                    "key": api_key,
                },
                timeout=15,
            )
            if pl_resp.status_code == 200:
                video_ids = [
                    it["contentDetails"]["videoId"]
                    for it in pl_resp.json().get("items", [])
                    if it.get("contentDetails", {}).get("videoId")
                ]
                if video_ids:
                    v_resp = requests.get(
                        f"{base_url}/videos",
                        params={
                            "part": "snippet,statistics",
                            "id": ",".join(video_ids),
                            "key": api_key,
                        },
                        timeout=15,
                    )
                    if v_resp.status_code == 200:
                        for v in v_resp.json().get("items", []):
                            v_stats = v.get("statistics", {})
                            recent_videos.append(
                                {
                                    "id": v.get("id"),
                                    "title": v.get("snippet", {}).get("title", "Untitled"),
                                    "published_at": v.get("snippet", {}).get("publishedAt", "")[:10],
                                    "views": int(v_stats.get("viewCount", 0)),
                                    "likes": int(v_stats.get("likeCount", 0)),
                                    "comments": int(v_stats.get("commentCount", 0)),
                                }
                            )
        except Exception as exc:
            logger.warning("Failed to fetch recent videos for %s: %s", channel_id, exc)

    recent_views = [v["views"] for v in reversed(recent_videos)]
    recent_labels = [v["title"][:24] + ("..." if len(v["title"]) > 24 else "") for v in reversed(recent_videos)]

    total_recent_engagement = sum(v["likes"] + v["comments"] for v in recent_videos)
    total_recent_views = sum(v["views"] for v in recent_videos)
    engagement_rate = (
        round((total_recent_engagement / total_recent_views) * 100, 2)
        if total_recent_views > 0
        else 0.0
    )

    return {
        "channel_id": channel_id,
        "channel_title": snippet.get("title", channel_id),
        "thumbnail": snippet.get("thumbnails", {}).get("default", {}).get("url", ""),
        "total_views": total_views,
        "subscriber_count": subscriber_count,
        "video_count": video_count,
        "engagement_rate": engagement_rate,
        "recent_videos": recent_videos,
        "recent_views": recent_views,
        "recent_labels": recent_labels,
    }


def validate_api_key():
    """Validate whether the configured YouTube Data API key is accepted."""
    api_key = get_youtube_api_key()
    if not api_key:
        return False
    base_url = creo_base_url or "https://www.googleapis.com/youtube/v3"
    test_url = f"{base_url}/videos"
    params = {
        "part": "snippet",
        "chart": "mostPopular",
        "maxResults": 1,
        "key": api_key,
    }
    response = requests.get(test_url, params=params, timeout=10)
    return response.status_code == 200
