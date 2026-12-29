"""Main Flask routes for Creovue."""

from datetime import datetime, timezone
import logging

from flask import jsonify, redirect, render_template, request, session, url_for

from Creovue import app
from Creovue.app_secrets import (
    firebase_auth_domain,
    firebase_project_id,
    firebase_web_api_key,
)
from Creovue.logic import extract_keywords
from Creovue.models.analytics import process_channel_analytics
from Creovue.models.seo import get_seo_recommendations
from Creovue.models.trends import (
    clear_trend_cache,
    fetch_top_channels,
    fetch_trending_keywords,
    get_all_regions,
    get_available_categories,
    get_cache_stats,
    get_category_distribution,
    get_default_region,
    get_top_channels,
)
from Creovue.utils.auth import (
    admin_required,
    get_current_user,
    get_firestore_client,
    get_recent_events,
    get_user_profile,
    is_admin,
    list_users_summary,
    login_required,
    record_system_event,
    remove_user_channel,
    save_user_profile,
    verify_firebase_token,
)
from Creovue.utils.runtime_config import (
    get_default_channel_id,
    get_runtime_config,
    get_youtube_api_key,
    save_runtime_config,
)
from Creovue.utils.yt_api import validate_api_key

logger = logging.getLogger(__name__)


@app.context_processor
def inject_global_context():
    """Expose current_user, admin flag, and public Firebase web config to templates."""
    user = get_current_user()
    return {
        "current_user": user,
        "is_admin_user": is_admin(user),
        "firebase_config": {
            "apiKey": firebase_web_api_key or "",
            "authDomain": firebase_auth_domain
            or (f"{firebase_project_id}.firebaseapp.com" if firebase_project_id else ""),
            "projectId": firebase_project_id or "",
        },
    }


@app.route("/healthz")
def healthz():
    """Health check endpoint for Cloud Run."""
    return jsonify({"status": "ok"}), 200


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/login")
def login():
    if get_current_user() is not None:
        return redirect(url_for("dashboard"))
    next_url = request.args.get("next", url_for("dashboard"))
    return render_template("login.html", next_url=next_url)


@app.route("/auth/session", methods=["POST"])
def auth_session():
    """Verify Firebase ID token and establish a server-side session."""
    payload = request.get_json(silent=True) or {}
    id_token = payload.get("idToken", "").strip()
    if not id_token:
        return jsonify({"error": "Missing idToken"}), 400

    try:
        decoded = verify_firebase_token(id_token)
    except Exception as exc:
        logger.warning("Firebase token verification failed: %s", exc)
        return jsonify({"error": "Invalid or expired authentication token"}), 401

    user = {
        "uid": decoded["uid"],
        "email": decoded.get("email", ""),
        "name": decoded.get("name", "") or decoded.get("email", "Creator"),
        "picture": decoded.get("picture", ""),
    }
    session["user"] = user
    save_user_profile(uid=user["uid"], email=user["email"], name=user["name"])
    return jsonify({"status": "ok", "user": user}), 200


@app.route("/auth/logout", methods=["POST", "GET"])
def logout():
    session.clear()
    if request.method == "POST":
        return jsonify({"status": "ok"}), 200
    return redirect(url_for("home"))


def _resolve_active_channel(user):
    """Get the user's saved active channel ID, or fallback to configured default."""
    profile = get_user_profile(user["uid"])
    channel_id = profile.get("active_channel_id") or get_default_channel_id()
    return profile, channel_id


