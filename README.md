# Creovue

Creovue is a YouTube analytics, trend intelligence, and SEO recommendation web application for individual creators and small businesses, built with Flask and the YouTube Data API v3.

## Features

- **Public Live Trends (`/trends`, `/api/trend_data`):** Real-time trending keywords extracted from `mostPopular` YouTube videos weighted by views, category distribution, and top trending channels by region and category.
- **Channel Dashboard (`/dashboard`):** Sign-in-protected view where creators save their YouTube Channel ID(s) to Firestore and view live subscriber, view, video counts, recent engagement rate, spike detection, and recent upload performance.
- **Video Performance Analytics (`/analytics`):** Chart.js breakdown of recent upload views and engagement metrics for the user's active channel.
- **SEO Recommendations (`/seo`, `/seo/keywords`):** Keyword cleaning, stopword filtering, search-intent categorization, competition title-pattern analysis, and actionable YouTube SEO tips.
- **Authentication & Storage:** Firebase Authentication (Google Sign-In) and Cloud Firestore scoped per user (`firestore.rules`).

## Architecture

- `main.py`, `config.py`: WSGI entry point and environment-driven configuration (`HOST`, `PORT`, `FLASK_DEBUG`).
- `Creovue/__init__.py`, `Creovue/routes.py`: Flask app factory, session cookie config, and route handlers.
- `Creovue/app_secrets.py`: Environment variable loader (no hard-coded secrets).
- `Creovue/models/`: `trends.py` (YouTube Data API v3 trends & caching), `analytics.py`, `seo.py`.
- `Creovue/utils/`: `auth.py` (Firebase token verification & Firestore profiles), `yt_api.py`, `youtube_client.py`.
- `Creovue/ml/predictor.py`: Spike detection and Matplotlib chart rendering (`Agg` backend).
- `Creovue/templates/`, `Creovue/static/`: Bootstrap 5 UI, Chart.js, and Firebase Web Sign-In.
- `firestore.rules`: Scoped Firestore security rules (`users/{userId}` owner-only read/write).

## Required Environment Variables

Set these in `.env` locally or via Cloud Run / Secret Manager in production (names only):

- `CREO_API_KEY` — YouTube Data API v3 key (Secret Manager in production).
- `CREO_BASE_URL` — Optional; defaults to `https://www.googleapis.com/youtube/v3`.
- `CREO_CHANNEL_ID` — Optional fallback YouTube channel ID.
- `FLASK_SECRET_KEY` — Secret key for Flask signed session cookies.
- `FLASK_DEBUG` — `"false"` in production (`"true"` only for local debugging).
- `PORT` — HTTP port provided by Cloud Run (defaults to `8080`).
- `FIREBASE_PROJECT_ID` — Firebase / Google Cloud project ID for Auth & Firestore.
- `FIREBASE_WEB_API_KEY` — Firebase Web API key for client-side Google Sign-In.
- `FIREBASE_AUTH_DOMAIN` — Firebase Auth domain (e.g. `<project>.firebaseapp.com`).
- `ADMIN_EMAILS` — Comma-separated list of admin email addresses for `/admin` (defaults to `imosudi@gmail.com`).

## Local Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
gunicorn --bind 0.0.0.0:8080 --workers 1 --threads 8 main:app
```

Or for local development:

```bash
FLASK_DEBUG=true python3 main.py
```

## Testing

```bash
pytest -v
```

GitHub Actions CI (`.github/workflows/ci.yml`) runs `pytest -v` on every push and pull request to `main`.

## Deployment (Cloud Run)

The root `Dockerfile` builds a production Python 3.11 container running `gunicorn` on `$PORT`.

- Deploy via **Antigravity Apps** (or `gcloud run deploy`) with `FLASK_DEBUG=false`, `CREO_API_KEY` in Secret Manager, Firebase Auth authorized domains configured for the `.cloud.run` domain, and `firestore.rules` deployed to Firestore.
