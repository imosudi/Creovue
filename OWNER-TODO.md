# OWNER-TODO (Internal Only — Never Served)

Status as of 2026-12-29:

## Decisions Resolved
- **Simulated panels (2026-12-29):** Owner selected **Remove** (`follow recommendation`). Simulated age distribution, simulated trend chart, hard-coded related keywords, and API-error `"Sample"` fallbacks have been removed and replaced with honest empty/error states.
- **`.cloud.run` subdomain (2026-12-29):** Owner selected **`creovue.cloud.run`** (fallback `creovue-app.cloud.run` if unavailable).
- **Deployment path (2026-12-29):** Owner selected **Option 1** — commit & push verified changes to `origin/main` for GitHub Actions CI, then deploy via **Google Antigravity Remote Agents** (Antigravity Apps Starter Tier).

## Pending Owner Inputs & Deployment Actions
1. **Google Account / Starter Tier eligibility & `CREO_API_KEY`:** In the Remote Agents session, sign in with your Google AI Pro/Ultra account, supply `CREO_API_KEY` via the secure Secret Manager / env prompt (never in chat), and confirm Firebase Web Auth config (`FIREBASE_PROJECT_ID`, `FIREBASE_WEB_API_KEY`, `FIREBASE_AUTH_DOMAIN`) + add `creovue.cloud.run` to Firebase Auth Authorized Domains.
2. **Deploy `firestore.rules`:** Apply `firestore.rules` to the provisioned Firestore database and verify cross-user access is denied.
3. **Live URL verification:** After deploy, run the placeholder crawl and route/Sign-In verification against `https://creovue.cloud.run`.
4. **Branding/copy:** Derived from existing repo (`index.html`, `static/images/logo.png`). No open copy placeholders.
