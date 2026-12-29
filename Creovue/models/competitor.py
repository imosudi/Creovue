"""Competitor channel comparison backed by YouTube Data API v3."""

from Creovue.models.analytics import process_channel_analytics


def compare_channels(channel_a_id, channel_b_id):
    """Fetch and compare real public metrics for two YouTube channels."""
    if not channel_a_id or not channel_b_id:
        raise ValueError("Both Channel IDs are required for comparison.")
    a = process_channel_analytics(channel_a_id.strip())
    b = process_channel_analytics(channel_b_id.strip())
    return {"channel_a": a, "channel_b": b}
