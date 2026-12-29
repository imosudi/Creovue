"""Module: analytics.py."""
from Creovue.utils.yt_api import fetch_youtube_analytics
from Creovue.ml.predictor import generate_plot, sudden_spike


def process_channel_analytics(channel_id):
    """Fetch real channel statistics and recent video view performance."""
    full_data = fetch_youtube_analytics(channel_id, max_videos=10)
    recent_views = full_data.get("recent_views", [])

    plot_url = None
    spike = False
    if recent_views:
        plot_url = generate_plot(
            list(range(1, len(recent_views) + 1)),
            recent_views,
            title="Recent Video Views (Oldest to Newest)",
            xlabel="Recent Video #",
            ylabel="Views",
        )
        spike = sudden_spike(recent_views)

    return {
        "channel_id": full_data.get("channel_id"),
        "channel_title": full_data.get("channel_title"),
        "thumbnail": full_data.get("thumbnail"),
        "subscribers": int(full_data.get("subscriber_count", 0)),
        "views": int(full_data.get("total_views", 0)),
        "videos": int(full_data.get("video_count", 0)),
        "engagement_rate": full_data.get("engagement_rate", 0.0),
        "recent_videos": full_data.get("recent_videos", []),
        "spike_detected": spike,
        "plot_url": plot_url,
    }


def get_channel_stats(channel_id):
    """Return summary stats for a YouTube channel."""
    raw_stats = fetch_youtube_analytics(channel_id)
    return {
        "subscribers": int(raw_stats.get("subscriber_count", 0)),
        "views": int(raw_stats.get("total_views", 0)),
        "videos": int(raw_stats.get("video_count", 0)),
    }
