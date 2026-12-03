# ANI Pro 3.0
Extract, run START-WINDOWS.bat or python app.py, then open http://127.0.0.1:8000. Stop old server first. To migrate, copy ani.db from v2 while both servers are stopped; keep a backup. No Python dependencies for local use.

New: farm selector (name-based), offline IndexedDB cache and queued edits with conflict prompts, basic Filipino/Bisaya navigation translations, password recovery and email verification via SMTP, device tokens, configurable JSON price feed, coordinate polygon area estimate, daily SQLite backups (14 days), JSON import and print. Existing AI and weather features retained. Offline data is stored unencrypted on the browser; use a trusted device. Offline sync requires reconnecting with the original account. Avoid duplicate farm names. JSON import appends records. Translation is partial. Background push handler exists but subscription and sending service are not implemented. Map uses external satellite links and coordinate input, not interactive map drawing. No live provider or hardware tested.

Environment variables: OPENAI_API_KEY, ANI_AI_MODEL; ANI_PRICE_FEED (trusted HTTPS JSON array of objects with name, price, unit, source, date YYYY-MM-DD, optional farm); ANI_SMTP_HOST, ANI_SMTP_PORT (587), ANI_SMTP_FROM, ANI_SMTP_USER, ANI_SMTP_PASSWORD. Email uses STARTTLS. Device POST /api/sensor with Authorization: Bearer TOKEN and JSON {"moisture":45,"temperature":28}. Tokens are displayed once. Revoke in Sensors. Backups in backups/; stop server before restoring a database file. For Docker mount /data and /app/backups persistently. Use HTTPS reverse proxy and ANI_HTTPS=1. Not production hardened; security review and browser tests required. No public deployment performed.


## Landing photography
Hero photo: John Lester Pantaleon, Pexels, https://www.pexels.com/photo/farmers-harvesting-rice-in-gigmoto-philippines-33778125/ . Remote image requires internet; dark green fallback is provided. Photo is not bundled.
