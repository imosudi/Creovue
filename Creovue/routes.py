"""Main Flask routes for Creovue."""

from urllib.parse import quote
import csv
from datetime import datetime, timezone
import gzip
import io
import logging
import os

from flask import (
    Response,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from Creovue import app
from Creovue.app_secrets import (
    firebase_auth_domain,
    firebase_project_id,
    firebase_web_api_key,
)
from Creovue.logic import extract_keywords
from Creovue.models.analytics import process_channel_analytics
from Creovue.models.competitor import compare_channels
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
    save_daily_trend_snapshot,
)
from Creovue.utils.auth import (
    admin_required,
    delete_user_account,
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
from Creovue.utils.yt_api import resolve_channel_id, validate_api_key

logger = logging.getLogger(__name__)


@app.context_processor
def inject_global_context():
    """Expose current_user, admin flag, user profile, and Firebase web config."""
    user = get_current_user()
    profile = get_user_profile(user["uid"]) if user else {}
    return {
        "current_user": user,
        "is_admin_user": is_admin(user),
        "user_profile": profile,
        "firebase_config": {
            "apiKey": firebase_web_api_key or "",
            "authDomain": firebase_auth_domain
            or (f"{firebase_project_id}.firebaseapp.com" if firebase_project_id else ""),
            "projectId": firebase_project_id or "",
        },
    }


@app.after_request
def add_security_and_perf_headers(response):
    """Attach security headers, static caching, and gzip compression."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://www.gstatic.com https://apis.google.com; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net; "
        "img-src 'self' data: https:; "
        "connect-src 'self' https://cdn.jsdelivr.net https://*.googleapis.com https://*.firebaseio.com https://identitytoolkit.googleapis.com https://securetoken.googleapis.com; "
        "frame-src https://*.firebaseapp.com https://accounts.google.com;",
    )
    if request.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "public, max-age=604800")

    accept_encoding = request.headers.get("Accept-Encoding", "")
    if (
        "gzip" in accept_encoding.lower()
        and response.status_code == 200
        and not response.direct_passthrough
        and "Content-Encoding" not in response.headers
        and response.content_length is not None
        and response.content_length > 512
        and (
            response.mimetype.startswith("text/")
            or response.mimetype in ("application/json", "application/javascript", "application/xml")
        )
    ):
        compressed = gzip.compress(response.get_data(), compresslevel=6)
        response.set_data(compressed)
        response.headers["Content-Encoding"] = "gzip"
        response.headers["Vary"] = "Accept-Encoding"
        response.headers["Content-Length"] = str(len(compressed))
    return response


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(
        os.path.join(app.root_path, "static", "images", "favicons"),
        "favicon.ico",
        mimetype="image/vnd.microsoft.icon",
    )


@app.route("/manifest.json")
def manifest():
    return send_from_directory(
        os.path.join(app.root_path, "static", "images", "favicons"),
        "manifest.json",
        mimetype="application/manifest+json",
    )


@app.route("/sw.js")
def service_worker():
    return send_from_directory(
        os.path.join(app.root_path, "static"),
        "sw.js",
        mimetype="application/javascript",
    )


@app.route("/offline")
def offline():
    return render_template("offline.html")


@app.route("/robots.txt")
def robots_txt():
    base = "https://creovue.cloud.run"
    body = f"User-agent: *\nAllow: /\nDisallow: /admin\nSitemap: {base}/sitemap.xml\n"
    return Response(body, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    base = "https://creovue.cloud.run"
    urls = ["/", "/trends", "/login", "/privacy", "/terms", "/category/age-visual"]
    entries = "".join(f"<url><loc>{base}{u}</loc></url>" for u in urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>'
    return Response(xml, mimetype="application/xml")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html", hide_sidebar=True)


@app.route("/terms")
def terms():
    return render_template("terms.html", hide_sidebar=True)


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
            try:
                resolved_id = resolve_channel_id(channel_input)
                save_user_profile(
                    uid=user["uid"],
                    email=user.get("email", ""),
                    name=user.get("name", ""),
                    channel_id=resolved_id,
                )
                message = f"Saved channel {resolved_id}."
            except ValueError as exc:
                error = str(exc)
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
    if not category:
        save_daily_trend_snapshot(region, trending_keywords, category_distribution, top_channels)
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


@app.route("/reports/weekly")
def weekly_report():
    region = get_default_region(req=request)
    regions = get_all_regions()
    keywords = []
    categories = []
    channels = []
    updated_at = None
    error = None

    if not get_youtube_api_key():
        error = "Weekly report is temporarily unavailable."
    else:
        try:
            keywords = fetch_trending_keywords(region=region)
            categories = get_category_distribution(region)
            channels, updated_at = get_top_channels(region)
            save_daily_trend_snapshot(region, keywords, categories, channels)
        except Exception as exc:
            logger.error("Weekly report error for %s: %s", region, exc)
            error = "Unable to generate weekly report right now."

    top_kw_text = ", ".join(k["name"] for k in keywords[:5]) if keywords else "N/A"
    summary_text = (
        f"Creovue Weekly YouTube Trends ({region}): Top keywords: {top_kw_text}. "
        f"Full report: https://creovue.cloud.run/reports/weekly?region={region}"
    )
    whatsapp_url = f"https://wa.me/?text={quote(summary_text)}"

    return render_template(
        "weekly_report.html",
        region=region,
        regions=regions,
        keywords=keywords,
        categories=categories,
        channels=channels,
        updated_at=updated_at,
        summary_text=summary_text,
        whatsapp_url=whatsapp_url,
        error=error,
    )


@app.route("/trends/export.csv")
def trends_export_csv():
    region = request.args.get("region") or get_default_region(req=request)
    category = request.args.get("category") or None
    keywords = fetch_trending_keywords(region=region, category_id=category) if get_youtube_api_key() else []

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Keyword", "Trend Score", "Videos Count", "Average Views", "Region"])
    for kw in keywords:
        writer.writerow([kw.get("name", ""), kw.get("trend_score", 0), kw.get("videos_count", 0), kw.get("avg_views", 0), region])

    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=creovue-trends-{region}.csv"},
    )


@app.route("/competitors", methods=["GET", "POST"])
@login_required
def competitors():
    comparison = None
    error = None
    channel_a = ""
    channel_b = ""
    if request.method == "POST":
        channel_a = request.form.get("channel_a", "").strip()
        channel_b = request.form.get("channel_b", "").strip()
        try:
            comparison = compare_channels(channel_a, channel_b)
        except Exception as exc:
            logger.warning("Competitor comparison error: %s", exc)
            record_system_event("competitors", exc)
            error = "Unable to compare those channels right now. Please verify both Channel IDs and try again."
    return render_template(
        "competitors.html",
        comparison=comparison,
        channel_a=channel_a,
        channel_b=channel_b,
        error=error,
    )


@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    user = get_current_user()
    message = None
    if request.method == "POST":
        default_region = request.form.get("default_region", "US").strip().upper()[:2]
        save_user_profile(uid=user["uid"], default_region=default_region)
        message = f"Saved default region ({default_region})."
    profile = get_user_profile(user["uid"])
    return render_template(
        "settings.html",
        profile=profile,
        regions=get_all_regions(),
        message=message,
    )


@app.route("/settings/delete-account", methods=["POST"])
@login_required
def delete_account():
    user = get_current_user()
    delete_user_account(user["uid"])
    return redirect(url_for("home"))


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
