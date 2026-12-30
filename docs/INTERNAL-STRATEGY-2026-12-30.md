# Creovue — Legal Review, Wedge Roadmap & Moat Strategy (Internal Only)

**Owner:** Isiaka Mosudi (Mio) · **Parent entity:** Daybreak Afrika Technologies (`https://daybreakafrika.com.ng`)
**Prepared:** 2026-12-30 · *Internal repo-only document — never served by the Flask application.*
*Working draft for owner and counsel review, not legal advice.*

---

## 1. Visible signs found on live legal pages (2026-12-30 pre-redeploy audit)

Checked live at `https://creovue.cloud.run/privacy` and `/terms` on 2026-12-30 (prior to pushing local commits `ac1daa7`..`77c63c1`):

1. **Personal Gmail as legal contact** (`imosudi@gmail.com`) — **Resolved in `77c63c1`**: replaced with `privacy@daybreakafrika.com.ng`.
2. **"Powered by Daybreak Afrika Technologies"** — **Resolved in `ac1daa7`**: replaced with `Daybreak Afrika Technologies` as controller/operator and `Creovue is a product of Daybreak Afrika Technologies`.
3. **Single-date launch notice** — dated December 29, 2026.
4. **Short 6-section drafts** — **Resolved in `ac1daa7`**: expanded to 12 sections each covering GDPR lawful bases, processors, YouTube API compliance, cookie/localStorage table, retention, user rights, children (<16), security, disclaimers, `$0 USD` liability cap, indemnity, termination, and Nigerian governing law.
5. **Generic phrasing** — tightened and tied to Nigerian law and actual system behavior.
6. **Template artefacts & app sidebar** — **Resolved in `5f5e755`**: `/privacy` and `/terms` now render without the app sidebar (`hide_sidebar=True`).
7. **System-verified claims** — **Resolved in `ac1daa7`**: explicitly states `session` HTTP-only cookie, `creovue-theme` `localStorage`, in-memory cache durations (`30m` keywords, `1h` top channels, `24h` categories), and immediate Firestore deletion via `/settings`.

---

## 2. Owner Decisions & Counsel Review

- Governing law: **Federal Republic of Nigeria** (approved 2026-12-29).
- Liability cap: **$0 USD** with statutory carve-outs (approved 2026-12-29).
- Role email: **`privacy@daybreakafrika.com.ng`** (approved 2026-12-30).
- Registered postal address / registration number: **Omitted** from live pages until supplied/approved; tracked in `OWNER-TODO.md`.
- **Counsel review required before commercial launch.**

---

## 3. Features That Shore Up Creovue (Wedge Order)

1. **Weekly Regional Trend Report (`/reports/weekly`, free, no sign-in)** — *Initial version implemented in `5f5e755`* with WhatsApp share link & copyable summary; expand with NG/GH/KE/ZA/AT/DE highlights and Inside Digital Systems tie-in.
2. **Trend history** — *Initial daily Firestore snapshot (`trend_snapshots/{REGION}_{YYYY-MM-DD}`) implemented in `5f5e755`*; surface multi-day "rising for N days" views.
3. **Breakout alerts** — Spike detection exists in `Creovue/ml/predictor.py`; add opt-in email/WhatsApp velocity alerts.
4. **Channel `@handle` / URL input** — *Implemented in `5f5e755`* (`resolve_channel_id()` in `Creovue/utils/yt_api.py`).
5. **Competitor sets with weekly digest** — `/competitors` implemented; add saved competitor sets, delta report, CSV/PNG export, and shareable read-only report link.
6. **SEO pack** — `/seo` implemented with copy buttons and character counts; add regional title patterns and description template with "based on N public videos" sourcing.
7. **Localisation** — German UI for Vienna/DACH SMBs; EUR and NGN pricing; local payment rails when paid tier launches.
8. **Public API / MCP** — Query regional trends programmatically.

---

## 4. Moat Strategy (Build in Order)

1. **Data history moat** — Daily regional snapshots accumulated from launch.
2. **Distribution moat** — Inside Digital Systems audience, Daybreak clients, Vienna SME network, weekly regional report habit loop.
3. **Trust moat** — Verified-data labelling, sources and timestamps on every panel, honest error/empty states.
4. **Community moat** — Opt-in regional/category creator leaderboards and local creator spotlights.
5. **Workflow moat** — Alerts, digests, exports, and API embedded in weekly creator routines.
6. **Localisation moat** — Language, pricing, payment, and support for underserved markets.

**Honest moat metrics:** Weekly returning users, report shares, alert subscribers, and saved competitor sets.
