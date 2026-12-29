"""Server-side runtime configuration (env vars with Firestore Admin SDK fallback)."""

from datetime import datetime, timezone
import logging
import os

from Creovue.app_secrets import creo_api_key, creo_channel_id
from Creovue.utils.auth import get_firestore_client

logger = logging.getLogger(__name__)

_local_runtime_config = {}


def _load_firestore_config():
    db = get_firestore_client()
    if db is None:
        return {}
    try:
        doc = db.collection("admin_config").document("runtime").get()
        if doc.exists:
            return doc.to_dict() or {}
    except Exception as exc:
        logger.warning("Failed to read admin_config/runtime from Firestore: %s", exc)
    return {}


def get_runtime_config():
    """Return merged runtime config (env vars take precedence over Firestore/local)."""
    stored = _load_firestore_config() or _local_runtime_config
    env_key = os.environ.get("CREO_API_KEY") or creo_api_key
    env_channel = os.environ.get("CREO_CHANNEL_ID") or creo_channel_id

    api_key = env_key or stored.get("creo_api_key") or ""
    channel_id = env_channel or stored.get("creo_channel_id") or ""

    if env_key:
        key_source = "Environment"
    elif stored.get("creo_api_key"):
        key_source = "Admin Settings"
    else:
        key_source = "Not Configured"

    masked_key = f"••••{api_key[-4:]}" if len(api_key) >= 4 else ("Configured" if api_key else "")

    return {
        "creo_api_key": api_key,
        "creo_channel_id": channel_id,
        "key_source": key_source,
        "masked_key": masked_key,
        "key_from_env": bool(env_key),
    }


def get_youtube_api_key():
    """Return the active YouTube Data API v3 key, or empty string."""
    return get_runtime_config()["creo_api_key"]


def get_default_channel_id():
    """Return the configured fallback YouTube channel ID, or empty string."""
    return get_runtime_config()["creo_channel_id"]


def save_runtime_config(api_key=None, default_channel_id=None, updated_by=""):
    """Persist runtime config to Firestore (admin_config/runtime) or local fallback."""
    payload = {"updated_at": datetime.now(timezone.utc).isoformat()}
    if updated_by:
        payload["updated_by"] = updated_by
    if api_key is not None and api_key.strip():
        payload["creo_api_key"] = api_key.strip()
    if default_channel_id is not None:
        payload["creo_channel_id"] = default_channel_id.strip()

    _local_runtime_config.update(payload)

    db = get_firestore_client()
    if db is not None:
        db.collection("admin_config").document("runtime").set(payload, merge=True)
        return "Firestore"
    return "In-Memory"
