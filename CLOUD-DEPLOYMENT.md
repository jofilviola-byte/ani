# ANI Cloud Edition — Railway, no Supabase

1. Extract the ZIP. Upload the extracted files (including railway.json and Dockerfile) to a private GitHub repository. Never upload your database, secrets or backups.
2. In Railway, create a project from that repository. Select the service and attach a persistent volume mounted at `/data` BEFORE registering accounts. Use one replica only. Railway hosting/volumes may cost money.
3. In service Variables set `ANI_DB=/data/ani.db`, `ANI_HOST=0.0.0.0`, `ANI_HTTPS=1`, `ANI_BACKUP_DIR=/data/backups`. Railway supplies PORT; do not override it unless necessary. Docker defaults already set the first three. Do not enable ANI_TRUST_PROXY without verifying the proxy strips spoofed headers.
4. Deploy. Health check `/healthz` should return {"ok":true}. In Settings > Networking generate a public domain. Open its HTTPS URL, register and test saving a farm. Redeploy and verify the record persists. Test GPS on your phone and grant location permission. The map needs internet and compatible WebGL.
5. Existing data: use ANI's JSON export and restore after creating a new account (records only, not passwords; restore appends). For a complete database migration, arrange a secure volume transfer while the old server is stopped; never commit ani.db to GitHub.

Optional variables: OPENAI_API_KEY, ANI_AI_MODEL, ANI_PRICE_FEED, ANI_SMTP_HOST, ANI_SMTP_PORT, ANI_SMTP_FROM, ANI_SMTP_USER, ANI_SMTP_PASSWORD. SMTP availability depends on hosting plan/network. See README for existing feature limitations.

Local use: python app.py (defaults to localhost and non-secure cookies unless environment variables override them). Docker cloud configuration uses Secure cookies and requires HTTPS. Do not expose the local HTTP server directly to the internet.

SQLite backups are written daily to /data/backups on the same volume; they are not disaster recovery. Export off-volume backups regularly. One instance only; no horizontal scaling. This is a pilot deployment, not a security-audited production service. Existing partial translations, push notifications and external integrations remain unchanged. GPS tracks device position, not live satellite imagery.