@app.route("/dashboard", methods=["GET", "POST"])
@login_required
def dashboard():
    user = get_current_user()
    error = None
    message = None

    if request.method == "POST":
        action = request.form.get("action", "save")
        channel_input = request.form.get("channel_id", "").strip()
        if action == "remove" and channel_input:
            remove_user_channel(user["uid"], channel_input)
            message = f"Removed channel {channel_input}."
        elif channel_input:
            save_user_profile(
                uid=user["uid"],
                email=user.get("email", ""),
                name=user.get("name", ""),
                channel_id=channel_input,
            )
            message = f"Saved channel {channel_input}."
        else:
            error = "Please enter a valid YouTube Channel ID (e.g. UC...)."

    profile, active_channel = _resolve_active_channel(user)
    analytics = None
    if active_channel:
        try:
            analytics = process_channel_analytics(active_channel)
        except ValueError as exc:
            logger.warning("Dashboard channel lookup issue for %s: %s", active_channel, exc)
            record_system_event("dashboard", exc)
            if "No channel found" in str(exc):
                error = "No YouTube channel found for that ID. Please check that your Channel ID starts with UC and try again."
            else:
                error = "Live YouTube channel metrics are temporarily unavailable. Please try again later."
        except Exception as exc:
            logger.error("Dashboard analytics error for %s: %s", active_channel, exc)
            record_system_event("dashboard", exc)
            error = "Unable to load YouTube channel metrics right now. Please try again later."

    return render_template(
        "dashboard.html",
        stats=analytics,
        profile=profile,
        active_channel=active_channel,
        error=error,
        message=message,
    )


@app.route("/analytics")
@login_required
def analytics():
    user = get_current_user()
    profile, active_channel = _resolve_active_channel(user)
    analytics_data = None
    chart_data = {"labels": [], "values": []}
    error = None

    if not active_channel:
        error = "No YouTube channel ID saved yet. Add your channel ID on the Dashboard."
    else:
        try:
            analytics_data = process_channel_analytics(active_channel)
            recent = analytics_data.get("recent_videos", [])
            chart_data = {
                "labels": [v["title"][:24] + ("..." if len(v["title"]) > 24 else "") for v in reversed(recent)],
                "values": [v["views"] for v in reversed(recent)],
            }
        except ValueError as exc:
            logger.warning("Analytics channel lookup issue for %s: %s", active_channel, exc)
            if "No channel found" in str(exc):
                error = "No YouTube channel found for that ID. Please check your Channel ID on the Dashboard."
            else:
                error = "Live channel analytics are temporarily unavailable. Please try again later."
        except Exception as exc:
            logger.error("Analytics error for %s: %s", active_channel, exc)
            error = "Unable to load channel analytics right now. Please try again later."

    return render_template(
        "analytics.html",
        analytics=analytics_data,
        chart_data=chart_data,
        active_channel=active_channel,
        profile=profile,
        error=error,
    )


@app.route("/seo", methods=["GET", "POST"])
@login_required
def seo():
    recommendations = None
    error = None
    if request.method == "POST":
        keyword = request.form.get("keyword", "").strip()
        if keyword:
            try:
                recommendations = get_seo_recommendations(keyword)
                if recommendations and recommendations.get("error"):
                    error = recommendations["error"]
            except Exception as exc:
                logger.error("SEO error for keyword '%s': %s", keyword, exc)
                error = "Unable to fetch SEO recommendations right now. Please try again later."
        else:
            error = "Please enter a valid keyword."
    return render_template("seo.html", recommendations=recommendations, error=error)


@app.route("/seo/keywords", methods=["POST"])
@login_required
def keyword_research():
    payload = request.get_json(silent=True) or {}
    content = (payload.get("text") or "").strip()
    if not content:
        return jsonify({"error": "Text is required"}), 400
    keywords = extract_keywords([content])
    return jsonify({"keywords": list(keywords)})


