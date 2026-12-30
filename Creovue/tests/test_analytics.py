"""Tests for Creovue analytics, trends, auth gating, and routes."""

from unittest.mock import MagicMock, patch

import pytest

from Creovue import app
from Creovue.models import analytics as analytics_model
from Creovue.models import trends as trends_model
from Creovue.utils import yt_api


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def test_healthz_and_home(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}

    home_resp = client.get("/")
    assert home_resp.status_code == 200
    assert b"Creovue" in home_resp.data


def test_protected_routes_require_auth(client):
    for path in ["/dashboard", "/analytics", "/seo"]:
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    api_resp = client.post("/seo/keywords", json={"text": "python tutorial"})
    assert api_resp.status_code == 401


def test_authenticated_dashboard_saves_channel_and_renders_real_stats(client):
    with client.session_transaction() as sess:
        sess["user"] = {"uid": "user-123", "email": "creator@example.com", "name": "Creator"}

    mock_stats = {
        "channel_id": "UC_TEST_123",
        "channel_title": "Test Creator",
        "thumbnail": "",
        "subscribers": 1200,
        "views": 45000,
        "videos": 12,
        "engagement_rate": 4.5,
        "recent_videos": [{"id": "v1", "title": "First Video", "views": 500, "likes": 20, "comments": 5}],
        "spike_detected": False,
        "plot_url": None,
    }
    with patch("Creovue.routes.process_channel_analytics", return_value=mock_stats):
        resp = client.post(
            "/dashboard",
            data={"action": "save", "channel_id": "UC_TEST_123"},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"UC_TEST_123" in resp.data
        assert b"1,200" in resp.data


def test_fetch_youtube_analytics_uses_real_data_without_simulated_series(monkeypatch):
    monkeypatch.setattr(yt_api, "get_youtube_api_key", lambda: "fake-key")
    monkeypatch.setattr(yt_api, "creo_base_url", "https://www.googleapis.com/youtube/v3")

    channel_resp = MagicMock(status_code=200)
    channel_resp.json.return_value = {
        "items": [
            {
                "snippet": {"title": "Real Channel", "thumbnails": {}},
                "statistics": {"viewCount": "10000", "subscriberCount": "500", "videoCount": "10"},
                "contentDetails": {"relatedPlaylists": {"uploads": "UU123"}},
            }
        ]
    }
    playlist_resp = MagicMock(status_code=200)
    playlist_resp.json.return_value = {"items": [{"contentDetails": {"videoId": "vid1"}}]}
    videos_resp = MagicMock(status_code=200)
    videos_resp.json.return_value = {
        "items": [
            {
                "id": "vid1",
                "snippet": {"title": "Real Video", "publishedAt": "2026-01-01T00:00:00Z"},
                "statistics": {"viewCount": "1000", "likeCount": "50", "commentCount": "10"},
            }
        ]
    }

    with patch("Creovue.utils.yt_api.requests.get", side_effect=[channel_resp, playlist_resp, videos_resp]):
        data = yt_api.fetch_youtube_analytics("UC123")
        assert data["total_views"] == 10000
        assert data["subscriber_count"] == 500
        assert data["recent_views"] == [1000]
        assert data["engagement_rate"] == 6.0


def test_trends_error_returns_honest_empty_state_no_sample_data(client, monkeypatch):
    trends_model.clear_trend_cache()
    monkeypatch.setattr("Creovue.routes.get_youtube_api_key", lambda: "")
    resp = client.get("/api/trend_data?region=US")
    assert resp.status_code == 503
    payload = resp.get_json()
    assert payload["trending_keywords"] == []
    assert payload["top_channels"] == []
    assert "error" in payload
    assert "CREO_API_KEY" not in payload["error"]

    trends_resp = client.get("/trends")
    assert trends_resp.status_code == 200
    assert b"CREO_API_KEY" not in trends_resp.data


def test_get_default_region_uses_request_not_server_ip():
    with app.test_request_context("/trends?region=gb"):
        from flask import request as req

        assert trends_model.get_default_region(req=req) == "GB"

    with app.test_request_context("/trends", headers={"Accept-Language": "fr-CA,fr;q=0.9"}):
        from flask import request as req

        assert trends_model.get_default_region(req=req) == "CA"

    with app.test_request_context("/trends", headers={"X-Appengine-Country": "NG", "Accept-Language": "en-US"}):
        from flask import request as req

        assert trends_model.get_default_region(req=req) == "NG"


def test_age_visual_page_has_no_simulated_chart(client):
    resp = client.get("/category/age-visual")
    assert resp.status_code == 200
    assert b"YouTube Analytics OAuth" in resp.data


def test_admin_access_control(client, monkeypatch):
    monkeypatch.delenv("CREO_API_KEY", raising=False)
    monkeypatch.setattr("Creovue.utils.runtime_config.creo_api_key", None)
    # Unauthenticated redirects to login
    anon = client.get("/admin", follow_redirects=False)
    assert anon.status_code == 302
    assert "/login" in anon.headers["Location"]

    # Non-admin user gets 403
    with client.session_transaction() as sess:
        sess["user"] = {"uid": "u2", "email": "viewer@example.com", "name": "Viewer"}
    non_admin = client.get("/admin")
    assert non_admin.status_code == 403

    clear_non_admin = client.post("/admin/clear-cache")
    assert clear_non_admin.status_code == 403

    # Admin user gets 200
    with client.session_transaction() as sess:
        sess["user"] = {"uid": "admin1", "email": "imosudi@gmail.com", "name": "Admin"}
    admin_resp = client.get("/admin")
    assert admin_resp.status_code == 200
    assert b"Admin Backend" in admin_resp.data

    clear_admin = client.post("/admin/clear-cache")
    assert clear_admin.status_code == 200
    assert b"Trend cache cleared." in clear_admin.data

    # Admin can save runtime configuration without echoing the secret key
    save_resp = client.post(
        "/admin/config",
        data={"creo_api_key": "AIzaSyTestSecretKey9876", "creo_channel_id": "UC_DEFAULT_1"},
    )
    assert save_resp.status_code == 200
    assert b"Configuration saved" in save_resp.data
    assert b"AIzaSyTestSecretKey9876" not in save_resp.data
    assert b"9876" in save_resp.data


def test_pwa_seo_legal_and_security_headers(client):
    for path in ["/favicon.ico", "/manifest.json", "/sw.js", "/offline", "/robots.txt", "/sitemap.xml", "/privacy", "/terms"]:
        resp = client.get(path)
        assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}"

    home = client.get("/")
    assert home.headers.get("X-Content-Type-Options") == "nosniff"
    assert "Content-Security-Policy" in home.headers
    assert "Referrer-Policy" in home.headers
    assert "Permissions-Policy" in home.headers

    csv_resp = client.get("/trends/export.csv?region=US")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.content_type


