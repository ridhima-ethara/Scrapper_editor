from __future__ import annotations

import asyncio
import os
from datetime import date, datetime
from decimal import Decimal

from bson import ObjectId
from pymongo import MongoClient

from pgdb import PostgresDocumentDB


COLLECTIONS = [
    "users",
    "login_attempts",
    "candidate_videos",
    "blacklisted_videos",
    "tasks",
    "bypass_requests",
    "prompt_revisions",
    "approved_videos",
    "audit_logs",
    "notifications",
    "settings",
    "categories",
]


def _json_safe(value):
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


async def main():
    mongo_url = os.environ.get("MONGO_URL")
    db_name = os.environ.get("DB_NAME")
    pg_dsn = (
        os.environ.get("DATABASE_URL")
        or os.environ.get("POSTGRES_DSN")
        or os.environ.get("POSTGRES_URL")
    )

    if not mongo_url or not db_name:
        raise RuntimeError("MONGO_URL and DB_NAME are required for migration")
    if not pg_dsn:
        raise RuntimeError("DATABASE_URL (or POSTGRES_DSN / POSTGRES_URL) is required for migration")

    mongo = MongoClient(mongo_url)
    source = mongo[db_name]
    target = PostgresDocumentDB(pg_dsn)
    await target.connect()

    try:
        for name in COLLECTIONS:
            collection = getattr(target, name)
            total = 0
            inserted = 0

            for doc in source[name].find({}):
                total += 1
                payload = _json_safe(doc)
                payload["_id"] = str(payload.get("_id") or payload.get("id"))
                if await collection.find_one({"_id": payload["_id"]}):
                    continue
                await collection.insert_one(payload)
                inserted += 1

            print(f"{name}: migrated {inserted}/{total}")
    finally:
        await target.close()
        mongo.close()


if __name__ == "__main__":
    asyncio.run(main())
