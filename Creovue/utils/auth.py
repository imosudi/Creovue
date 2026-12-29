"""Firebase Authentication and Firestore user profile helpers."""

from collections import deque
from datetime import datetime, timezone
from functools import wraps
import logging
import os

from flask import abort, jsonify, redirect, request, session, url_for

logger = logging.getLogger(__name__)

_firebase_app = None
_firestore_db = None
_recent_events = deque(maxlen=50)


def record_system_event(source, message):
    """Record a server-side diagnostic event for the admin dashboard."""
    _recent_events.appendleft(
        {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "source": source,
            "message": str(message),
        }
    )


def get_recent_events():
    """Return recent server-side diagnostic events."""
    return list(_recent_events)


def get_admin_emails():
    """Return normalized set of admin email addresses."""
    raw = os.environ.get("ADMIN_EMAILS", "imosudi@gmail.com")
    return {email.strip().lower() for email in raw.split(",") if email.strip()}


def is_admin(user=None):
    """Return True if the user has admin privileges."""
    current = user if user is not None else get_current_user()
    if not current:
        return False
    if current.get("admin") is True:
        return True
    email = (current.get("email") or "").strip().lower()
    return bool(email and email in get_admin_emails())


def _is_firebase_configured():
    return bool(
        os.environ.get("FIREBASE_PROJECT_ID")
        or os.environ.get("GOOGLE_CLOUD_PROJECT")
        or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
        or os.environ.get("K_SERVICE")  # Running on Cloud Run
    )


def _get_firebase_app():
    global _firebase_app
    if _firebase_app is not None:
        return _firebase_app
    if not _is_firebase_configured():
        return None
    try:
        import firebase_admin

        try:
            _firebase_app = firebase_admin.get_app()
        except ValueError:
            project_id = os.environ.get("FIREBASE_PROJECT_ID") or os.environ.get(
                "GOOGLE_CLOUD_PROJECT"
            )
            options = {"projectId": project_id} if project_id else None
            _firebase_app = firebase_admin.initialize_app(options=options)
        return _firebase_app
    except Exception as exc:
        logger.error("Failed to initialize Firebase Admin SDK: %s", exc)
        return None


def get_firestore_client():
    """Return a Firestore client when Firebase/GCP is configured, else None."""
    global _firestore_db
    if _firestore_db is not None:
        return _firestore_db
    app = _get_firebase_app()
    if app is None:
        return None
    try:
        from firebase_admin import firestore

        _firestore_db = firestore.client(app=app)
        return _firestore_db
    except Exception as exc:
        logger.error("Failed to initialize Firestore client: %s", exc)
        return None


def verify_firebase_token(id_token):
    """Verify a Firebase ID token and return decoded claims."""
    app = _get_firebase_app()
    if app is None:
        raise RuntimeError("Firebase Authentication is not configured on this server.")
    from firebase_admin import auth as firebase_auth

    return firebase_auth.verify_id_token(id_token, app=app)


def get_current_user():
    """Return the current signed-in user dict from session or Bearer token."""
    user = session.get("user")
    if user:
        return user

    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if token:
            try:
                decoded = verify_firebase_token(token)
                return {
                    "uid": decoded["uid"],
                    "email": decoded.get("email", ""),
                    "name": decoded.get("name", ""),
                    "picture": decoded.get("picture", ""),
                    "admin": bool(decoded.get("admin", False)),
                }
            except Exception as exc:
                logger.warning("Invalid Bearer token: %s", exc)
    return None


def login_required(view_func):
    """Require an authenticated user for protected routes."""
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if user is None:
            if (
                request.is_json
                or request.path.startswith("/api/")
                or request.path == "/seo/keywords"
            ):
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapper


def admin_required(view_func):
    """Require an authenticated admin user."""
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if user is None:
            if request.is_json or request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login", next=request.path))
        if not is_admin(user):
            if request.is_json or request.path.startswith("/api/"):
                return jsonify({"error": "Admin access required"}), 403
            abort(403)
        return view_func(*args, **kwargs)

    return wrapper


def list_users_summary(limit=50):
    """Return user profiles from Firestore for the admin dashboard."""
    db = get_firestore_client()
    if db is None:
        return []
    users = []
    for doc in db.collection("users").limit(limit).stream():
        data = doc.to_dict() or {}
        users.append(
            {
                "uid": data.get("uid", doc.id),
                "email": data.get("email", ""),
                "name": data.get("name", ""),
                "channel_ids": data.get("channel_ids", []),
                "active_channel_id": data.get("active_channel_id"),
                "updated_at": data.get("updated_at", ""),
            }
        )
    return users


def get_user_profile(uid):
    """Fetch user profile and saved channel IDs from Firestore."""
    db = get_firestore_client()
    if db is not None:
        doc = db.collection("users").document(uid).get()
        if doc.exists:
            return doc.to_dict()
        return {"uid": uid, "channel_ids": [], "active_channel_id": None, "default_region": "US"}

    # Session fallback only when Firestore is unavailable (e.g. local dev/tests)
    profiles = session.get("local_profiles", {})
    return profiles.get(
        uid, {"uid": uid, "channel_ids": [], "active_channel_id": None, "default_region": "US"}
    )


def save_user_profile(uid, email="", name="", channel_id=None, default_region=None):
    """Create or update a user's profile and saved YouTube channel IDs."""
    existing = get_user_profile(uid)
    channel_ids = list(existing.get("channel_ids", []))
    active_channel_id = existing.get("active_channel_id")

    if channel_id:
        clean_id = channel_id.strip()
        if clean_id and clean_id not in channel_ids:
            channel_ids.append(clean_id)
        if clean_id:
            active_channel_id = clean_id

    profile = {
        "uid": uid,
        "email": email or existing.get("email", ""),
        "name": name or existing.get("name", ""),
        "channel_ids": channel_ids,
        "active_channel_id": active_channel_id,
        "default_region": default_region or existing.get("default_region", "US"),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    db = get_firestore_client()
    if db is not None:
        db.collection("users").document(uid).set(profile, merge=True)
    else:
        profiles = session.get("local_profiles", {})
        profiles[uid] = profile
        session["local_profiles"] = profiles

    return profile


def remove_user_channel(uid, channel_id):
    """Remove a saved channel ID from the user's profile."""
    existing = get_user_profile(uid)
    channel_ids = [cid for cid in existing.get("channel_ids", []) if cid != channel_id]
    active_channel_id = existing.get("active_channel_id")
    if active_channel_id == channel_id:
        active_channel_id = channel_ids[0] if channel_ids else None

    update = {
        "channel_ids": channel_ids,
        "active_channel_id": active_channel_id,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    db = get_firestore_client()
    if db is not None:
        db.collection("users").document(uid).set(update, merge=True)
    else:
        profiles = session.get("local_profiles", {})
        existing.update(update)
        profiles[uid] = existing
        session["local_profiles"] = profiles

    return {**existing, **update}


def delete_user_account(uid):
    """Delete a user's Firestore profile and attempt Firebase Auth user deletion."""
    db = get_firestore_client()
    if db is not None:
        db.collection("users").document(uid).delete()
    app = _get_firebase_app()
    if app is not None:
        try:
            from firebase_admin import auth as firebase_auth

            firebase_auth.delete_user(uid, app=app)
        except Exception as exc:
            logger.warning("Could not delete Firebase Auth user %s: %s", uid, exc)
    session.clear()
    return True
