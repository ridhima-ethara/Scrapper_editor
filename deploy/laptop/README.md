# Laptop Public URL Setup

This mode serves the built React app and the FastAPI API from the same local
port, then exposes that port on a random public URL with Cloudflare Quick
Tunnel.

## What works

- Google Drive uploads
- yt-dlp downloads
- ffmpeg trimming
- the discovery cron job
- local PostgreSQL

## One-time prep

```bash
cd /Users/sagargupta/video\ platform/Scrapper_editor
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cd frontend
npm install --legacy-peer-deps
```

If `cloudflared` is not installed:

```bash
brew install cloudflare/cloudflare/cloudflared
```

## Start the app

```bash
cd /Users/sagargupta/video\ platform/Scrapper_editor
export DATABASE_URL='postgresql://sagargupta@localhost:5432/scrapper_editor'
export JWT_SECRET='replace-with-a-long-random-secret'
./scripts/start_laptop_public_app.sh
```

The backend will serve the API and the built frontend together on
`http://127.0.0.1:8000`.

## Open a random public URL

In a second terminal:

```bash
cd /Users/sagargupta/video\ platform/Scrapper_editor
./scripts/start_trycloudflare.sh
```

`cloudflared` will print a random HTTPS URL ending in `trycloudflare.com`.
Share that URL with your users.

## Notes

- Keep the laptop awake and connected to the internet.
- This is good for demos, pilots, and smaller teams.
- It is not a durable production setup for heavy concurrent video processing.
- The laptop script disables the discovery cron by default (`ENABLE_DISCOVERY_CRON=false`) to reduce YouTube rate limiting during public use.
- For reliable trims, configure YouTube cookies in Settings or point `YOUTUBE_COOKIES_FILE` at a valid local `cookies.txt`.