def test_competitors_and_settings_require_auth_and_work_signed_in(client):
    for path in ["/competitors", "/settings"]:
        anon = client.get(path, follow_redirects=False)
        assert anon.status_code == 302
        assert "/login" in anon.headers["Location"]

    with client.session_transaction() as sess:
        sess["user"] = {"uid": "u1", "email": "creator@example.com", "name": "Creator"}

    assert client.get("/competitors").status_code == 200
    assert client.get("/settings").status_code == 200
    save_pref = client.post("/settings", data={"default_region": "GB"})
    assert save_pref.status_code == 200
    assert b"Saved default region (GB)" in save_pref.data


def test_weekly_report_and_handle_resolution(client, monkeypatch):
    resp = client.get("/reports/weekly?region=NG")
    assert resp.status_code == 200
    assert b"Weekly Regional Trend Report (NG)" in resp.data

    assert yt_api.resolve_channel_id("https://www.youtube.com/channel/UC_x5XG1OV2P6uZZ5FSM9Ttw") == "UC_x5XG1OV2P6uZZ5FSM9Ttw"
    monkeypatch.setattr(yt_api, "get_youtube_api_key", lambda: "fake-key")
    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = {"items": [{"id": "UC_RESOLVED_123"}]}
    with patch("Creovue.utils.yt_api.requests.get", return_value=mock_resp):
        assert yt_api.resolve_channel_id("@googledevelopers") == "UC_RESOLVED_123"
