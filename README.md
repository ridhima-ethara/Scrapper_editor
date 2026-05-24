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
- The backend now uses PostgreSQL-backed document storage instead of MongoDB at runtime.
- Sourcing now enforces 1080p-class video, audio present, 48 kHz, non-live, non-Shorts, and non-animated unless explicitly requested.