@app.route("/trends")
def trends():
    regions = get_all_regions()
    user = get_current_user()
    user_region = get_user_profile(user["uid"]).get("default_region") if user else None
    default_region = get_default_region(req=request, user_region=user_region)

    error = None
    categories = []
    trending_keywords = []
    category_distribution = []
    top_channels = []
    updated_at = None

    api_key = get_youtube_api_key()
    if not api_key:
        logger.error("Trends requested but CREO_API_KEY is not configured.")
        error = "Live trend data is temporarily unavailable. Please try again later."
    else:
        try:
            categories = get_available_categories(api_key, default_region)
            trending_keywords = fetch_trending_keywords(region=default_region)
            category_distribution = get_category_distribution(default_region)
            top_channels, updated_at = get_top_channels(default_region)
            if not trending_keywords and not category_distribution and not top_channels:
                error = "No live trend data is available for this region right now."
        except Exception as exc:
            logger.error("Trends error: %s", exc)
            error = "Unable to fetch live trend data right now. Please try again later."

    return render_template(
        "trends.html",
        page_title="Trending Insights",
        regions=regions,
        categories=categories,
        default_region=default_region,
        trending_keywords=trending_keywords,
        category_distribution=category_distribution,
        top_channels=top_channels,
        updated_at=updated_at,
        error=error,
    )


@app.route("/api/trend_data")
def trend_data():
    region = request.args.get("region") or get_default_region(req=request)
    category = request.args.get("category") or None

    if not get_youtube_api_key():
        logger.error("/api/trend_data requested but CREO_API_KEY is not configured.")
        return (
            jsonify(
                {
                    "error": "Live trend data is temporarily unavailable.",
                    "trending_keywords": [],
                    "category_distribution": [],
                    "top_channels": [],
                    "region": region,
                }
            ),
            503,
        )

    trending_keywords = fetch_trending_keywords(region=region, category_id=category)
    category_distribution = get_category_distribution(region)
    top_channels = fetch_top_channels(region=region, category_id=category, max_results=10)
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return jsonify(
        {
            "region": region,
            "category": category,
            "trending_keywords": trending_keywords,
            "category_distribution": category_distribution,
            "top_channels": top_channels,
            "updated_at": updated_at,
        }
    )


@app.route("/category/age-visual")
def category_age_visual():
    default_region = get_default_region(req=request)
    return render_template("age_visual.html", region=default_region)


def _render_admin_page(message=None, error=None):
    runtime_cfg = get_runtime_config()
    health = {
        "youtube_key_set": bool(runtime_cfg["creo_api_key"]),
        "key_source": runtime_cfg["key_source"],
        "masked_key": runtime_cfg["masked_key"],
        "key_from_env": runtime_cfg["key_from_env"],
        "default_channel_id": runtime_cfg["creo_channel_id"],
        "firestore_connected": get_firestore_client() is not None,
        "firebase_web_configured": bool(firebase_web_api_key and firebase_project_id),
    }
    return render_template(
        "admin.html",
        health=health,
        cache_stats=get_cache_stats(),
        users=list_users_summary(),
        events=get_recent_events(),
        message=message,
        error=error,
    )


@app.route("/admin")
@admin_required
def admin_dashboard():
    return _render_admin_page()


@app.route("/admin/config", methods=["POST"])
@admin_required
def admin_save_config():
    user = get_current_user() or {}
    api_key = request.form.get("creo_api_key", "")
    default_channel = request.form.get("creo_channel_id", "")

    if not api_key.strip() and not default_channel.strip() and not get_youtube_api_key():
        return _render_admin_page(error="Please enter a YouTube Data API v3 key.")

    backend = save_runtime_config(
        api_key=api_key if api_key.strip() else None,
        default_channel_id=default_channel,
        updated_by=user.get("email", ""),
    )
    clear_trend_cache()
    return _render_admin_page(message=f"Configuration saved ({backend}).")


@app.route("/admin/clear-cache", methods=["POST"])
@admin_required
def admin_clear_cache():
    clear_trend_cache()
    return _render_admin_page(message="Trend cache cleared.")


@app.route("/admin/test-youtube-api", methods=["POST"])
@admin_required
def admin_test_youtube_api():
    if not get_youtube_api_key():
        return _render_admin_page(error="YouTube API key is not configured.")
    try:
        if validate_api_key():
            return _render_admin_page(message="YouTube Data API v3 key is valid.")
        return _render_admin_page(error="YouTube Data API v3 rejected the configured key.")
    except Exception as exc:
        record_system_event("admin_test_youtube_api", exc)
        return _render_admin_page(error=f"YouTube API validation failed: {exc}")
