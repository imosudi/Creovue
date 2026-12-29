import os
import secrets
from dotenv import load_dotenv

load_dotenv()

flask_secret = os.environ.get("FLASK_SECRET_KEY") or secrets.token_urlsafe(32)
flask_password_salt = os.environ.get("FLASK_SECURITY_PASSWORD_SALT") or secrets.token_hex(16)

creo_appdb_user = os.environ.get("CREO_DB_USER")
creo_appdb_host = os.environ.get("CREO_DB_HOST")
creo_appdb_name = os.environ.get("CREO_DB_NAME")
creo_appdb_pass = os.environ.get("CREO_DB_PASS")

creo_api_key = os.environ.get("CREO_API_KEY")
creo_base_url = os.environ.get("CREO_BASE_URL", "https://www.googleapis.com/youtube/v3")
creo_channel_id = os.environ.get("CREO_CHANNEL_ID")

# Firebase / Firestore configuration (public web config + project ID)
firebase_project_id = os.environ.get("FIREBASE_PROJECT_ID") or os.environ.get("GOOGLE_CLOUD_PROJECT")
firebase_web_api_key = os.environ.get("FIREBASE_WEB_API_KEY")
firebase_auth_domain = os.environ.get("FIREBASE_AUTH_DOMAIN")
