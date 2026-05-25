# AI Video Curation Platform

This repo now runs locally without any Emergent-hosted frontend or backend dependencies.

## Local Setup

### 1. Backend

Create a backend env file from the example:

```bash
cp backend/.env.example backend/.env
```

Install Python dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

If you have a Google Drive service-account JSON and YouTube cookies locally, you can either put `service_account.json` in the repo root or point the backend env at it explicitly:

```bash
GOOGLE_SERVICE_ACCOUNT_JSON_FILE=/absolute/path/to/service_account.json
YOUTUBE_COOKIES_FILE=cookies.txt
CORS_ORIGINS=http://localhost:3000
```

Start PostgreSQL locally and point `DATABASE_URL` at it. Then run the API:

```bash
cd backend
uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

### 2. Frontend

Create a frontend env file from the example:

```bash
cp frontend/.env.example frontend/.env
```

Install dependencies and start the app:

```bash
cd frontend
yarn install
yarn start
```

The frontend expects the backend at `http://localhost:8000` by default.

## Optional Mongo -> Postgres Migration

If you need to carry old Mongo data into the new PostgreSQL-backed backend:

```bash
source .venv/bin/activate
export MONGO_URL=...
export DB_NAME=...
export DATABASE_URL=...
python backend/migrate_mongo_to_postgres.py
```

## Notes

- YouTube cookies and Drive credentials are now stored encrypted at rest.
- The backend can seed Drive credentials from `GOOGLE_SERVICE_ACCOUNT_JSON`, `GOOGLE_SERVICE_ACCOUNT_JSON_FILE`, or an auto-detected repo-root `service_account.json`.
- Drive uploads now auto-resolve `T2AV Video links` as either a Shared Drive or a normal folder shared with the service-account email.
- The backend can seed YouTube cookies from `YOUTUBE_COOKIES_FILE` or `YOUTUBE_COOKIES_CONTENT`.
- The backend accepts all `localhost` / `127.0.0.1` dev origins automatically and can be pinned further with `CORS_ORIGINS`.
- The backend now uses PostgreSQL-backed document storage instead of MongoDB at runtime.
- Sourcing now enforces 1080p-class video, audio present, 48 kHz, non-live, non-Shorts, and non-animated unless explicitly requested.
