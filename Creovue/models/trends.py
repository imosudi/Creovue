"""Real-time YouTube trends analysis backed by YouTube Data API v3."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import functools
import logging
import re
from time import time

import pycountry
import requests

from Creovue.app_secrets import creo_base_url
from Creovue.utils.runtime_config import get_youtube_api_key
from Creovue.utils.youtube_client import get_youtube_client

logger = logging.getLogger("trends")

CACHE_DURATION = 3600  # 1 hour
_trend_cache = {}
_cache_timestamps = {}


def cached(expiry_seconds=CACHE_DURATION):
    """Decorator for in-memory caching of API results."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            cache_key = f"{func.__name__}:{args}:{sorted(kwargs.items())}"
            current_time = time()
            if (
                cache_key in _trend_cache
                and current_time - _cache_timestamps.get(cache_key, 0) < expiry_seconds
            ):
                logger.info("Using cached data for %s", func.__name__)
                return _trend_cache[cache_key]
            result = func(*args, **kwargs)
            _trend_cache[cache_key] = result
            _cache_timestamps[cache_key] = current_time
            return result

        return wrapper

    return decorator


def handle_api_error(func):
    """Decorator to log API errors and return honest empty defaults."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as exc:
            logger.error("API error in %s: %s", func.__name__, exc)
            if func.__name__ == "get_top_channels":
                return [], None
            if "chart" in func.__name__:
                return {"labels": [], "datasets": []}
            return []

    return wrapper


def get_cache_stats():
    """Return summary of in-memory trend cache entries."""
    return {
        "entries": len(_trend_cache),
        "keys": list(_trend_cache.keys()),
    }


def clear_trend_cache():
    """Clear all cached trend data."""
    _trend_cache.clear()
    _cache_timestamps.clear()
    logger.info("Trend cache cleared")
    return True


def format_number(num):
    """Format large numbers with K/M/B suffix."""
    if num >= 1_000_000_000:
        return f"{num / 1_000_000_000:.1f}B"
    if num >= 1_000_000:
        return f"{num / 1_000_000:.1f}M"
    if num >= 1_000:
        return f"{num / 1_000:.1f}K"
    return str(num)


def extract_keywords_from_title(title):
    """Extract meaningful keywords from a video title."""
    cleaned = re.sub(r"[^\w\s]", " ", title.lower())
    common_words = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "with", "by", "of", "from", "as", "is", "are", "was", "were", "be",
        "this", "that", "it", "what", "when", "where", "how", "why", "who",
        "video", "new", "top", "best", "vs", "you", "your", "i", "we", "they",
    }
    return [w for w in cleaned.split() if w not in common_words and len(w) > 2]


def get_channel_category(keywords_str):
    """Determine channel category from channel branding keywords."""
    if not keywords_str:
        return "General"
    keywords = keywords_str.lower().split(",")
    categories = {
        "Gaming": ["gaming", "games", "gamer", "gameplay", "playthrough", "minecraft", "fortnite"],
        "Technology": ["tech", "technology", "coding", "programming", "computers", "software", "hardware"],
        "Entertainment": ["vlog", "comedy", "funny", "entertainment", "reaction", "challenge"],
        "Music": ["music", "song", "singer", "band", "rap", "hip hop", "rock"],
        "Education": ["learn", "education", "tutorial", "how to", "course", "lesson"],
        "Lifestyle": ["lifestyle", "fashion", "beauty", "makeup", "fitness", "health"],
    }
    category_scores = Counter()
    for category, terms in categories.items():
        for term in terms:
            if any(term in kw for kw in keywords):
                category_scores[category] += 1
    if category_scores:
        return category_scores.most_common(1)[0][0]
    return "General"


def get_all_regions():
    """Return ISO 3166-1 alpha-2 regions with display names."""
    custom_names = {
        "GB": "United Kingdom",
        "US": "United States",
        "KR": "South Korea",
        "KP": "North Korea",
        "TW": "Taiwan",
        "MK": "North Macedonia",
    }
    regions = []
    for country in pycountry.countries:
        code = country.alpha_2
        regions.append({"code": code, "name": custom_names.get(code, country.name)})
    return sorted(regions, key=lambda r: r["name"])


def get_trending_regions():
    """Return common YouTube trending regions."""
    return [
        {"code": "GB", "name": "United Kingdom"},
        {"code": "US", "name": "United States"},
        {"code": "CA", "name": "Canada"},
        {"code": "AU", "name": "Australia"},
        {"code": "DE", "name": "Germany"},
        {"code": "FR", "name": "France"},
        {"code": "JP", "name": "Japan"},
        {"code": "IN", "name": "India"},
        {"code": "BR", "name": "Brazil"},
        {"code": "KR", "name": "South Korea"},
    ]


def get_default_region(req=None, user_region=None):
    """
    Derive default region from query param, user preference, proxy geo headers,
    or Accept-Language header instead of server IP geolocation. Falls back to 'US'.
    """
    if req is not None:
        param_region = req.args.get("region")
        if param_region and len(param_region) == 2 and param_region.isalpha():
            return param_region.upper()

    if user_region and len(user_region) == 2 and user_region.isalpha():
        return user_region.upper()

    if req is not None:
        for hdr in ("X-Appengine-Country", "CF-IPCountry", "X-Country-Code"):
            val = (req.headers.get(hdr) or "").strip().upper()
            if len(val) == 2 and val.isalpha() and val not in ("XX", "T1"):
                return val

        accept_lang = req.headers.get("Accept-Language", "")
        for part in accept_lang.split(","):
            tag = part.split(";")[0].strip()
            if "-" in tag:
                country = tag.split("-")[-1]
                if len(country) == 2 and country.isalpha():
                    return country.upper()

    return "US"


@cached(expiry_seconds=86400)
@handle_api_error
def get_available_categories(api_key=None, region_code="US"):
    """Retrieve assignable YouTube video categories from YouTube Data API v3."""
    key = api_key or get_youtube_api_key()
    if not key:
        return []
    base_url = creo_base_url or "https://www.googleapis.com/youtube/v3"
    url = f"{base_url}/videoCategories"
    params = {"part": "snippet", "regionCode": region_code, "key": key}

    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()
    data = response.json()

    if "error" in data:
        raise RuntimeError(f"YouTube API Error: {data['error'].get('message', '')}")

    categories = []
    for item in data.get("items", []):
        if item.get("snippet", {}).get("assignable"):
            categories.append(
                {"id": item["id"], "title": item["snippet"]["title"]}
            )
    return sorted(categories, key=lambda c: c["title"])


@cached(expiry_seconds=1800)
@handle_api_error
def fetch_trending_keywords(region="US", category_id=None, max_results=50):
    """
    Extract trending keywords from YouTube mostPopular videos (titles & tags),
    weighted by frequency and view counts.
    """
    youtube = get_youtube_client()
    params = {
        "part": "snippet,statistics",
        "chart": "mostPopular",
        "regionCode": region,
        "maxResults": max_results,
    }
    if category_id:
        params["videoCategoryId"] = category_id

    response = youtube.videos().list(**params).execute()
    keyword_stats = defaultdict(lambda: {"count": 0, "views": 0})

    for item in response.get("items", []):
        title = item["snippet"]["title"]
        tags = item["snippet"].get("tags", [])
        view_count = int(item.get("statistics", {}).get("viewCount", 0))
        title_keywords = extract_keywords_from_title(title)

        for keyword in set(title_keywords + tags):
            kw = keyword.lower().strip()
            if len(kw) > 2:
                keyword_stats[kw]["count"] += 1
                keyword_stats[kw]["views"] += view_count

    result = []
    for keyword, data in keyword_stats.items():
        if data["count"] > 1:
            avg_views = data["views"] / data["count"]
            result.append(
                {
                    "name": keyword,
                    "volume": data["count"] * 100,
                    "avg_views": int(avg_views),
                    "videos_count": data["count"],
                    "trend_score": int((data["count"] * avg_views) / 10000),
                }
            )

    result.sort(key=lambda x: x["trend_score"], reverse=True)
    return result[:max_results]


@cached(expiry_seconds=3600)
@handle_api_error
def fetch_top_channels(region="GB", category_id=None, max_results=10):
    """Fetch top channels from trending videos with batched channel statistics."""
    youtube = get_youtube_client()
    params = {
        "part": "snippet",
        "chart": "mostPopular",
        "regionCode": region,
        "maxResults": 50,
    }
    if category_id:
        params["videoCategoryId"] = category_id

    response = youtube.videos().list(**params).execute()

    channel_counts = Counter()
    channel_videos = defaultdict(list)
    for item in response.get("items", []):
        cid = item["snippet"]["channelId"]
        channel_counts[cid] += 1
        channel_videos[cid].append(item["id"])

    top_channel_ids = [cid for cid, _ in channel_counts.most_common(max_results)]
    channels_data = []

    for i in range(0, len(top_channel_ids), 50):
        batch_ids = top_channel_ids[i : i + 50]
        channels_response = (
            youtube.channels()
            .list(part="snippet,statistics,brandingSettings", id=",".join(batch_ids))
            .execute()
        )
        for info in channels_response.get("items", []):
            cid = info["id"]
            stats = info.get("statistics", {})
            branding = info.get("brandingSettings", {}).get("channel", {})
            subs = int(stats.get("subscriberCount", 0))
            views = int(stats.get("viewCount", 0))
            avatar = info["snippet"].get("thumbnails", {}).get("default", {}).get("url", "")
            channels_data.append(
                {
                    "id": cid,
                    "name": info["snippet"]["title"],
                    "description": branding.get("description", ""),
                    "thumbnail": avatar,
                    "avatar_url": avatar,
                    "subscribers": format_number(subs),
                    "subscribers_raw": subs,
                    "views": format_number(views),
                    "video_count": stats.get("videoCount", 0),
                    "country": info["snippet"].get("country", ""),
                    "trending_videos": len(channel_videos[cid]),
                    "category": get_channel_category(branding.get("keywords", "")),
                }
            )

    channels_data.sort(
        key=lambda x: (x["trending_videos"], x["subscribers_raw"]), reverse=True
    )
    return channels_data[:max_results]


@cached(expiry_seconds=86400)
@handle_api_error
def get_top_channels(region="US"):
    """Return (top_channels, utc_timestamp) for the given region."""
    channels = fetch_top_channels(region=region, max_results=10)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return channels, timestamp


@cached(expiry_seconds=86400)
@handle_api_error
def get_category_distribution(region="US"):
    """Get distribution of video categories in trending content for a region."""
    youtube = get_youtube_client()
    categories_response = (
        youtube.videoCategories().list(part="snippet", regionCode=region).execute()
    )
    category_names = {
        item["id"]: item["snippet"]["title"]
        for item in categories_response.get("items", [])
    }

    videos_response = (
        youtube.videos()
        .list(part="snippet", chart="mostPopular", regionCode=region, maxResults=50)
        .execute()
    )
    category_counts = Counter()
    for item in videos_response.get("items", []):
        cat_id = item["snippet"]["categoryId"]
        category_counts[cat_id] += 1

    total = sum(category_counts.values())
    if total == 0:
        return []

    results = []
    for cat_id, count in category_counts.most_common():
        if cat_id in category_names:
            results.append(
                {
                    "name": category_names[cat_id],
                    "count": count,
                    "percentage": round(count * 100 / total, 1),
                }
            )
    return results


def generate_trend_api_url(base_url, region="GB", category=None, keyword=None):
    """Generate API URL with optional parameters."""
    url = f"{base_url}/api/trend_data?region={region}"
    if category:
        url += f"&category={category}"
    if keyword:
        url += f"&keyword={keyword}"
    return url


def save_daily_trend_snapshot(region, keywords, categories, channels):
    """Persist a daily regional trend snapshot to Firestore for trend history."""
    if not keywords and not categories and not channels:
        return False
    try:
        from Creovue.utils.auth import get_firestore_client

        db = get_firestore_client()
        if db is None:
            return False
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        doc_id = f"{region.upper()}_{today}"
        db.collection("trend_snapshots").document(doc_id).set(
            {
                "region": region.upper(),
                "date": today,
                "keywords": keywords[:15],
                "categories": categories[:10],
                "channels": [
                    {
                        "name": c.get("name", ""),
                        "subscribers": c.get("subscribers", ""),
                        "category": c.get("category", ""),
                    }
                    for c in channels[:10]
                ],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
            merge=True,
        )
        return True
    except Exception as exc:
        logger.warning("Could not save daily trend snapshot for %s: %s", region, exc)
        return False


def get_recent_trend_snapshots(region, limit=7):
    """Fetch recent daily trend snapshots for a region from Firestore."""
    try:
        from Creovue.utils.auth import get_firestore_client

        db = get_firestore_client()
        if db is None:
            return []
        docs = (
            db.collection("trend_snapshots")
            .where("region", "==", region.upper())
            .limit(limit)
            .stream()
        )
        items = [d.to_dict() for d in docs if d.exists]
        items.sort(key=lambda x: x.get("date", ""), reverse=True)
        return items
    except Exception as exc:
        logger.warning("Could not read trend snapshots for %s: %s", region, exc)
        return []
