from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

import os as _os
_home = _os.path.expanduser("~")
_os.environ["PATH"] = f"/root/.deno/bin:{_home}/.deno/bin:{_os.environ.get('PATH', '')}"

from fastapi import FastAPI, APIRouter, HTTPException, Request, Response, Depends, UploadFile, File, Query
from fastapi.responses import StreamingResponse, FileResponse
from starlette.middleware.cors import CORSMiddleware
import os
import logging
import json
import uuid
import asyncio
import math
import subprocess
import tempfile
import re
from datetime import datetime, timezone, timedelta
from typing import Optional, List

from pgdb import PostgresDocumentDB
from auth import (
    hash_password, verify_password, create_access_token, create_refresh_token,
    get_current_user, require_role, check_brute_force, record_failed_attempt,
    clear_failed_attempts, seed_admin, get_jwt_secret
)
from models import (
    UserRegister, UserLogin, RoleUpdate, StatusUpdate,
    VideoDiscoveryRequest, TaskAssignRequest, VideoReviewAction, TrimRequest,
    MetadataForm, PromptSubmit, BypassRequest, QRReviewAction,
    ExportRequest, ServiceAccountUpload
)
from cron_job import VideoCronJob
from drive_utils import (
    download_video,
    trim_video_ffmpeg,
    upload_to_drive,
    upload_metadata_json,
    check_cookies_health,
    COOKIES_PATH,
    DRIVE_TARGET_NAME,
    probe_audio_sample_rate,
    resolve_drive_target,
    get_cookies_path,
    validate_cookies_content,
)
from grammar import check_text as grammar_check_text, summarize as grammar_summarize, close_client as grammar_close_client
from sourcing import (
    assess_video,
    is_text_relevant,
    is_text_risky,
    normalize_media_metadata,
    query_variants,
    query_negative_terms,
    requires_animation,
    risk_term_allowlist,
    score_text_relevance,
)
from secure_store import encrypt_json, encrypt_text, decrypt_json, decrypt_text

# PostgreSQL-backed document storage
postgres_dsn = (
    os.environ.get("DATABASE_URL")
    or os.environ.get("POSTGRES_DSN")
    or os.environ.get("POSTGRES_URL")
)
if not postgres_dsn:
    raise RuntimeError("DATABASE_URL (or POSTGRES_DSN / POSTGRES_URL) is required")

db = PostgresDocumentDB(postgres_dsn)

app = FastAPI()
api_router = APIRouter(prefix="/api")

# Cron job instance
cron_job = VideoCronJob(db)

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

DISCOVERY_SYNC_THRESHOLD = 200
DISCOVERY_MAX_RESULTS = 5000
DISCOVERY_MAX_QUERY_VARIANTS = 16
DISCOVERY_PER_QUERY_CAP = 250
DISCOVERY_QUERY_HEADROOM = 1.7
DISCOVERY_ENRICH_CONCURRENCY = 6
DISCOVERY_JOB_PROGRESS_EVERY = 25
DISCOVERY_EXPORT_CAP = 25000


def _cors_origins_from_env() -> list[str]:
    origins: list[str] = []
    for env_var in ("CORS_ORIGINS", "FRONTEND_URL", "FRONTEND_ORIGIN"):
        raw = (os.environ.get(env_var) or "").strip()
        if not raw:
            continue
        origins.extend(origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip())
    return list(dict.fromkeys(origins))


LOCAL_CORS_ORIGIN_REGEX = r"https?://(localhost|127\.0\.0\.1)(:\d+)?$"


def _env_flag(name: str, default: bool = False) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _cookie_settings() -> dict:
    same_site = (os.environ.get("COOKIE_SAMESITE") or "lax").strip().lower()
    if same_site not in {"lax", "strict", "none"}:
        same_site = "lax"
    secure = _env_flag("COOKIE_SECURE", default=(same_site == "none"))
    domain = (os.environ.get("COOKIE_DOMAIN") or "").strip() or None
    return {
        "httponly": True,
        "secure": secure,
        "samesite": same_site,
        "path": "/",
        "domain": domain,
    }


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    cookie_settings = _cookie_settings()
    response.set_cookie("access_token", access_token, max_age=86400, **cookie_settings)
    response.set_cookie("refresh_token", refresh_token, max_age=604800, **cookie_settings)


def _set_access_cookie(response: Response, access_token: str) -> None:
    cookie_settings = _cookie_settings()
    response.set_cookie("access_token", access_token, max_age=86400, **cookie_settings)


def _clear_auth_cookies(response: Response) -> None:
    cookie_settings = _cookie_settings()
    response.delete_cookie("access_token", path=cookie_settings["path"], domain=cookie_settings["domain"])
    response.delete_cookie("refresh_token", path=cookie_settings["path"], domain=cookie_settings["domain"])


def _resolve_frontend_build_dir() -> Optional[Path]:
    configured = (os.environ.get("FRONTEND_BUILD_DIR") or "").strip()
    candidates: list[Path] = []
    if configured:
        path = Path(configured).expanduser()
        if not path.is_absolute():
            path = (ROOT_DIR.parent / path).resolve()
        candidates.append(path)
    candidates.append((ROOT_DIR.parent / "frontend" / "build").resolve())

    for candidate in candidates:
        if candidate.exists() and (candidate / "index.html").exists():
            return candidate
    return None


def _resolve_frontend_response_path(frontend_dir: Path, requested_path: str) -> Path:
    safe_root = frontend_dir.resolve()
    normalized = (requested_path or "").lstrip("/")
    candidate = (safe_root / normalized).resolve() if normalized else (safe_root / "index.html")
    try:
        candidate.relative_to(safe_root)
    except ValueError:
        return safe_root / "index.html"
    if candidate.is_file():
        return candidate
    return safe_root / "index.html"

# ─────────── Helper: Current User Dependency ───────────
async def current_user_dep(request: Request):
    return await get_current_user(request, db)

async def admin_dep(request: Request):
    user = await get_current_user(request, db)
    return require_role("admin")(user)

async def tasker_dep(request: Request):
    user = await get_current_user(request, db)
    return require_role("admin", "tasker")(user)

async def qr_dep(request: Request):
    user = await get_current_user(request, db)
    return require_role("admin", "qr")(user)

# ─────────── Helper: Audit Log ───────────
async def log_audit(user_id: str, user_email: str, action: str, details: str = ""):
    await db.audit_logs.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "user_email": user_email,
        "action": action,
        "details": details,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })

# ─────────── Helper: Notifications ───────────
async def notify_user(user_id: str, *, kind: str, title: str, message: str, link: str = "", task_id: str = ""):
    """Push one notification onto a user's inbox.

    ``kind`` is a coarse category (task_approved, prompt_rejected, etc.) the UI
    uses to pick an icon / colour. ``link`` is the in-app route the user should
    land on when they click the notification.
    """
    if not user_id:
        return
    await db.notifications.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": str(user_id),
        "kind": kind,
        "title": title,
        "message": message,
        "link": link,
        "task_id": task_id,
        "read": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })


async def notify_role(role: str, *, kind: str, title: str, message: str, link: str = "", task_id: str = "", exclude_user_id: str = ""):
    """Broadcast a notification to every user that holds ``role``.

    Walks ``users`` once and fans out — fine for our scale (dozens of users).
    Skip ``exclude_user_id`` so we don't notify the actor who triggered the event.
    """
    cursor = db.users.find(
        {"$or": [{"role": role}, {"roles": role}], "status": "active"},
        {"_id": 1},
    )
    async for u in cursor:
        uid = str(u["_id"])
        if uid == str(exclude_user_id):
            continue
        await notify_user(uid, kind=kind, title=title, message=message, link=link, task_id=task_id)

# ─────────── Helper: Serialize MongoDB doc ───────────
def serialize_doc(doc):
    if doc is None:
        return None
    doc["_id"] = str(doc["_id"])
    return doc

def serialize_docs(docs):
    return [serialize_doc(d) for d in docs]


def _clamp_discovery_target(value: int) -> int:
    return max(1, min(int(value or 1), DISCOVERY_MAX_RESULTS))


def _discovery_query_limit(target: int) -> int:
    return min(DISCOVERY_MAX_QUERY_VARIANTS, max(4, math.ceil(target / 175)))


def _discovery_per_query(target: int, query_count: int) -> int:
    return min(
        DISCOVERY_PER_QUERY_CAP,
        max(25, math.ceil((target * DISCOVERY_QUERY_HEADROOM) / max(query_count, 1))),
    )


async def _create_discovery_job(body: VideoDiscoveryRequest, user: dict) -> dict:
    target = _clamp_discovery_target(body.max_results)
    query_limit = _discovery_query_limit(target)
    queries = query_variants(body.category, body.subcategory, body.description, limit=query_limit)
    job = {
        "id": str(uuid.uuid4()),
        "category": body.category,
        "subcategory": body.subcategory,
        "description": body.description,
        "requested_results": target,
        "discovered_count": 0,
        "processed_candidates": 0,
        "raw_candidates": 0,
        "queries_used": queries,
        "query_count": len(queries),
        "per_query": _discovery_per_query(target, len(queries)),
        "status": "queued",
        "created_by": user["_id"],
        "created_by_email": user.get("email", ""),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "completed_at": None,
        "error": "",
    }
    await db.discovery_jobs.insert_one(job)
    return job


async def _update_discovery_job(job_id: str, **fields) -> None:
    fields["updated_at"] = datetime.now(timezone.utc).isoformat()
    await db.discovery_jobs.update_one({"id": job_id}, {"$set": fields})


async def _build_candidate_document(
    *,
    video: dict,
    query: str,
    category: str,
    subcategory: str,
    description: str,
) -> dict | None:
    meta = await fetch_video_metadata(video["video_id"])
    if not meta:
        return None
    meta = normalize_media_metadata(meta)

    meta_description = " ".join(
        filter(
            None,
            [
                meta.get("description", "") or "",
                " ".join(meta.get("tags") or []),
                " ".join(meta.get("categories") or []),
            ],
        )
    )

    risky, _term = is_text_risky(
        meta.get("title") or video.get("title", ""),
        meta.get("channel") or meta.get("uploader") or video.get("channel_name", ""),
        meta_description,
        allow_animated=requires_animation(description, subcategory),
        allowed_terms=risk_term_allowlist(category, subcategory, description),
    )
    if risky:
        return None

    relevant, _reason = is_text_relevant(
        category,
        subcategory,
        description,
        meta.get("title") or video.get("title", ""),
        meta.get("channel") or meta.get("uploader") or video.get("channel_name", ""),
        meta_description,
        strict=True,
    )
    if not relevant:
        return None

    passed, _reason = assess_video(meta)
    if not passed:
        return None

    return {
        "video_id": video["video_id"],
        "youtube_url": meta.get("webpage_url") or video.get("youtube_url"),
        "title": meta.get("title") or video.get("title", ""),
        "channel_name": meta.get("channel") or meta.get("uploader") or video.get("channel_name", ""),
        "duration": int(meta.get("duration") or 0),
        "resolution": f"{int(meta.get('width') or 0)}x{int(meta.get('height') or 0)}",
        "fps": int(round(float(meta.get("fps") or 0))),
        "audio_sample_rate": int(meta.get("asr") or 0),
        "aspect_ratio": "16:9",
        "thumbnail_url": video.get("thumbnail_url") or (meta.get("thumbnail") or ""),
        "category": category,
        "subcategory": subcategory,
        "description": description,
        "status": "NEW",
        "discovered_by": "manual",
        "search_query": query,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


async def _run_discovery_pipeline(
    *,
    category: str,
    subcategory: str,
    description: str,
    max_results: int,
    user: dict,
    job_id: Optional[str] = None,
) -> dict:
    target = _clamp_discovery_target(max_results)
    query_limit = _discovery_query_limit(target)
    queries = query_variants(category, subcategory, description, limit=query_limit)
    allow_animated = requires_animation(description, subcategory)
    allowed_terms = risk_term_allowlist(category, subcategory, description)
    per_query = _discovery_per_query(target, len(queries))

    if job_id:
        await _update_discovery_job(
            job_id,
            status="running",
            queries_used=queries,
            query_count=len(queries),
            per_query=per_query,
        )

    raw_candidates: list[tuple[dict, str, int]] = []
    seen_ids: set[str] = set()
    neg_terms = query_negative_terms(category, subcategory, description)

    for query in queries:
        search_timeout = 45 if per_query <= 50 else 90
        results = await run_yt_search(query, max_results=per_query, timeout_seconds=search_timeout)
        for video in results:
            video_id = video.get("video_id")
            if not video_id or video_id in seen_ids:
                continue
            seen_ids.add(video_id)

            if await db.candidate_videos.find_one({"video_id": video_id}, {"_id": 1}):
                continue

            title_lower = (video.get("title") or "").lower()
            chan_lower = (video.get("channel_name") or "").lower()
            if any(t in title_lower or t in chan_lower for t in neg_terms):
                continue

            risky, _term = is_text_risky(
                video.get("title", ""),
                video.get("channel_name", ""),
                video.get("description", ""),
                allow_animated=allow_animated,
                allowed_terms=allowed_terms,
            )
            if risky:
                continue

            relevant, _reason = is_text_relevant(
                category,
                subcategory,
                description,
                video.get("title", ""),
                video.get("channel_name", ""),
                video.get("description", ""),
                strict=False,
            )
            if not relevant:
                continue

            relevance_score = score_text_relevance(
                category,
                subcategory,
                description,
                video.get("title", ""),
                video.get("channel_name", ""),
                video.get("description", ""),
            )
            raw_candidates.append((video, query, relevance_score))

        if job_id:
            await _update_discovery_job(job_id, raw_candidates=len(raw_candidates))

    raw_candidates.sort(key=lambda item: item[2], reverse=True)

    discovered = 0
    processed = 0

    for start in range(0, len(raw_candidates), DISCOVERY_ENRICH_CONCURRENCY):
        batch = raw_candidates[start:start + DISCOVERY_ENRICH_CONCURRENCY]
        batch_results = await asyncio.gather(
            *[
                _build_candidate_document(
                    video=video,
                    query=query,
                    category=category,
                    subcategory=subcategory,
                    description=description,
                )
                for video, query, _score in batch
            ],
            return_exceptions=True,
        )

        for candidate in batch_results:
            processed += 1
            if isinstance(candidate, Exception) or not candidate:
                continue
            try:
                await db.candidate_videos.insert_one(candidate)
                discovered += 1
            except Exception:
                continue

            if discovered >= target:
                break

        if job_id and (
            processed % DISCOVERY_JOB_PROGRESS_EVERY == 0
            or discovered >= target
            or start + len(batch) >= len(raw_candidates)
        ):
            await _update_discovery_job(
                job_id,
                status="running",
                discovered_count=discovered,
                processed_candidates=processed,
                raw_candidates=len(raw_candidates),
            )

        if discovered >= target:
            break

    details = f"Discovered {discovered} videos for {category}/{subcategory}"
    await log_audit(user["_id"], user["email"], "VIDEO_DISCOVERY", details)

    result = {
        "mode": "sync" if not job_id else "async",
        "discovered_count": discovered,
        "queries_used": queries,
        "requested_results": target,
        "processed_candidates": processed,
        "raw_candidates": len(raw_candidates),
    }

    if job_id:
        await _update_discovery_job(
            job_id,
            status="completed",
            discovered_count=discovered,
            processed_candidates=processed,
            raw_candidates=len(raw_candidates),
            completed_at=datetime.now(timezone.utc).isoformat(),
        )
        result["job_id"] = job_id

    return result


async def _run_discovery_job(job_id: str, body: VideoDiscoveryRequest, user: dict) -> None:
    try:
        await _run_discovery_pipeline(
            category=body.category,
            subcategory=body.subcategory,
            description=body.description,
            max_results=body.max_results,
            user=user,
            job_id=job_id,
        )
        await log_audit(
            user["_id"],
            user["email"],
            "VIDEO_DISCOVERY_JOB_COMPLETED",
            f"Completed queued discovery job {job_id} for {body.category}/{body.subcategory}",
        )
    except Exception as exc:
        logger.exception("Queued discovery job failed: %s", job_id)
        await _update_discovery_job(
            job_id,
            status="failed",
            error=str(exc)[:500],
            completed_at=datetime.now(timezone.utc).isoformat(),
        )


# ══════════════════════════════════════════════════════
#  AUTH ROUTES
# ══════════════════════════════════════════════════════

@api_router.post("/auth/register")
async def register(body: UserRegister, response: Response):
    email = body.email.strip().lower()
    if not email.endswith("@ethara.ai"):
        raise HTTPException(status_code=400, detail="Only @ethara.ai email addresses are allowed")
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    hashed = hash_password(body.password)
    user_doc = {
        "email": email,
        "password_hash": hashed,
        "name": body.name.strip(),
        "role": "pending",
        "roles": ["pending"],
        "status": "active",
        "tasks_completed": 0,
        "tasks_rejected": 0,
        "performance_score": 100,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    result = await db.users.insert_one(user_doc)
    user_id = str(result.inserted_id)
    access_token = create_access_token(user_id, email, "pending")
    refresh_token = create_refresh_token(user_id)
    _set_auth_cookies(response, access_token, refresh_token)
    await log_audit(user_id, email, "USER_REGISTERED", f"User {body.name} registered")
    return {"_id": user_id, "email": email, "name": body.name.strip(), "role": "pending", "status": "active"}

@api_router.post("/auth/login")
async def login(body: UserLogin, request: Request, response: Response):
    email = body.email.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    identifier = f"{client_ip}:{email}"
    await check_brute_force(db, identifier)
    user = await db.users.find_one({"email": email})
    if not user:
        await record_failed_attempt(db, identifier)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not verify_password(body.password, user["password_hash"]):
        await record_failed_attempt(db, identifier)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if user.get("status") == "inactive":
        raise HTTPException(status_code=403, detail="Account deactivated. Contact admin.")
    await clear_failed_attempts(db, identifier)
    user_id = str(user["_id"])
    access_token = create_access_token(user_id, email, user.get("role", "pending"))
    refresh_token = create_refresh_token(user_id)
    _set_auth_cookies(response, access_token, refresh_token)
    return {
        "_id": user_id, "email": email, "name": user.get("name", ""),
        "role": user.get("role", "pending"), "status": user.get("status", "active")
    }

@api_router.post("/auth/logout")
async def logout(response: Response):
    _clear_auth_cookies(response)
    return {"message": "Logged out"}

@api_router.get("/auth/me")
async def get_me(user=Depends(current_user_dep)):
    return user

@api_router.post("/auth/refresh")
async def refresh_token(request: Request, response: Response):
    import jwt as pyjwt
    token = request.cookies.get("refresh_token")
    if not token:
        raise HTTPException(status_code=401, detail="No refresh token")
    try:
        payload = pyjwt.decode(token, get_jwt_secret(), algorithms=["HS256"])
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user = await db.users.find_one({"_id": payload["sub"]})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        user_id = str(user["_id"])
        access_token = create_access_token(user_id, user["email"], user.get("role", "pending"))
        _set_access_cookie(response, access_token)
        return {"message": "Token refreshed"}
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Refresh token expired")
    except pyjwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")


# ══════════════════════════════════════════════════════
#  ADMIN: USER MANAGEMENT
# ══════════════════════════════════════════════════════

@api_router.get("/admin/users")
async def list_users(user=Depends(admin_dep)):
    users = await db.users.find({}, {"password_hash": 0}).to_list(1000)
    return serialize_docs(users)

@api_router.post("/admin/users/bulk-role")
async def bulk_assign_role(request: Request, user=Depends(admin_dep)):
    """Apply the same role set to many users in one shot.

    Body: ``{"user_ids": ["...", "..."], "roles": ["tasker", "qr"]}``.
    """
    body = await request.json()
    user_ids = body.get("user_ids") or []
    roles_in = body.get("roles") or []
    if not user_ids or not roles_in:
        raise HTTPException(status_code=400, detail="user_ids and roles are required")

    valid = {"admin", "tasker", "qr", "pending"}
    seen, normalised = [], []
    for r in roles_in:
        if r not in valid:
            raise HTTPException(status_code=400, detail=f"Invalid role: {r}")
        if r not in seen:
            seen.append(r)
            normalised.append(r)
    if not normalised:
        raise HTTPException(status_code=400, detail="At least one role is required")

    obj_ids = []
    for uid in user_ids:
        try:
            obj_ids.append(str(uid))
        except Exception:
            continue
    if not obj_ids:
        raise HTTPException(status_code=400, detail="No valid user_ids provided")

    result = await db.users.update_many(
        {"_id": {"$in": obj_ids}},
        {"$set": {"role": normalised[0], "roles": normalised}},
    )
    await log_audit(
        user["_id"], user["email"], "ROLE_BULK_ASSIGNED",
        f"Roles {normalised} applied to {result.modified_count}/{len(obj_ids)} users",
    )
    return {"modified": result.modified_count, "matched": result.matched_count, "roles": normalised}


@api_router.put("/admin/users/{user_id}/role")
async def update_user_role(user_id: str, body: RoleUpdate, user=Depends(admin_dep)):
    """Assign one OR multiple roles to a user.

    Accepts either:
      - ``{"role": "tasker"}``         — legacy single-role assignment
      - ``{"roles": ["tasker", "qr"]}``— new multi-role assignment

    Stores ``roles`` (list of allowed roles) and ``role`` (the user's
    currently-active role for dashboard view).
    """
    valid = {"admin", "tasker", "qr", "pending"}

    if body.roles is not None:
        # New multi-role path. Dedupe + preserve order.
        seen = []
        for r in body.roles:
            if r not in valid:
                raise HTTPException(status_code=400, detail=f"Invalid role: {r}")
            if r not in seen:
                seen.append(r)
        if not seen:
            raise HTTPException(status_code=400, detail="At least one role is required")
        new_roles = seen
        # If the previously active role is still in the new set, keep it; otherwise
        # default to the first listed role.
        target_user = await db.users.find_one({"_id": user_id})
        if not target_user:
            raise HTTPException(status_code=404, detail="User not found")
        current_active = target_user.get("role")
        active = current_active if current_active in new_roles else new_roles[0]
    elif body.role is not None:
        if body.role not in valid:
            raise HTTPException(status_code=400, detail="Invalid role")
        new_roles = [body.role]
        active = body.role
    else:
        raise HTTPException(status_code=400, detail="Provide 'role' or 'roles'")

    result = await db.users.update_one(
        {"_id": user_id},
        {"$set": {"role": active, "roles": new_roles}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    target = await db.users.find_one({"_id": user_id})
    await log_audit(
        user["_id"], user["email"], "ROLE_ASSIGNED",
        f"Roles {new_roles} (active={active}) assigned to {target['email']}",
    )
    return {"message": "Roles updated", "roles": new_roles, "role": active}


@api_router.post("/auth/switch-role")
async def switch_role(request: Request, response: Response, user=Depends(current_user_dep)):
    """Switch the caller's active dashboard role.

    The user can only switch into a role they've been granted (i.e. one of
    ``user.roles``). The new role is persisted on the user doc and a fresh
    access token is issued so subsequent role-gated requests work.
    """
    body = await request.json()
    new_role = body.get("role")
    allowed = user.get("roles") or [user.get("role")]
    if new_role not in allowed:
        raise HTTPException(status_code=403, detail="You don't have that role")

    await db.users.update_one({"_id": user["_id"]}, {"$set": {"role": new_role}})
    access_token = create_access_token(user["_id"], user["email"], new_role)
    _set_access_cookie(response, access_token)
    await log_audit(user["_id"], user["email"], "ROLE_SWITCHED", f"Switched active role to {new_role}")
    return {"message": "Role switched", "role": new_role, "roles": allowed}

@api_router.put("/admin/users/{user_id}/status")
async def update_user_status(user_id: str, body: StatusUpdate, user=Depends(admin_dep)):
    if body.status not in ["active", "inactive"]:
        raise HTTPException(status_code=400, detail="Invalid status")
    result = await db.users.update_one({"_id": user_id}, {"$set": {"status": body.status}})
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    await log_audit(user["_id"], user["email"], "USER_STATUS_CHANGED", f"User {user_id} status changed to {body.status}")
    return {"message": f"Status updated to {body.status}"}

@api_router.put("/admin/users/{user_id}/password")
async def reset_user_password(user_id: str, request: Request, user=Depends(admin_dep)):
    body = await request.json()
    new_password = body.get("password", "")
    if len(new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    hashed = hash_password(new_password)
    result = await db.users.update_one({"_id": user_id}, {"$set": {"password_hash": hashed}})
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    target_user = await db.users.find_one({"_id": user_id})
    await log_audit(user["_id"], user["email"], "PASSWORD_RESET", f"Password reset for {target_user['email']}")
    return {"message": "Password updated"}


# ══════════════════════════════════════════════════════
#  ADMIN: DASHBOARD METRICS
# ══════════════════════════════════════════════════════

@api_router.get("/admin/metrics")
async def get_dashboard_metrics(user=Depends(admin_dep)):
    total_users = await db.users.count_documents({})
    active_users = await db.users.count_documents({"status": "active"})
    role_dist = {}
    for role in ["admin", "tasker", "qr", "pending"]:
        role_dist[role] = await db.users.count_documents({"role": role})

    total_videos = await db.candidate_videos.count_documents({})
    approved_videos = await db.candidate_videos.count_documents({"status": "APPROVED"})
    rejected_videos = await db.candidate_videos.count_documents({"status": "REJECTED"})
    blacklisted_videos = await db.blacklisted_videos.count_documents({})
    pending_videos = await db.candidate_videos.count_documents({"status": {"$in": ["NEW", "IN_REVIEW"]}})

    total_tasks = await db.tasks.count_documents({})
    completed_tasks = await db.tasks.count_documents({"status": "APPROVED"})
    pending_tasks = await db.tasks.count_documents({"status": {"$in": ["IN_PROGRESS", "SUBMITTED", "SBQ_TASK"]}})

    return {
        "user_metrics": {
            "total": total_users,
            "active": active_users,
            "role_distribution": role_dist
        },
        "dataset_metrics": {
            "total_videos": total_videos,
            "approved": approved_videos,
            "rejected": rejected_videos,
            "blacklisted": blacklisted_videos,
            "pending": pending_videos
        },
        "productivity": {
            "total_tasks": total_tasks,
            "completed": completed_tasks,
            "pending": pending_tasks
        },
        "cron_status": cron_job.get_stats()
    }


# ══════════════════════════════════════════════════════
#  ADMIN: SUBMISSIONS VIEW
# ══════════════════════════════════════════════════════

@api_router.get("/admin/submissions")
async def get_submissions(status: str = "APPROVED", user=Depends(admin_dep)):
    if status == "BLACKLISTED":
        items = await db.blacklisted_videos.find({}, {"_id": 0}).to_list(500)
        return items
    tasks = await db.tasks.find({"status": status}).to_list(500)
    return serialize_docs(tasks)


# ══════════════════════════════════════════════════════
#  VIDEO DISCOVERY ENGINE
# ══════════════════════════════════════════════════════

@api_router.post("/videos/discover")
async def discover_videos(body: VideoDiscoveryRequest, user=Depends(admin_dep)):
    target = _clamp_discovery_target(body.max_results)
    if target > DISCOVERY_SYNC_THRESHOLD:
        job = await _create_discovery_job(body, user)
        asyncio.create_task(_run_discovery_job(job["id"], body, user))
        await log_audit(
            user["_id"],
            user["email"],
            "VIDEO_DISCOVERY_QUEUED",
            f"Queued discovery job {job['id']} for {body.category}/{body.subcategory} ({target} requested)",
        )
        return {
            "mode": "async",
            "job_id": job["id"],
            "status": job["status"],
            "target_results": target,
            "queries_used": job["queries_used"],
            "query_count": job["query_count"],
            "per_query": job["per_query"],
            "message": "Large discovery request queued. Poll the job status for progress.",
        }

    return await _run_discovery_pipeline(
        category=body.category,
        subcategory=body.subcategory,
        description=body.description,
        max_results=target,
        user=user,
    )


@api_router.get("/videos/discover/jobs/{job_id}")
async def get_discovery_job(job_id: str, user=Depends(admin_dep)):
    job = await db.discovery_jobs.find_one({"id": job_id}, {"_id": 0})
    if not job:
        raise HTTPException(status_code=404, detail="Discovery job not found")
    return job

@api_router.get("/videos/candidates")
async def list_candidate_videos(
    status: Optional[str] = None,
    category: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
    user=Depends(current_user_dep)
):
    query = {}
    if status:
        query["status"] = status
    if category:
        query["category"] = category
    skip = (page - 1) * limit
    total = await db.candidate_videos.count_documents(query)
    videos = await db.candidate_videos.find(query, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    return {"videos": videos, "total": total, "page": page, "limit": limit}

@api_router.get("/videos/categories")
async def get_categories(user=Depends(current_user_dep)):
    """Return pre-seeded categories from the categories collection."""
    cats = await db.categories.find({}, {"_id": 0}).to_list(200)
    if cats:
        return cats
    # Fallback: derive the category list in Python from candidate_videos.
    videos = await db.candidate_videos.find({}, {"_id": 0}).to_list(5000)
    seen = set()
    derived = []
    for video in videos:
        key = (
            video.get("category", ""),
            video.get("subcategory", ""),
            video.get("description", ""),
        )
        if key in seen:
            continue
        seen.add(key)
        derived.append({
            "category": key[0],
            "subcategory": key[1],
            "description": key[2],
        })
    return derived


def generate_search_queries(category: str, subcategory: str, description: str) -> list:
    """Backward-compatible alias for the shared sourcing query builder."""
    return query_variants(category, subcategory, description, limit=4)


def _yt_env() -> dict:
    import os as _os
    _home = _os.path.expanduser("~")
    env = _os.environ.copy()
    env["PATH"] = f"/root/.deno/bin:{_home}/.deno/bin:{env.get('PATH', '')}"
    return env


async def run_yt_search(query: str, max_results: int = 5, timeout_seconds: int = 45) -> list:
    from drive_utils import resolve_bin
    ytdlp = resolve_bin("yt-dlp")
    if not ytdlp:
        logger.error("yt-dlp binary not found — search disabled")
        return []
    cmd = [
        ytdlp,
        f"ytsearch{max_results}:{query}",
        "--dump-json",
        "--no-download",
        "--flat-playlist",
        "--no-warnings",
        "--quiet"
    ]
    cookies = get_cookies_path()
    if cookies:
        cmd.extend(["--cookies", cookies])
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            env=_yt_env(),
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_seconds)
        results = []
        for line in stdout.decode().strip().split('\n'):
            if line.strip():
                try:
                    data = json.loads(line)
                    # Handle thumbnails array
                    thumb = ""
                    thumbnails = data.get("thumbnails", [])
                    if thumbnails:
                        thumb = thumbnails[-1].get("url", "")
                    if not thumb:
                        thumb = data.get("thumbnail", "")
                    if not thumb and data.get("id"):
                        thumb = f"https://i.ytimg.com/vi/{data['id']}/hqdefault.jpg"

                    vid = {
                        "video_id": data.get("id", ""),
                        "youtube_url": data.get("url", data.get("webpage_url", f"https://www.youtube.com/watch?v={data.get('id', '')}")),
                        "title": data.get("title", ""),
                        "channel_name": data.get("channel", data.get("uploader", "")),
                        "description": data.get("description", "") or "",
                        "duration": data.get("duration", 0) or 0,
                        "resolution": f"{data.get('width', 0) or 0}x{data.get('height', 0) or 0}",
                        "fps": data.get("fps", 0) or 0,
                        "audio_sample_rate": data.get("asr", 0) or 0,
                        "aspect_ratio": data.get("aspect_ratio", "16:9"),
                        "thumbnail_url": thumb,
                    }
                    if vid["video_id"]:
                        results.append(vid)
                except json.JSONDecodeError:
                    continue
        return results
    except asyncio.TimeoutError:
        logger.error(f"yt-dlp search timed out for: {query}")
        return []
    except Exception as e:
        logger.error(f"yt-dlp search error: {e}")
        return []


async def fetch_video_metadata(video_id: str) -> dict | None:
    """Fetch full yt-dlp metadata for the shared manual-discovery pipeline."""
    from drive_utils import resolve_bin

    ytdlp = resolve_bin("yt-dlp")
    if not ytdlp:
        logger.error("yt-dlp binary not found — metadata enrichment disabled")
        return None

    cmd = [
        ytdlp,
        f"https://www.youtube.com/watch?v={video_id}",
        "--dump-json",
        "--no-download",
        "--no-warnings",
        "--quiet",
        "--skip-download",
    ]
    cookies = get_cookies_path()
    if cookies:
        cmd.extend(["--cookies", cookies])

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            env=_yt_env(),
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
        payload = stdout.decode().strip()
        if not payload:
            logger.debug("Metadata enrichment empty for %s: %s", video_id, stderr.decode()[:200])
            return None
        for line in payload.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
        return None
    except asyncio.TimeoutError:
        logger.error("yt-dlp metadata timed out for: %s", video_id)
        return None
    except Exception as e:
        logger.error("yt-dlp metadata error for %s: %s", video_id, e)
        return None


# ══════════════════════════════════════════════════════
#  TASK ASSIGNMENT ENGINE
# ══════════════════════════════════════════════════════

@api_router.post("/tasks/assign")
async def assign_task(body: TaskAssignRequest, user=Depends(tasker_dep)):
    query = {
        "category": body.category,
        "subcategory": body.subcategory,
        "status": "NEW"
    }
    video = await db.candidate_videos.find_one_and_update(
        query,
        {"$set": {
            "status": "IN_REVIEW",
            "locked_by": user["_id"],
            "locked_at": datetime.now(timezone.utc).isoformat()
        }},
        return_document=True
    )
    if not video:
        raise HTTPException(status_code=404, detail="No available videos for this category")

    task_doc = {
        "id": str(uuid.uuid4()),
        "video_id": video["video_id"],
        "youtube_url": video["youtube_url"],
        "title": video.get("title", ""),
        "channel_name": video.get("channel_name", ""),
        "thumbnail_url": video.get("thumbnail_url", ""),
        "duration": video.get("duration", 0),
        "resolution": video.get("resolution", ""),
        "fps": video.get("fps", 0),
        "category": body.category,
        "subcategory": body.subcategory,
        "description": body.description,
        "tasker_id": user["_id"],
        "tasker_name": user.get("name", ""),
        "tasker_email": user.get("email", ""),
        "status": "IN_PROGRESS",
        "step": "REVIEW",
        "trim_start": None,
        "trim_end": None,
        "trimmed_duration": None,
        "drive_link": None,
        "drive_file_id": None,
        "topic": "",
        "prompt": "",
        "style": "Precise",
        "linter_result": None,
        "bypass_requested": False,
        "bypass_status": None,
        "qr_remarks": "",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    await db.tasks.insert_one(task_doc)
    await log_audit(user["_id"], user["email"], "TASK_ASSIGNED", f"Task assigned for video {video['video_id']}")
    task_doc.pop("_id", None)
    return task_doc

@api_router.get("/tasks/my")
async def get_my_tasks(status: Optional[str] = None, user=Depends(tasker_dep)):
    query = {"tasker_id": user["_id"]}
    if status:
        query["status"] = status
    tasks = await db.tasks.find(query, {"_id": 0}).sort("updated_at", -1).to_list(100)
    return tasks

@api_router.get("/tasks/{task_id}")
async def get_task(task_id: str, user=Depends(current_user_dep)):
    task = await db.tasks.find_one({"id": task_id}, {"_id": 0})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


# ══════════════════════════════════════════════════════
#  TASKER WORKFLOW
# ══════════════════════════════════════════════════════

# Step 1: Video Review (approve/reject)
@api_router.post("/tasks/{task_id}/review")
async def review_video(task_id: str, body: VideoReviewAction, user=Depends(tasker_dep)):
    task = await db.tasks.find_one({"id": task_id, "tasker_id": user["_id"]})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if body.action == "approve":
        await db.tasks.update_one({"id": task_id}, {"$set": {
            "step": "TRIM",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }})
        await db.candidate_videos.update_one({"video_id": task["video_id"]}, {"$set": {"status": "APPROVED"}})
        await log_audit(user["_id"], user["email"], "VIDEO_APPROVED", f"Video {task['video_id']} approved")
        return {"message": "Video approved. Set trim points and save to download the clip."}

    elif body.action == "reject":
        await db.tasks.update_one({"id": task_id}, {"$set": {
            "status": "REJECTED",
            "step": "REJECTED",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }})
        await db.candidate_videos.update_one({"video_id": task["video_id"]}, {"$set": {"status": "REJECTED"}})
        await db.blacklisted_videos.insert_one({
            "video_id": task["video_id"],
            "youtube_url": task["youtube_url"],
            "title": task.get("title", ""),
            "reason": body.reject_reason or "Unknown",
            "comment": body.reject_comment or "",
            "rejected_by": user["email"],
            "rejected_at": datetime.now(timezone.utc).isoformat()
        })
        await log_audit(user["_id"], user["email"], "VIDEO_REJECTED", f"Video {task['video_id']} rejected: {body.reject_reason}")
        return {"message": "Video rejected and blacklisted"}

    raise HTTPException(status_code=400, detail="Invalid action")

async def _background_download(task_id, video_id, youtube_url):
    """Background task to download video after approval."""
    try:
        logger.info(f"Starting background download for task {task_id}, video {video_id}")
        await db.tasks.update_one({"id": task_id}, {"$set": {"download_status": "downloading"}})
        local_path = await download_video(video_id, youtube_url)
        if local_path:
            await db.tasks.update_one({"id": task_id}, {"$set": {
                "download_status": "completed",
                "local_path": local_path,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }})
            logger.info(f"Background download complete for task {task_id}: {local_path}")
        else:
            await db.tasks.update_one({"id": task_id}, {"$set": {
                "download_status": "failed",
                "updated_at": datetime.now(timezone.utc).isoformat()
            }})
            logger.error(f"Background download failed for task {task_id}")
    except Exception as e:
        logger.error(f"Background download error for {task_id}: {e}")
        await db.tasks.update_one({"id": task_id}, {"$set": {"download_status": "failed"}})

@api_router.get("/tasks/{task_id}/download-status")
async def get_download_status(task_id: str, user=Depends(current_user_dep)):
    # First check if task exists, then get specific fields
    task_exists = await db.tasks.find_one({"id": task_id}, {"_id": 1})
    if not task_exists:
        raise HTTPException(status_code=404, detail="Task not found")
    task = await db.tasks.find_one({"id": task_id}, {"_id": 0, "download_status": 1, "local_path": 1})
    return {"download_status": task.get("download_status", "pending") if task else "pending", "has_local": bool(task.get("local_path")) if task else False}

# Step 2: Video Trimming — downloads only the trimmed section to cache (NO Drive upload)
@api_router.post("/tasks/{task_id}/trim")
async def trim_video(task_id: str, body: TrimRequest, user=Depends(tasker_dep)):
    task = await db.tasks.find_one({"id": task_id, "tasker_id": user["_id"]})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    trimmed_duration = body.trim_end - body.trim_start
    if trimmed_duration < 8 or trimmed_duration > 15:
        raise HTTPException(status_code=400, detail="Trimmed duration must be 8-15 seconds")

    await db.tasks.update_one({"id": task_id}, {"$set": {
        "trim_start": body.trim_start,
        "trim_end": body.trim_end,
        "trimmed_duration": trimmed_duration,
        "download_status": "downloading",
        "download_error": "",
        "drive_link": None,
        "drive_file_id": None,
        "step": "METADATA",
        "updated_at": datetime.now(timezone.utc).isoformat()
    }})
    await log_audit(user["_id"], user["email"], "VIDEO_TRIMMED", f"Task {task_id}: {body.trim_start}s - {body.trim_end}s")

    # Background: download trimmed section to cache ONLY (no Drive upload yet)
    asyncio.create_task(_background_section_download(
        task_id, task["video_id"], task["youtube_url"],
        body.trim_start, body.trim_end
    ))

    return {"message": "Trim saved. Downloading trimmed clip...", "trimmed_duration": trimmed_duration}

@api_router.get("/tasks/{task_id}/drive-status")
async def get_drive_upload_status(task_id: str, user=Depends(current_user_dep)):
    task = await db.tasks.find_one({"id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return {
        "drive_link": task.get("drive_link"),
        "download_status": task.get("download_status"),
        "has_cached_video": bool(task.get("trimmed_path")),
        "ready": task.get("download_status") == "completed"
    }

# Serve cached trimmed video for preview
@api_router.get("/tasks/{task_id}/video")
async def serve_trimmed_video(task_id: str, user=Depends(current_user_dep)):
    task = await db.tasks.find_one({"id": task_id})
    if not task or not task.get("trimmed_path"):
        raise HTTPException(status_code=404, detail="Trimmed video not available yet")
    file_path = task["trimmed_path"]
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Video file not found on disk")
    from fastapi.responses import FileResponse
    return FileResponse(file_path, media_type="video/mp4", filename=f"trim_{task.get('video_id','clip')}.mp4")

async def _background_section_download(task_id, video_id, youtube_url, trim_start, trim_end):
    """Download full video (with retry strategies), then FFmpeg-cut to trimmed section.
    Cached locally — Drive upload happens on submit."""
    try:
        logger.info(f"[Task {task_id}] Starting download+trim for {video_id} ({trim_start}s-{trim_end}s)")

        # Step 1: Download full video (with cache + fallback strategies)
        full_path = await download_video(video_id, youtube_url)
        if not full_path:
            logger.error(f"[Task {task_id}] Download failed for {video_id}")
            await db.tasks.update_one({"id": task_id}, {"$set": {
                "download_status": "failed",
                "download_error": "yt-dlp could not fetch this video. This is usually a YouTube rate limit (HTTP 429) or missing/expired cookies.",
            }})
            return

        logger.info(f"[Task {task_id}] Downloaded: {full_path}")

        # Step 2: FFmpeg trim
        trimmed_path = await trim_video_ffmpeg(full_path, task_id, video_id, trim_start, trim_end)
        if trimmed_path:
            # Probe the trimmed file so we store the REAL audio sample rate and
            # the workspace UI can show it. Trim forces 48 kHz, so this should
            # always come back 48000 — but probing makes it a verified fact.
            actual_asr = await probe_audio_sample_rate(trimmed_path)
            await db.tasks.update_one({"id": task_id}, {"$set": {
                "download_status": "completed",
                "trimmed_path": trimmed_path,
                "audio_sample_rate": actual_asr,
                "download_error": "",
            }})
            logger.info(f"[Task {task_id}] Trim complete: {trimmed_path} (audio={actual_asr} Hz)")
        else:
            logger.error(f"[Task {task_id}] FFmpeg trim failed")
            await db.tasks.update_one({"id": task_id}, {"$set": {
                "download_status": "failed",
                "download_error": "FFmpeg could not create the trimmed preview clip from the downloaded video.",
            }})

    except Exception as e:
        logger.error(f"[Task {task_id}] Download/trim error: {e}")
        await db.tasks.update_one({"id": task_id}, {"$set": {
            "download_status": "failed",
            "download_error": str(e)[:300],
        }})

# Step 3: Metadata Form
@api_router.post("/tasks/{task_id}/metadata")
async def save_metadata(task_id: str, body: MetadataForm, user=Depends(tasker_dep)):
    task = await db.tasks.find_one({"id": task_id, "tasker_id": user["_id"]})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    # If the prompt changed since QC was last run, invalidate the cached
    # linter result so the tasker is forced through QC again.
    update_set = {
        "topic": body.topic,
        "prompt": body.prompt,
        "resolution": body.resolution,
        "fps": body.fps,
        "style": body.style,
        "video_file": task.get("video_id", ""),
        "duration_seconds": task.get("trimmed_duration", 0),
        "step": "PROMPT_QC",
        "updated_at": datetime.now(timezone.utc).isoformat()
    }

    # If the saved prompt differs from the snapshot that was last QC'd, clear
    # the cached linter_result so the tasker must run QC again before submit.
    prev_linter = task.get("linter_result") or {}
    if prev_linter.get("prompt_snapshot") not in (None, body.prompt):
        update_set["linter_result"] = None

    await db.tasks.update_one({"id": task_id}, {"$set": update_set})
    await log_audit(user["_id"], user["email"], "METADATA_SAVED", f"Task {task_id} metadata saved")
    return {"message": "Metadata saved", "linter_invalidated": update_set.get("linter_result") is None and bool(prev_linter)}

# Step 4: Prompt Linter Check
@api_router.post("/tasks/{task_id}/lint")
async def lint_prompt(task_id: str, body: PromptSubmit, user=Depends(tasker_dep)):
    task = await db.tasks.find_one({"id": task_id, "tasker_id": user["_id"]})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    errors = []
    # Word count validation (5-180 words)
    words = body.prompt.split()
    if len(words) < 5:
        errors.append({"type": "WORD_LIMIT", "message": f"Prompt too short ({len(words)} words). Minimum 5 words required."})
    if len(words) > 180:
        errors.append({"type": "WORD_LIMIT", "message": f"Prompt exceeds 180 word limit ({len(words)} words)"})

    # Heuristic checks (capitalization, placeholders, etc.)
    errors.extend(run_prompt_linter(body.prompt))

    # Real grammar / spelling / punctuation check via LanguageTool API
    gram = await grammar_check_text(body.prompt, max_issues=20)
    if gram.get("error"):
        # Service unreachable — log it but don't silently pass the prompt.
        logger.warning("Grammar service error during lint task=%s: %s", task_id, gram["error"])
        errors.append({"type": "GRAMMAR", "message": f"Grammar service unavailable: {gram['error']}"})
    else:
        errors.extend(gram.get("issues", []))
        if gram.get("issues"):
            logger.info(
                "Lint task=%s grammar summary: %s",
                task_id, grammar_summarize(gram["issues"])
            )

    passed = len(errors) == 0
    # Snapshot the prompt that was just checked. On submit we'll compare
    # this against the task's current prompt; any mismatch forces a re-run
    # of QC so taskers can't sneak edits through after passing the gate.
    linter_result = {
        "passed": passed,
        "errors": errors,
        "prompt_snapshot": body.prompt,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }

    await db.tasks.update_one({"id": task_id}, {"$set": {
        "prompt": body.prompt,
        "linter_result": linter_result,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }})
    return linter_result

def run_prompt_linter(prompt: str) -> list:
    """Lightweight heuristic checks — runs in addition to (not instead of)
    the LanguageTool grammar service.
    """
    errors = []
    if not prompt or not prompt.strip():
        errors.append({"type": "PROMPT_QUALITY", "message": "Prompt cannot be empty"})
        return errors

    if not prompt[0].isupper():
        errors.append({"type": "GRAMMAR", "message": "Prompt should start with a capital letter"})
    if not prompt.strip().endswith('.'):
        errors.append({"type": "PUNCTUATION", "message": "Prompt should end with a period"})

    words = prompt.split()
    if len(words) < 5:
        errors.append({"type": "PROMPT_QUALITY", "message": "Prompt is too short. Minimum 5 words required."})

    gibberish_patterns = ["lorem ipsum", "test test", "asdf", "placeholder", "todo", "xxx", "yyy"]
    prompt_lower = prompt.lower()
    for pattern in gibberish_patterns:
        if pattern in prompt_lower:
            errors.append({"type": "PROMPT_QUALITY", "message": f"Prompt contains placeholder text: '{pattern}'"})

    if re.search(r'(.)\1{3,}', prompt):
        errors.append({"type": "SPELLING", "message": "Prompt contains repeated characters"})

    if len(set(words)) < 3:
        errors.append({"type": "PROMPT_QUALITY", "message": "Prompt lacks meaningful variety in words"})

    return errors


# Step 5: Bypass Request
@api_router.post("/tasks/{task_id}/bypass")
async def request_bypass(task_id: str, body: BypassRequest, user=Depends(tasker_dep)):
    task = await db.tasks.find_one({"id": task_id, "tasker_id": user["_id"]})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    bypass_doc = {
        "id": str(uuid.uuid4()),
        "task_id": task_id,
        "tasker_id": user["_id"],
        "tasker_email": user["email"],
        "reason": body.reason,
        "comments": body.comments,
        "status": "PENDING",
        "reviewed_by": None,
        "review_remarks": "",
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    await db.bypass_requests.insert_one(bypass_doc)
    await db.tasks.update_one({"id": task_id}, {"$set": {
        "bypass_requested": True,
        "bypass_status": "PENDING",
        "updated_at": datetime.now(timezone.utc).isoformat()
    }})
    await log_audit(user["_id"], user["email"], "BYPASS_REQUESTED", f"Task {task_id}: {body.reason}")
    # Fan out to all QR users so the request appears in their bell immediately.
    await notify_role(
        "qr",
        kind="bypass_requested",
        title="Bypass request pending",
        message=f"{user['email']} requested a linter bypass — reason: {body.reason}",
        link="/bypass-queue",
        task_id=task_id,
        exclude_user_id=user["_id"],
    )
    bypass_doc.pop("_id", None)
    return bypass_doc

# Step 6: Submit Task — uploads to Drive + saves metadata to MongoDB
@api_router.post("/tasks/{task_id}/submit")
async def submit_task(task_id: str, user=Depends(tasker_dep)):
    task = await db.tasks.find_one({"id": task_id, "tasker_id": user["_id"]})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    linter = task.get("linter_result")
    bypass_status = task.get("bypass_status")
    if not linter or (not linter.get("passed") and bypass_status != "APPROVED"):
        raise HTTPException(status_code=400, detail="Cannot submit: linter checks must pass or bypass must be approved")

    # Stale-QC guard: if the prompt changed after the last QC run, force a re-check.
    snapshot = linter.get("prompt_snapshot")
    if snapshot is not None and snapshot != task.get("prompt", ""):
        raise HTTPException(
            status_code=400,
            detail="Prompt was edited after the last QC run. Please run Prompt QC again before submitting.",
        )

    if not task.get("prompt") or not task.get("topic"):
        raise HTTPException(status_code=400, detail="Cannot submit: prompt and topic are required")

    word_count = len(task.get("prompt", "").split())
    if word_count < 5:
        raise HTTPException(status_code=400, detail=f"Prompt too short ({word_count} words). Minimum 5 words required.")
    if word_count > 180:
        raise HTTPException(status_code=400, detail=f"Prompt exceeds 180 word limit ({word_count} words)")

    # Require cached trimmed video
    trimmed_path = task.get("trimmed_path")
    if not trimmed_path or not os.path.exists(trimmed_path):
        raise HTTPException(status_code=400, detail="Cannot submit: trimmed video not found. Please trim the video first.")

    # Mark the task SUBMITTED IMMEDIATELY so the HTTP response returns within
    # ~50 ms. Drive uploads (video + metadata JSON) happen in a background
    # task so a slow Google API call can't tie up the FastAPI worker for
    # 60+ seconds. Previously this was the single biggest source of "long
    # blocking request" timeouts on the production deploy.
    video_id = task.get("video_id", "")
    update_fields = {
        "status": "SUBMITTED",
        "step": "QR_REVIEW",
        "word_count": word_count,
        "video_file": video_id,
        "duration_seconds": task.get("trimmed_duration", 0),
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "drive_upload_status": "pending",
    }
    await db.tasks.update_one({"id": task_id}, {"$set": update_fields})

    # Schedule Drive uploads + audit + notification in the background.
    asyncio.create_task(_background_finalise_submission(
        task_id=task_id,
        tasker_id=str(user["_id"]),
        tasker_email=user["email"],
        tasker_name=user.get("name", ""),
        word_count=word_count,
    ))
    return {"message": "Task submitted for QR review", "drive_link": None, "background_upload": True}


async def _background_finalise_submission(*, task_id: str, tasker_id: str, tasker_email: str, tasker_name: str, word_count: int):
    """Run the heavy work (Drive upload + metadata snapshot + notifications)
    AFTER the submit HTTP response has returned.

    Any failure here is logged and persisted onto the task as
    ``drive_upload_status`` so the admin can see exactly which submissions
    still need the Drive copy uploaded.
    """
    try:
        task = await db.tasks.find_one({"id": task_id})
        if not task:
            logger.error(f"[Submit-bg {task_id}] Task vanished before background finalise ran")
            return
        trimmed_path = task.get("trimmed_path") or ""
        video_id = task.get("video_id", "")
        trim_s = int(task.get("trim_start", 0))
        trim_e = int(task.get("trim_end", 0))
        filename = f"{video_id}_trim_{trim_s}s_{trim_e}s.mp4"

        drive_link = None
        drive_file_id = None
        try:
            if trimmed_path and os.path.exists(trimmed_path):
                drive_file_id, drive_link = await upload_to_drive(db, trimmed_path, filename)
        except Exception as e:
            logger.error(f"[Submit-bg {task_id}] Drive video upload failed: {e}")

        # Update task with the result of the video upload
        await db.tasks.update_one({"id": task_id}, {"$set": {
            "drive_link": drive_link,
            "drive_file_id": drive_file_id,
            "drive_upload_status": "completed" if drive_link else "failed",
        }})

        # JSON metadata snapshot (per-submission backup)
        linter = (task.get("linter_result") or {})
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", tasker_name or tasker_email.split("@")[0]) or "tasker"
        metadata_filename = f"{safe_name}__{task_id}.json"
        metadata_payload = {
            "task_id": task_id,
            "candidate": {"name": tasker_name, "email": tasker_email, "user_id": tasker_id},
            "video": {
                "video_id": video_id,
                "youtube_url": task.get("youtube_url", ""),
                "title": task.get("title", ""),
                "channel_name": task.get("channel_name", ""),
                "resolution": task.get("resolution", ""),
                "fps": task.get("fps", 0),
                "audio_sample_rate": task.get("audio_sample_rate", 0),
                "duration_seconds": task.get("trimmed_duration", 0),
                "trim_start": task.get("trim_start"),
                "trim_end": task.get("trim_end"),
            },
            "categorisation": {
                "category": task.get("category", ""),
                "subcategory": task.get("subcategory", ""),
                "description": task.get("description", ""),
            },
            "inputs": {
                "topic": task.get("topic", ""),
                "prompt": task.get("prompt", ""),
                "style": task.get("style", ""),
                "word_count": word_count,
            },
            "qc": {
                "linter_passed": bool(linter.get("passed")),
                "bypass_status": task.get("bypass_status"),
                "prompt_snapshot": linter.get("prompt_snapshot"),
                "checked_at": linter.get("checked_at"),
            },
            "storage": {"drive_video_link": drive_link, "drive_video_file_id": drive_file_id},
            "timestamps": {
                "submitted_at": task.get("submitted_at"),
                "exported_at": datetime.now(timezone.utc).isoformat(),
            },
        }
        metadata_file_id, metadata_link = await upload_metadata_json(db, metadata_payload, metadata_filename)
        if metadata_link:
            await db.tasks.update_one({"id": task_id}, {"$set": {
                "metadata_drive_link": metadata_link,
                "metadata_drive_file_id": metadata_file_id,
            }})

        await log_audit(tasker_id, tasker_email, "TASK_SUBMITTED",
                        f"Task {task_id} submitted (bg). Drive: {drive_link or 'failed'} | meta: {metadata_link or 'failed'}")
        await notify_role(
            "qr",
            kind="new_submission",
            title="New task for review",
            message=f"{tasker_email} submitted “{task.get('title') or video_id}” for QR review.",
            link="/review-queue",
            task_id=task_id,
        )
    except Exception as e:
        logger.error(f"[Submit-bg {task_id}] crashed: {e}")
        await db.tasks.update_one({"id": task_id}, {"$set": {"drive_upload_status": "failed"}})

# Retrim: Go back to TRIM step
@api_router.post("/tasks/{task_id}/retrim")
async def retrim_video(task_id: str, user=Depends(tasker_dep)):
    task = await db.tasks.find_one({"id": task_id, "tasker_id": user["_id"]})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    await db.tasks.update_one({"id": task_id}, {"$set": {
        "step": "TRIM",
        "trim_start": None, "trim_end": None, "trimmed_duration": None,
        "drive_link": None, "drive_file_id": None, "trimmed_path": None,
        "topic": "", "prompt": "", "linter_result": None,
        "bypass_requested": False, "bypass_status": None,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }})
    await log_audit(user["_id"], user["email"], "RETRIM_REQUESTED", f"Task {task_id} sent back to trim step")
    return {"message": "Task sent back to trim step"}

# Reject/Skip task mid-flow
@api_router.post("/tasks/{task_id}/reject-task")
async def reject_task_midflow(task_id: str, request: Request, user=Depends(tasker_dep)):
    body = await request.json()
    reason = body.get("reason", "Tasker rejected")
    comment = body.get("comment", "")
    task = await db.tasks.find_one({"id": task_id, "tasker_id": user["_id"]})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    await db.tasks.update_one({"id": task_id}, {"$set": {
        "status": "REJECTED_BY_TASKER",
        "step": "REJECTED",
        "reject_reason": reason,
        "reject_comment": comment,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }})
    await db.candidate_videos.update_one({"video_id": task["video_id"]}, {"$set": {"status": "REJECTED"}})
    await db.blacklisted_videos.insert_one({
        "video_id": task["video_id"],
        "youtube_url": task.get("youtube_url", ""),
        "title": task.get("title", ""),
        "reason": f"Tasker rejected: {reason}",
        "comment": comment,
        "rejected_by": user["email"],
        "rejected_at": datetime.now(timezone.utc).isoformat()
    })
    await log_audit(user["_id"], user["email"], "TASK_REJECTED_MIDFLOW", f"Task {task_id}: {reason}")
    return {"message": "Task rejected"}

# Auto-assign next task after submission
@api_router.post("/tasks/auto-next")
async def auto_next_task(body: TaskAssignRequest, user=Depends(tasker_dep)):
    """Auto-assign next available task for the same category."""
    video = await db.candidate_videos.find_one_and_update(
        {"category": body.category, "subcategory": body.subcategory, "status": "NEW"},
        {"$set": {"status": "IN_REVIEW", "locked_by": user["_id"], "locked_at": datetime.now(timezone.utc).isoformat()}},
        return_document=True
    )
    if not video:
        return {"task": None, "message": "No more videos available for this category"}
    task_doc = {
        "id": str(uuid.uuid4()),
        "video_id": video["video_id"],
        "youtube_url": video["youtube_url"],
        "title": video.get("title", ""),
        "channel_name": video.get("channel_name", ""),
        "thumbnail_url": video.get("thumbnail_url", ""),
        "duration": video.get("duration", 0),
        "resolution": video.get("resolution", ""),
        "fps": video.get("fps", 0),
        "category": body.category,
        "subcategory": body.subcategory,
        "description": body.description,
        "tasker_id": user["_id"],
        "tasker_name": user.get("name", ""),
        "tasker_email": user.get("email", ""),
        "status": "IN_PROGRESS",
        "step": "REVIEW",
        "trim_start": None, "trim_end": None, "trimmed_duration": None,
        "drive_link": None, "drive_file_id": None,
        "topic": "", "prompt": "", "style": "Precise",
        "linter_result": None,
        "bypass_requested": False, "bypass_status": None,
        "qr_remarks": "",
        "video_file": "", "duration_seconds": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    await db.tasks.insert_one(task_doc)
    task_doc.pop("_id", None)
    return {"task": task_doc, "message": "Next task assigned"}

# Relevance validation for task submission# Relevance validation for task submission
# NOTE: The "prompt keyword overlap with subcategory" rule was removed — it
# was producing false negatives even with stem-prefix matching (e.g. a
# perfectly valid prompt about "vehicle crashing into barrier" wouldn't
# overlap with the subcategory token "impacts/collisions" in some cases).
# Taskers are human reviewers; relevance is judged downstream at QR review.
# This endpoint now only enforces hard gates that have a deterministic answer.
@api_router.post("/tasks/{task_id}/validate-relevance")
async def validate_relevance(task_id: str, user=Depends(tasker_dep)):
    """Pre-submission validation. Returns hard-gate failures only."""
    task = await db.tasks.find_one({"id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    issues = []

    # Duplicate video usage — same clip already approved on another task
    dup = await db.tasks.count_documents({
        "video_id": task.get("video_id"),
        "status": "APPROVED",
        "id": {"$ne": task_id},
    })
    if dup > 0:
        issues.append({"type": "DUPLICATE", "message": "This video has already been approved in another task."})

    # Duration must be inside the 8-15 s window
    dur = task.get("trimmed_duration", 0)
    if dur and (dur < 8 or dur > 15):
        issues.append({"type": "DURATION", "message": f"Trimmed duration {dur:.1f}s is outside 8-15s range."})

    # Cached clip must exist on disk
    if not task.get("trimmed_path") or not os.path.exists(task.get("trimmed_path", "")):
        issues.append({"type": "VIDEO", "message": "Trimmed video not cached. Please trim and download first."})
    else:
        # MANDATORY: audio sample rate must be exactly 48 kHz.
        # We probe the actual file on disk so a stale DB value can't sneak through.
        asr = await probe_audio_sample_rate(task["trimmed_path"])
        if asr != 48000:
            issues.append({
                "type": "AUDIO_SAMPLE_RATE",
                "message": (
                    f"Audio sample rate must be 48 kHz — detected {asr} Hz. "
                    "Re-trim the video to regenerate the clip with the correct audio."
                ),
            })

    return {"issues": issues, "passed": len(issues) == 0}

# QR Grammar Check — uses LanguageTool HTTP API (Java-free, more reliable than local jar)
@api_router.post("/qr/grammar-check")
async def grammar_check(request: Request, user=Depends(qr_dep)):
    body = await request.json()
    prompt_text = body.get("prompt", "")
    if not prompt_text:
        raise HTTPException(status_code=400, detail="No prompt text provided")

    result = await grammar_check_text(prompt_text, max_issues=20)
    if result.get("error"):
        # Surface the failure instead of silently passing.
        logger.warning("QR grammar check service error: %s", result["error"])

    return {
        "passed": result.get("passed", False),
        "total": result.get("total", 0),
        "issues": result.get("issues", []),
        "summary": grammar_summarize(result.get("issues", [])),
        "error": result.get("error"),
    }


# Diagnostic: confirms the grammar backend (LanguageTool API) is reachable.
@api_router.get("/admin/grammar-health")
async def grammar_health(user=Depends(admin_dep)):
    probe = "This is a test sentance with a typo."
    result = await grammar_check_text(probe)
    healthy = result.get("error") is None and result.get("total", 0) > 0
    return {
        "healthy": healthy,
        "probe": probe,
        "detected_issues": result.get("total", 0),
        "summary": grammar_summarize(result.get("issues", [])),
        "error": result.get("error"),
    }


# ══════════════════════════════════════════════════════
#  QR REVIEW
# ══════════════════════════════════════════════════════

@api_router.get("/qr/tasks")
async def get_qr_tasks(status: Optional[str] = "SUBMITTED", q: Optional[str] = None, user=Depends(qr_dep)):
    """List tasks for the QR review queue.

    Optional ``q`` parameter performs a case-insensitive substring search
    across the tasker's name and email so QRs can quickly pull up all
    tasks from a specific member.
    """
    query = {"status": status}
    if q:
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"tasker_name": rx}, {"tasker_email": rx}]
    tasks = await db.tasks.find(query, {"_id": 0}).sort("submitted_at", -1).to_list(200)
    return tasks

@api_router.post("/qr/tasks/{task_id}/review")
async def qr_review_task(task_id: str, body: QRReviewAction, user=Depends(qr_dep)):
    task = await db.tasks.find_one({"id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if body.action == "approve":
        # QR may edit prompt / topic / style before approving. We persist
        # the edits onto the task so the approved_videos record below
        # reflects the corrected values.
        edits_applied = []
        edit_set = {}
        if body.prompt is not None and body.prompt.strip() and body.prompt != task.get("prompt"):
            edit_set["prompt"] = body.prompt
            edits_applied.append("prompt")
        if body.topic is not None and body.topic != task.get("topic"):
            edit_set["topic"] = body.topic
            edits_applied.append("topic")
        if body.style is not None and body.style != task.get("style"):
            edit_set["style"] = body.style
            edits_applied.append("style")
        if edit_set:
            edit_set["qr_edited"] = True
            edit_set["qr_edited_at"] = datetime.now(timezone.utc).isoformat()
            await db.tasks.update_one({"id": task_id}, {"$set": edit_set})
            # Refresh in-memory task so the approved record uses the new values.
            task = {**task, **edit_set}

        await db.tasks.update_one({"id": task_id}, {"$set": {
            "status": "APPROVED",
            "step": "COMPLETE",
            "qr_reviewer_id": user["_id"],
            "qr_reviewer_email": user["email"],
            "qr_remarks": body.remarks,
            "prompt_qc_status": "APPROVED",
            "task_qc_status": "APPROVED",
            "approved_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat()
        }})
        # Save full approved video record
        approved_record = {
            "task_id": task_id,
            "video_id": task.get("video_id", ""),
            "video_file": task.get("video_id", ""),
            "youtube_url": task.get("youtube_url", ""),
            "title": task.get("title", ""),
            "category": task.get("category", ""),
            "subcategory": task.get("subcategory", ""),
            "description": task.get("description", ""),
            "topic": task.get("topic", ""),
            "prompt": task.get("prompt", ""),
            "style": task.get("style", ""),
            "word_count": len(task.get("prompt", "").split()),
            "duration_seconds": task.get("trimmed_duration", 0),
            "resolution": task.get("resolution", ""),
            "fps": task.get("fps", 0),
            "trim_start": task.get("trim_start", 0),
            "trim_end": task.get("trim_end", 0),
            "drive_link": task.get("drive_link", ""),
            "drive_file_id": task.get("drive_file_id", ""),
            "tasker_id": task.get("tasker_id", ""),
            "tasker_email": task.get("tasker_email", ""),
            "qr_reviewer_email": user["email"],
            "prompt_qc_status": "APPROVED",
            "task_qc_status": "APPROVED",
            "approved_at": datetime.now(timezone.utc).isoformat()
        }
        await db.approved_videos.insert_one(approved_record)
        await db.users.update_one({"_id": task["tasker_id"]}, {"$inc": {"tasks_completed": 1}})
        audit_msg = f"Task {task_id} approved, saved to approved_videos"
        if edits_applied:
            audit_msg += f" (QR edits: {', '.join(edits_applied)})"
        await log_audit(user["_id"], user["email"], "TASK_APPROVED", audit_msg)
        # Notify the original tasker that their submission was approved.
        await notify_user(
            task.get("tasker_id"),
            kind="task_approved",
            title="Task approved",
            message=f"Your submission for “{task.get('title') or task.get('video_id', '')}” was approved by {user['email']}.",
            link="/my-tasks",
            task_id=task_id,
        )
        return {"message": "Task approved", "edits_applied": edits_applied}

    elif body.action == "reject_prompt":
        if not body.remarks:
            raise HTTPException(status_code=400, detail="Remarks required for rejection")
        await db.tasks.update_one({"id": task_id}, {"$set": {
            "status": "SBQ_TASK",
            "step": "PROMPT_QC",
            "qr_reviewer_id": user["_id"],
            "qr_reviewer_email": user["email"],
            "qr_remarks": body.remarks,
            "linter_result": None,
            "bypass_requested": False,
            "bypass_status": None,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }})
        await db.prompt_revisions.insert_one({
            "task_id": task_id,
            "previous_prompt": task.get("prompt", ""),
            "rejected_by": user["email"],
            "remarks": body.remarks,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        await db.users.update_one({"_id": task["tasker_id"]}, {"$inc": {"tasks_rejected": 1}})
        await log_audit(user["_id"], user["email"], "PROMPT_REJECTED", f"Task {task_id} prompt rejected: {body.remarks}")
        await notify_user(
            task.get("tasker_id"),
            kind="prompt_issue",
            title="Prompt needs revision",
            message=f"QR returned your task for prompt fixes: {body.remarks}",
            link=f"/workspace?task={task_id}",
            task_id=task_id,
        )
        return {"message": "Prompt rejected, sent back to tasker"}

    elif body.action == "reject_video":
        if not body.remarks:
            raise HTTPException(status_code=400, detail="Remarks required for rejection")
        await db.tasks.update_one({"id": task_id}, {"$set": {
            "status": "REJECTED",
            "step": "REJECTED",
            "qr_reviewer_id": user["_id"],
            "qr_reviewer_email": user["email"],
            "qr_remarks": body.remarks,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }})
        await db.blacklisted_videos.insert_one({
            "video_id": task["video_id"],
            "youtube_url": task["youtube_url"],
            "title": task.get("title", ""),
            "reason": body.remarks,
            "rejected_by": user["email"],
            "rejected_at": datetime.now(timezone.utc).isoformat()
        })
        await db.candidate_videos.update_one({"video_id": task["video_id"]}, {"$set": {"status": "BLACKLISTED"}})
        await db.users.update_one({"_id": task["tasker_id"]}, {"$inc": {"tasks_rejected": 1}})
        await log_audit(user["_id"], user["email"], "VIDEO_REJECTED_QR", f"Task {task_id} video rejected: {body.remarks}")
        await notify_user(
            task.get("tasker_id"),
            kind="task_rejected",
            title="Task rejected",
            message=f"QR rejected the video for this task: {body.remarks}",
            link="/my-tasks",
            task_id=task_id,
        )
        return {"message": "Video rejected and blacklisted"}

    elif body.action == "send_to_self":
        # The QR re-assigns the task to themselves and reopens it as an SBQ
        # rework so they can fix the prompt / metadata in the tasker workspace.
        await db.tasks.update_one({"id": task_id}, {"$set": {
            "status": "SBQ_TASK",
            "step": "METADATA",
            "tasker_id": str(user["_id"]),
            "tasker_email": user["email"],
            "tasker_name": user.get("name", ""),
            "qr_reviewer_id": user["_id"],
            "qr_reviewer_email": user["email"],
            "qr_remarks": body.remarks or "Picked up by QR for rework",
            "linter_result": None,
            "bypass_requested": False,
            "bypass_status": None,
            "self_assigned_by_qr": True,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }})
        await log_audit(
            user["_id"], user["email"], "TASK_SENT_TO_SELF",
            f"Task {task_id} reassigned to {user['email']} for rework",
        )
        await notify_user(
            user["_id"],
            kind="task_self_assigned",
            title="Task assigned to you",
            message="You picked up this task for rework. Open the workspace to continue.",
            link=f"/workspace?task={task_id}",
            task_id=task_id,
        )
        return {"message": "Task assigned to you for rework", "link": f"/workspace?task={task_id}"}

    raise HTTPException(status_code=400, detail="Invalid action")


# ══════════════════════════════════════════════════════
#  NOTIFICATIONS  (one inbox per user)
# ══════════════════════════════════════════════════════

@api_router.get("/notifications")
async def list_notifications(limit: int = 30, user=Depends(current_user_dep)):
    """Return the current user's most recent notifications + unread count."""
    items = await db.notifications.find(
        {"user_id": str(user["_id"])}, {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    unread = await db.notifications.count_documents({"user_id": str(user["_id"]), "read": False})
    return {"items": items, "unread": unread}


@api_router.post("/notifications/{notif_id}/read")
async def mark_notification_read(notif_id: str, user=Depends(current_user_dep)):
    res = await db.notifications.update_one(
        {"id": notif_id, "user_id": str(user["_id"])},
        {"$set": {"read": True}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"message": "Marked read"}


@api_router.post("/notifications/read-all")
async def mark_all_read(user=Depends(current_user_dep)):
    res = await db.notifications.update_many(
        {"user_id": str(user["_id"]), "read": False},
        {"$set": {"read": True}},
    )
    return {"marked": res.modified_count}


# ══════════════════════════════════════════════════════
#  BYPASS QUEUE
# ══════════════════════════════════════════════════════

@api_router.get("/bypass/pending")
async def get_pending_bypasses(user=Depends(qr_dep)):
    bypasses = await db.bypass_requests.find({"status": "PENDING"}, {"_id": 0}).to_list(100)
    return bypasses

@api_router.post("/bypass/{bypass_id}/review")
async def review_bypass(bypass_id: str, action: str = Query(...), remarks: str = Query(""), user=Depends(qr_dep)):
    bypass = await db.bypass_requests.find_one({"id": bypass_id})
    if not bypass:
        raise HTTPException(status_code=404, detail="Bypass request not found")

    new_status = "APPROVED" if action == "approve" else "REJECTED"
    await db.bypass_requests.update_one({"id": bypass_id}, {"$set": {
        "status": new_status,
        "reviewed_by": user["email"],
        "review_remarks": remarks,
        "reviewed_at": datetime.now(timezone.utc).isoformat()
    }})
    await db.tasks.update_one({"id": bypass["task_id"]}, {"$set": {
        "bypass_status": new_status,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }})
    await log_audit(user["_id"], user["email"], f"BYPASS_{new_status}", f"Bypass {bypass_id} for task {bypass['task_id']}")
    return {"message": f"Bypass {new_status.lower()}"}


# ══════════════════════════════════════════════════════
#  PERFORMANCE ANALYTICS
# ══════════════════════════════════════════════════════

@api_router.get("/analytics/taskers")
async def get_tasker_analytics(user=Depends(qr_dep)):
    taskers = await db.users.find({"role": "tasker"}, {"password_hash": 0}).to_list(200)
    analytics = []
    for tasker in taskers:
        tid = str(tasker["_id"])
        assigned = await db.tasks.count_documents({"tasker_id": tid})
        submitted = await db.tasks.count_documents({"tasker_id": tid, "status": {"$in": ["SUBMITTED", "APPROVED"]}})
        prompt_rejections = await db.tasks.count_documents({"tasker_id": tid, "status": "SBQ_TASK"})
        video_rejections = await db.tasks.count_documents({"tasker_id": tid, "status": "REJECTED"})
        approved = await db.tasks.count_documents({"tasker_id": tid, "status": "APPROVED"})
        approval_rate = (approved / submitted * 100) if submitted > 0 else 0
        analytics.append({
            "tasker_id": tid,
            "name": tasker.get("name", ""),
            "email": tasker.get("email", ""),
            "tasks_assigned": assigned,
            "tasks_submitted": submitted,
            "prompt_rejections": prompt_rejections,
            "video_rejections": video_rejections,
            "approval_rate": round(approval_rate, 1),
            "status": tasker.get("status", "active")
        })
    return analytics


# ══════════════════════════════════════════════════════
#  EXPORT SYSTEM
# ══════════════════════════════════════════════════════

@api_router.post("/export")
async def export_data(body: ExportRequest, user=Depends(admin_dep)):
    import pandas as pd
    import io

    tasks = await db.tasks.find({"status": "APPROVED"}, {"_id": 0}).to_list(5000)
    if not tasks:
        raise HTTPException(status_code=404, detail="No approved tasks to export")

    rows = []
    for t in tasks:
        rows.append({
            "candidate_email": t.get("tasker_email", ""),
            "item_id": t.get("id", ""),
            "category": t.get("category", ""),
            "sub_category": t.get("subcategory", ""),
            "description": t.get("description", ""),
            "youtube_link": t.get("youtube_url", ""),
            "topic": t.get("topic", ""),
            "drive_link": t.get("drive_link", ""),
            "prompt": t.get("prompt", ""),
            "video_file": t.get("video_id", ""),
            "duration_seconds": t.get("trimmed_duration", ""),
            "resolution": t.get("resolution", ""),
            "fps": t.get("fps", ""),
            "task_qc_status": t.get("status", ""),
            "word_count": len(t.get("prompt", "").split()) if t.get("prompt") else 0,
            "style": t.get("style", ""),
            "qr_remarks": t.get("qr_remarks", ""),
        })

    df = pd.DataFrame(rows)
    output = io.BytesIO()

    if body.format == "xlsx":
        df.to_excel(output, index=False, engine='openpyxl')
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"export_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.xlsx"
    else:
        output.write(df.to_csv(index=False).encode())
        media_type = "text/csv"
        filename = f"export_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"

    output.seek(0)
    await log_audit(user["_id"], user["email"], "EXPORT_GENERATED", f"Exported {len(rows)} records as {body.format}")
    return StreamingResponse(output, media_type=media_type, headers={"Content-Disposition": f"attachment; filename={filename}"})


@api_router.get("/export/candidate-videos")
async def export_candidate_videos(
    format: str = "xlsx",
    category: Optional[str] = None,
    subcategory: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 0,
    sampling: str = "all",
    user=Depends(admin_dep),
):
    """Export discovered candidate videos with optional filters + sampling."""
    import io
    from collections import defaultdict
    import pandas as pd

    fmt = (format or "xlsx").lower().strip()
    if fmt not in {"csv", "xlsx"}:
        raise HTTPException(status_code=400, detail="Format must be csv or xlsx")

    sampling_mode = (sampling or "all").lower().strip()
    if sampling_mode not in {"all", "balanced"}:
        raise HTTPException(status_code=400, detail="Sampling must be all or balanced")

    target = max(0, min(int(limit or 0), DISCOVERY_EXPORT_CAP))
    query = {}
    if category:
        query["category"] = category
    if subcategory:
        query["subcategory"] = subcategory
    if status and status.upper() != "ALL":
        query["status"] = status.upper()

    fetch_limit = target if target > 0 else DISCOVERY_EXPORT_CAP
    cands = await db.candidate_videos.find(query, {"_id": 0}).sort("created_at", -1).to_list(fetch_limit)

    if not cands:
        raise HTTPException(status_code=404, detail="No candidate videos discovered yet")

    if sampling_mode == "balanced":
        target_size = target or len(cands)
        buckets = defaultdict(list)
        for v in cands:
            buckets[(v.get("category"), v.get("subcategory"))].append(v)

        picked = []
        pair_keys = sorted(buckets.keys())
        while len(picked) < target_size:
            progress = False
            for key in pair_keys:
                if len(picked) >= target_size:
                    break
                if buckets[key]:
                    picked.append(buckets[key].pop(0))
                    progress = True
            if not progress:
                break
    else:
        picked = cands[:target] if target else cands

    rows = [{
        "Category": v.get("category"),
        "Subcategory": v.get("subcategory"),
        "Subcategory Description": v.get("description"),
        "Title": v.get("title"),
        "Channel": v.get("channel_name"),
        "YouTube URL": v.get("youtube_url"),
        "Video ID": v.get("video_id"),
        "Duration (sec)": v.get("duration"),
        "Resolution": v.get("resolution"),
        "FPS": v.get("fps"),
        "Audio Sample Rate (Hz)": v.get("audio_sample_rate"),
        "Aspect Ratio": v.get("aspect_ratio"),
        "Status": v.get("status"),
        "Discovered At": v.get("created_at"),
        "Search Query": v.get("search_query"),
    } for v in picked]

    df = pd.DataFrame(rows).sort_values(by=["Category", "Subcategory", "Channel"], kind="stable")
    summary_df = df.groupby(["Category", "Subcategory"]).size().reset_index(name="Count")

    output = io.BytesIO()
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    base_name = f"youtube_candidates_{timestamp}"
    if fmt == "xlsx":
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="YouTube Links", index=False)
            summary_df.to_excel(writer, sheet_name="Coverage Summary", index=False)
            for sheet_name, frame in [("YouTube Links", df), ("Coverage Summary", summary_df)]:
                ws = writer.sheets[sheet_name]
                for i, col in enumerate(frame.columns, 1):
                    max_len = max([len(str(col))] + [len(str(v)) for v in frame[col].head(200).tolist()])
                    ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(max_len + 2, 60)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"{base_name}.xlsx"
    else:
        output.write(df.to_csv(index=False).encode())
        media_type = "text/csv"
        filename = f"{base_name}.csv"
    output.seek(0)

    await log_audit(
        user["_id"], user["email"], "CANDIDATE_EXPORT",
        f"Exported {len(rows)} candidate links as {fmt} ({sampling_mode} sampling)",
    )
    return StreamingResponse(
        output,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ══════════════════════════════════════════════════════
#  AUDIT LOGS
# ══════════════════════════════════════════════════════

@api_router.get("/audit-logs")
async def get_audit_logs(limit: int = 50, user=Depends(admin_dep)):
    logs = await db.audit_logs.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(limit)
    return logs


# ══════════════════════════════════════════════════════
#  GOOGLE DRIVE (Service Account)
# ══════════════════════════════════════════════════════

@api_router.post("/drive/setup")
async def setup_drive(body: ServiceAccountUpload, user=Depends(admin_dep)):
    try:
        await db.settings.update_one(
            {"key": "google_drive_service_account"},
            {"$set": {
                "key": "google_drive_service_account",
                "value": None,
                "value_encrypted": encrypt_json(body.service_account_json),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }},
            upsert=True
        )
        await log_audit(user["_id"], user["email"], "DRIVE_SETUP", "Google Drive service account configured")
        return {"message": "Google Drive service account configured"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/drive/status")
async def drive_status(user=Depends(admin_dep)):
    setting = await db.settings.find_one({"key": "google_drive_service_account"})
    cookies_health = await check_cookies_health()
    configured = bool(setting and (setting.get("value_encrypted") or setting.get("value")))
    target = await db.settings.find_one({"key": "drive_root_target"})
    if configured and not target:
        try:
            service = await get_drive_service()
            if service:
                await resolve_drive_target(db, service)
                target = await db.settings.find_one({"key": "drive_root_target"})
        except Exception as exc:
            logger.warning("Drive target resolution failed during status check: %s", exc)
    return {
        "drive_configured": configured,
        "configured": configured,
        "target_name": (target or {}).get("name") or DRIVE_TARGET_NAME,
        "target_kind": (target or {}).get("kind") or "unresolved",
        "cookies": cookies_health
    }


# ══════════════════════════════════════════════════════
#  YOUTUBE COOKIES MANAGEMENT
# ══════════════════════════════════════════════════════

@api_router.post("/cookies/upload")
async def upload_cookies(request: Request, user=Depends(admin_dep)):
    """Upload cookies.txt content for YouTube downloads."""
    body = await request.json()
    content = body.get("content", "")
    if not content or len(content) < 50:
        raise HTTPException(status_code=400, detail="Invalid cookies content. Must be Netscape format cookies.txt")

    # Defensive validation BEFORE writing the file — reject obviously broken
    # uploads so a stale file can't keep silently breaking yt-dlp downloads.
    from drive_utils import validate_cookies_content
    info = validate_cookies_content(content)
    if not info["valid"]:
        raise HTTPException(status_code=400, detail=info["message"])

    # Save to file
    with open(COOKIES_PATH, 'w') as f:
        f.write(content)

    # Store backup in DB
    await db.settings.update_one(
        {"key": "youtube_cookies"},
        {"$set": {
            "key": "youtube_cookies",
            "content": None,
            "content_encrypted": encrypt_text(content),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True
    )

    await log_audit(user["_id"], user["email"], "COOKIES_UPLOADED", "YouTube cookies.txt uploaded")

    # Fast content-based health check (no yt-dlp invocation, can't hang).
    health = await check_cookies_health()
    return {"message": "Cookies uploaded", "health": health}

@api_router.get("/cookies/status")
async def cookies_status(user=Depends(admin_dep)):
    """Check if cookies are configured and healthy (content-based, fast)."""
    health = await check_cookies_health()
    return health


@api_router.post("/cookies/probe")
async def cookies_deep_probe(user=Depends(admin_dep)):
    """Optional live yt-dlp probe to confirm cookies still authenticate.

    Capped at 12 seconds so a stale cookies file can't hang the admin UI.
    """
    from drive_utils import probe_cookies_with_ytdlp
    return await probe_cookies_with_ytdlp(timeout_seconds=12)


@api_router.get("/health/system")
async def system_health(user=Depends(admin_dep)):
    """One-stop system health for the platform's external dependencies.

    Returns whether ffmpeg/ffprobe/yt-dlp binaries are installed, the cookies
    state, and whether the Drive service account is configured. Surfaces
    silent infra issues (most common: ffmpeg / yt-dlp wiped by a container
    reset). Path-agnostic — works in both preview and production.
    """
    from drive_utils import resolve_bin
    ffmpeg_path = resolve_bin("ffmpeg")
    ffprobe_path = resolve_bin("ffprobe")
    ytdlp_path = resolve_bin("yt-dlp")

    async def _version(path: str, args: list) -> str:
        if not path:
            return ""
        try:
            proc = await asyncio.create_subprocess_exec(
                path, *args,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=5)
            return (out.decode().splitlines() or [""])[0]
        except Exception:
            return ""

    ffmpeg_version = await _version(ffmpeg_path, ["-version"]) if ffmpeg_path else ""
    ytdlp_version = await _version(ytdlp_path, ["--version"]) if ytdlp_path else ""

    drive_sa = await db.settings.find_one({"key": "google_drive_service_account"})
    drive_target = await db.settings.find_one({"key": "drive_root_target"})
    if drive_sa and not drive_target:
        try:
            service = await get_drive_service()
            if service:
                await resolve_drive_target(db, service)
                drive_target = await db.settings.find_one({"key": "drive_root_target"})
        except Exception as exc:
            logger.warning("Drive target resolution failed during system health check: %s", exc)
    cookies = await check_cookies_health()

    return {
        "ffmpeg": {
            "installed": bool(ffmpeg_path and ffprobe_path),
            "path": ffmpeg_path,
            "version": ffmpeg_version,
        },
        "ytdlp": {
            "installed": bool(ytdlp_path),
            "path": ytdlp_path,
            "version": ytdlp_version,
        },
        "drive": {
            "service_account_configured": bool(drive_sa),
            "target_name": (drive_target or {}).get("name") or DRIVE_TARGET_NAME,
            "target_kind": (drive_target or {}).get("kind") or "unresolved",
        },
        "cookies": cookies,
    }

@api_router.delete("/cookies")
async def delete_cookies(user=Depends(admin_dep)):
    """Remove cookies."""
    if os.path.exists(COOKIES_PATH):
        os.remove(COOKIES_PATH)
    await db.settings.delete_one({"key": "youtube_cookies"})
    await log_audit(user["_id"], user["email"], "COOKIES_DELETED", "YouTube cookies removed")
    return {"message": "Cookies removed"}

async def get_drive_service():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    setting = await db.settings.find_one({"key": "google_drive_service_account"})
    if not setting:
        return None
    service_account_value = setting.get("value")
    if setting.get("value_encrypted"):
        service_account_value = decrypt_json(setting["value_encrypted"])
    creds = service_account.Credentials.from_service_account_info(
        service_account_value,
        scopes=["https://www.googleapis.com/auth/drive"]
    )
    return build('drive', 'v3', credentials=creds)

@api_router.post("/tasks/{task_id}/upload-drive")
async def upload_to_drive_endpoint(task_id: str, user=Depends(tasker_dep)):
    task = await db.tasks.find_one({"id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    trimmed_path = task.get("trimmed_path")
    if not trimmed_path:
        raise HTTPException(status_code=400, detail="Video not yet trimmed")
    folder_name = f"EtharaAI_{task.get('category', 'Videos')}"
    filename = f"{task['video_id']}_trim.mp4"
    file_id, drive_link = await upload_to_drive(db, trimmed_path, filename, folder_name)
    if drive_link:
        await db.tasks.update_one({"id": task_id}, {"$set": {"drive_file_id": file_id, "drive_link": drive_link}})
        return {"drive_link": drive_link, "drive_file_id": file_id}
    raise HTTPException(status_code=500, detail="Upload failed - check Drive service account config")


# ══════════════════════════════════════════════════════
#  CRON JOB CONTROL
# ══════════════════════════════════════════════════════

@api_router.post("/cron/start")
async def start_cron(user=Depends(admin_dep)):
    await cron_job.start()
    await log_audit(user["_id"], user["email"], "CRON_STARTED", "Video discovery cron job started")
    return {"message": "Cron job started", "stats": cron_job.get_stats()}

@api_router.post("/cron/stop")
async def stop_cron(user=Depends(admin_dep)):
    await cron_job.stop()
    await log_audit(user["_id"], user["email"], "CRON_STOPPED", "Video discovery cron job stopped")
    return {"message": "Cron job stopped", "stats": cron_job.get_stats()}

@api_router.get("/cron/status")
async def cron_status(user=Depends(admin_dep)):
    return cron_job.get_stats()


# ══════════════════════════════════════════════════════
#  HEALTH & ROOT
# ══════════════════════════════════════════════════════

@api_router.get("/")
async def root():
    return {"message": "AI Video Curation Platform API", "version": "1.0.0"}

@api_router.get("/health")
async def health():
    return {"status": "healthy"}


# ══════════════════════════════════════════════════════
#  APP SETUP
# ══════════════════════════════════════════════════════

app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins_from_env(),
    allow_origin_regex=LOCAL_CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_frontend(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")

    frontend_dir = _resolve_frontend_build_dir()
    if not frontend_dir:
        raise HTTPException(status_code=404, detail="Frontend build not found")

    response_path = _resolve_frontend_response_path(frontend_dir, full_path)
    return FileResponse(response_path)

@app.on_event("startup")
async def startup():
    await db.connect()
    await db.users.create_index("email", unique=True)
    await db.login_attempts.create_index("identifier")
    await db.candidate_videos.create_index("video_id", unique=True)
    await db.candidate_videos.create_index("status")
    await db.tasks.create_index("id", unique=True)
    await db.tasks.create_index("tasker_id")
    await db.tasks.create_index("status")
    await db.bypass_requests.create_index("id", unique=True)
    await db.discovery_jobs.create_index("id", unique=True)
    await db.discovery_jobs.create_index("status")
    await db.audit_logs.create_index("timestamp")
    await seed_admin(db)
    await seed_categories(db)
    await seed_service_account(db)
    await restore_cookies(db)
    await backfill_user_roles(db)
    await ensure_ffmpeg_installed()
    await ensure_ytdlp_installed()
    await resurrect_stuck_downloads()
    await prune_stale_cache_files()
    cron_enabled = _env_flag("ENABLE_DISCOVERY_CRON", default=True)
    if cron_enabled:
        await cron_job.start()
        logger.info("Platform started, admin seeded, categories loaded, cron job started")
    else:
        logger.info("Platform started, admin seeded, categories loaded, cron job disabled by env")


async def resurrect_stuck_downloads():
    """Container restarts (and the production "sleep") kill in-flight
    background downloads — leaving tasks frozen in ``download_status="downloading"``.

    On every startup, any task that's been "downloading" for more than 15
    minutes is automatically rescheduled. The tasker simply sees the spinner
    clear and the trim picks back up from where it stopped.
    """
    cutoff = (datetime.now(timezone.utc).timestamp() - 15 * 60)
    stuck = await db.tasks.find(
        {"download_status": "downloading"},
        {"id": 1, "video_id": 1, "youtube_url": 1, "trim_start": 1, "trim_end": 1, "updated_at": 1, "_id": 0},
    ).to_list(50)
    revived = 0
    for t in stuck:
        # Parse last-updated time tolerantly. Skip if recent (<15 min).
        try:
            updated = datetime.fromisoformat(t.get("updated_at", "").replace("Z", "+00:00")).timestamp()
        except Exception:
            updated = 0
        if updated > cutoff:
            continue
        if not t.get("youtube_url"):
            await db.tasks.update_one({"id": t["id"]}, {"$set": {"download_status": "failed"}})
            continue
        # Re-queue the download as a fresh background task.
        asyncio.create_task(_background_section_download(
            t["id"], t["video_id"], t["youtube_url"],
            t.get("trim_start", 0), t.get("trim_end", 10),
        ))
        revived += 1
    if revived:
        logger.info(f"Resurrected {revived} stuck download(s) after restart/wake")


async def prune_stale_cache_files():
    """Remove cached downloads + trimmed clips older than 3 days.

    Containers have finite disk; left unchecked the cache will eventually
    fill and break new trims with "no space left on device". 3 days of
    retention is enough for taskers to come back to a partially-completed
    task while keeping the working set bounded.
    """
    import time
    cutoff = time.time() - 3 * 24 * 3600
    removed = 0
    for d in ("/app/backend/downloads", "/app/backend/trimmed"):
        if not os.path.isdir(d):
            continue
        for entry in os.scandir(d):
            try:
                if entry.is_file() and entry.stat().st_mtime < cutoff:
                    os.remove(entry.path)
                    removed += 1
            except Exception:
                continue
    if removed:
        logger.info(f"Pruned {removed} stale cache file(s) (>3 days old)")


async def ensure_ffmpeg_installed():
    """Self-heal startup check — installs ffmpeg if the binary is missing.

    Container resets wipe the ffmpeg binary periodically and the trim step
    silently fails when it does. Rather than rely on humans to spot it, we
    detect the missing binary on every backend startup and re-install it.
    The result is logged and exposed via ``/api/health/system`` so the admin
    can see at a glance whether trimming is currently functional.

    Path-agnostic: uses ``resolve_bin`` so an apt-installed ffmpeg at
    ``/usr/local/bin/ffmpeg`` (production) or ``/usr/bin/ffmpeg`` (preview)
    both count as present. Major-version differences (5.x vs 7.x) are fine —
    the trim command uses long-form flags supported by both.
    """
    from drive_utils import resolve_bin
    if resolve_bin("ffmpeg") and resolve_bin("ffprobe"):
        logger.info(f"ffmpeg/ffprobe present — trim step ready (ffmpeg @ {resolve_bin('ffmpeg')})")
        return
    logger.warning("ffmpeg missing on startup — attempting auto-install via apt-get")
    try:
        proc = await asyncio.create_subprocess_shell(
            "DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=180)
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except Exception:
                pass
            logger.error("ffmpeg apt-get install timed out — trims will fail until manually fixed")
            return
        if resolve_bin("ffmpeg"):
            logger.info(f"ffmpeg auto-installed successfully @ {resolve_bin('ffmpeg')}")
        else:
            logger.error(f"ffmpeg install did NOT produce binary: {stderr.decode()[:300]}")
    except Exception as e:
        logger.error(f"ffmpeg auto-install crashed: {e}")


async def ensure_ytdlp_installed():
    """Self-heal startup check — installs yt-dlp if it isn't on disk.

    Same class of failure as ffmpeg: the production container periodically
    boots without ``/root/.venv/bin/yt-dlp`` and every download fails with
    ``FileNotFoundError``. ``pip install --upgrade --pre yt-dlp`` is fast
    (~10 s) and idempotent, so we run it on every startup that doesn't
    already see the binary.
    """
    from drive_utils import resolve_bin
    found = resolve_bin("yt-dlp")
    if found:
        logger.info(f"yt-dlp present — download pipeline ready (yt-dlp @ {found})")
        return
    logger.warning("yt-dlp missing on startup — attempting auto-install via pip")
    try:
        proc = await asyncio.create_subprocess_shell(
            # ``--pre`` keeps us on the bleeding-edge nightly to dodge YouTube
            # cat-and-mouse breakages. ``yt-dlp[default]`` pulls in the
            # impersonation + EJS extras we use as a download fallback.
            "pip install --upgrade --pre 'yt-dlp[default]'",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=180)
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except Exception:
                pass
            logger.error("yt-dlp pip install timed out — downloads will fail until manually fixed")
            return
        # Force a re-resolve since pip just installed.
        from drive_utils import _BIN_CACHE
        _BIN_CACHE.pop("yt-dlp", None)
        found = resolve_bin("yt-dlp")
        if found:
            logger.info(f"yt-dlp auto-installed successfully @ {found}")
        else:
            logger.error(f"yt-dlp install did NOT produce binary: {stderr.decode()[:300]}")
    except Exception as e:
        logger.error(f"yt-dlp auto-install crashed: {e}")


async def backfill_user_roles(database):
    """Ensure every user has a ``roles`` array.

    The platform used to track only a single ``role`` field. Multi-role support
    expects ``roles`` to always exist (with at least one entry). This back-fill
    runs on every startup and is idempotent.
    """
    cursor = database.users.find({"roles": {"$exists": False}}, {"_id": 1, "role": 1})
    count = 0
    users = await cursor.to_list(10000)
    for u in users:
        primary = u.get("role") or "pending"
        await database.users.update_one({"_id": u["_id"]}, {"$set": {"roles": [primary]}})
        count += 1
    if count:
        logger.info("Backfilled roles[] on %s existing users", count)


async def seed_categories(database):
    """Seed predefined categories and backfill any missing rows."""

    categories_data = [
        {"category": "AV_SYNC_SOUND_EFFECTS", "subcategory": "Impacts & Collisions", "description": "Objects striking surfaces, balls bouncing, doors slamming, punches landing — visual impact perfectly synced with audio crack/thud/crash."},
        {"category": "AV_SYNC_SOUND_EFFECTS", "subcategory": "Footsteps & Movement Sounds", "description": "Synchronized footstep sounds on various surfaces — tap dancing, walking on gravel, running on pavement, splashing through puddles."},
        {"category": "AV_SYNC_SOUND_EFFECTS", "subcategory": "Environmental & Ambient", "description": "Rain on windows, crackling fire, wind through trees, thunderstorms — environmental sounds synced with visual atmosphere."},
        {"category": "AV_SYNC_SOUND_EFFECTS", "subcategory": "Cooking & Kitchen Sounds", "description": "Sizzling pans, chopping vegetables, blenders whirring, kettles whistling — kitchen sounds perfectly timed with cooking actions."},
        {"category": "AV_SYNC_SOUND_EFFECTS", "subcategory": "Mechanical & Tool Sounds", "description": "Engines revving, gears grinding, power tools buzzing, typewriter clicking — mechanical sounds synced with machine operation."},
        {"category": "AV_SYNC_SOUND_EFFECTS", "subcategory": "ASMR & Ambient", "description": "Soft, close-mic ASMR sounds — tapping, scratching, brushing, crinkling, whispering — with hyper-detailed audio textures synced to gentle visual actions."},
        {"category": "AV_SYNC_SOUND_EFFECTS", "subcategory": "Organic & Nature Sounds", "description": "Natural organic sounds synced with visuals — bees buzzing, leaves crunching underfoot, ice cracking, wood snapping, water dripping in cave."},
        {"category": "AV_SYNC_SOUND_EFFECTS", "subcategory": "Explicit Audio Description", "description": "Prompts that explicitly tag and enumerate audio layers using Audio specifications — forcing the model to generate multiple named sound sources simultaneously."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "Two-Person Conversations", "description": "Two people talking with distinct voices, accents, or speech patterns — the dialogue must be clearly attributed and natural."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "Group Discussions & Meetings", "description": "Three or more speakers in meetings, debates, family dinners, or group settings with overlapping or sequential dialogue."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "Accents & Dialects", "description": "Speakers with distinct regional accents, dialects, or speech mannerisms — Boston vs Texas, British vs Australian, etc."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "Narration & Voiceover", "description": "Off-screen narrator describing on-screen action, documentary-style voiceover, or internal monologue over visual scenes."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "Comedy & Performance Speech", "description": "Stand-up comedy delivery, improv scenes, sketch comedy dialogue, comedic timing with punchlines and audience reactions."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "News & Professional Speech", "description": "News anchors, press conferences, courtroom proceedings, corporate presentations — formal professional speech delivery."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "Object & Character Speech", "description": "Non-human entities speaking — talking animals, animated objects, robots, fantasy creatures, AI assistants — with lip sync or implied vocalization."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "Speaking Contexts & Settings", "description": "Diverse real-world speaking situations — street interviews, vloggers, podcasts, protests, lectures, sermons, toddler speech, sign language, tour guides, courtroom testimony."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "Professional Service Interactions", "description": "Role-based professional dialogues — doctor/patient, barista/customer, therapist/client, mechanic explaining repair, real estate agent showing home, hairdresser chatting with client."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "Dialogue with Background Sound Effects", "description": "Conversations interrupted or accompanied by prominent synchronized sound effects — dishes crashing, phone ringing, car honking, baby crying, alarm going off — dialogue and foley layered together."},
        {"category": "MULTI_SPEAKER_DIALOGUE", "subcategory": "Emotional Monologue", "description": "Single speaker delivering emotionally charged speech — eulogies, breakup speeches, confessions, victory speeches, apologies — voice trembling, cracking, or soaring with emotion."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Martial Arts & Fighting", "description": "Kung fu, boxing, wrestling, martial arts sparring with rapid exchanges of punches, kicks, blocks, and acrobatic moves."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Extreme & Action Sports", "description": "Skateboarding tricks, surfing big waves, BMX stunts, parkour runs, and other high-adrenaline action sports."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Vehicle Chases & Racing", "description": "Car chases, motorcycle racing, boat pursuits — high-speed vehicle action with drifting, crashes, and near-misses."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Sports Gameplay", "description": "In-game sports action — slam dunks, goal kicks, home runs, touchdown catches with crowd reactions."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Energetic Dance & Choreography", "description": "Fast-paced dance sequences — breakdancing, hip-hop routines, ballet jumps, flash mobs with synchronized movement."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Combat Sports", "description": "Boxing, MMA, wrestling, fencing, judo — competitive combat with referee, ring/cage, scoring, and crowd reactions."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Racing & Speed", "description": "Auto racing, horse racing, cycling sprints, swimming races, track sprints — competitive speed events with timing and finish lines."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Water Sports", "description": "Swimming races, diving, water polo, synchronized swimming, kayaking, sailing, windsurfing, kitesurfing, wakeboarding — aquatic athletic events."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Gymnastics & Acrobatics", "description": "Floor routines, balance beam, uneven bars, vault, rhythmic gymnastics, trampoline, cheerleading, ski jumping — precise athletic movements requiring balance and coordination."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Track & Field", "description": "Sprinting, hurdles, pole vault, high jump, long jump, javelin, shot put, marathon running — Olympic-style athletics events."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Winter & Ice Sports", "description": "Figure skating, downhill skiing, cross-country skiing, curling, speed skating, ski jumping — ice and snow athletic events."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Racket & Individual Sports", "description": "Badminton, squash, table tennis, golf, archery, weightlifting, rock climbing, rowing — individual precision and power sports."},
        {"category": "HIGH_MOTION_ACTION", "subcategory": "Team & Field Sports", "description": "Cricket, rugby, lacrosse, handball, field hockey, show jumping — team-based field sports with coordinated play."},
        {"category": "PERSON_EMOTING", "subcategory": "Joy & Excitement", "description": "Laughter, celebration, surprise gifts, good news reactions — overwhelming positive emotion with tears, jumping, hugging."},
        {"category": "PERSON_EMOTING", "subcategory": "Sadness & Grief", "description": "Crying, mourning, disappointment, heartbreak — subtle and intense expressions of sorrow and loss."},
        {"category": "PERSON_EMOTING", "subcategory": "Anger & Frustration", "description": "Rage, fury, exasperation — clenched fists, red face, screaming, throwing objects, barely contained anger."},
        {"category": "PERSON_EMOTING", "subcategory": "Fear & Surprise", "description": "Shock, horror, startle reactions, jump scares — wide eyes, gasps, recoiling, freezing in place."},
        {"category": "PERSON_EMOTING", "subcategory": "Complex & Mixed Emotions", "description": "Bittersweet moments, nervous excitement, conflicted feelings — subtle expressions that blend multiple emotions simultaneously."},
        {"category": "PERSON_EMOTING", "subcategory": "Disgust & Discomfort", "description": "Gagging, wincing, recoiling from smell or taste, cringing, squirming — visceral physical reactions to disgusting or uncomfortable stimuli."},
        {"category": "CINEMATIC_EMOTION_CLIPS", "subcategory": "Joy, Love & Infatuation", "description": "Subtle Hollywood-style joy, romance, infatuation, and affectionate reactions from movie scenes. Prioritize realistic acting, expressive faces, 8-16 second cinematic moments, 1080p+ landscape visuals, and scenes that work without needing full plot context. Avoid subtitles, meme edits, and heavy overlays."},
        {"category": "CINEMATIC_EMOTION_CLIPS", "subcategory": "Sadness, Crying & Grief", "description": "Movie scenes with believable sadness, heartbreak, grief, or crying. Focus on subtle facial emotion, emotional pain, and authentic cinematic acting rather than melodrama. Prefer clean 1080p+ landscape clips around 8-16 seconds with strong close-up reactions and no subtitles or logos."},
        {"category": "CINEMATIC_EMOTION_CLIPS", "subcategory": "Anger, Upset & Sarcasm", "description": "Cinematic clips showing restrained anger, irritation, upset reactions, or sharp sarcasm in realistic Hollywood performances. Prioritize clean emotional clarity, readable facial expressions, and scenes with strong acting beats in 8-16 second 1080p+ landscape footage."},
        {"category": "CINEMATIC_EMOTION_CLIPS", "subcategory": "Excitement & Emotional Release", "description": "Movie moments with excitement, relief, celebration, or a surge of emotional release. Keep the acting grounded and believable, with clear facial expressions and cinematic energy. Prefer 1080p+ landscape scenes around 8-16 seconds and avoid flashy edits, captions, or overdramatic performances."},
        {"category": "CINEMATIC_EMOTION_CLIPS", "subcategory": "Realization & Emotional Turns", "description": "Layered movie scenes where a character realizes something important or shifts emotion mid-scene. Good fits include smiling before crying, sudden emotional understanding, or subtle emotional transitions. Prefer close-up or medium-shot 1080p+ landscape clips around 8-16 seconds with authentic acting."},
        {"category": "CINEMATIC_EMOTION_CLIPS", "subcategory": "Breakdowns & Mixed Transitions", "description": "Emotionally intense cinematic moments with breakdowns, mixed feelings, or believable emotional unraveling. Focus on realistic acting, expressive but not exaggerated reactions, and transitions between multiple emotions in clean 1080p+ landscape scenes around 8-16 seconds."},
        {"category": "IMMERSIVE_SPORTS_CLIPS", "subcategory": "Swimming & Underwater Angles", "description": "Professional 1080p+ landscape sports footage with immersive swimming moments such as underwater race shots, flip turns, dive entries, or race-start perspectives. Prioritize clean broadcast visuals, natural water audio, minimal commentary, and strong athletic action in 8-16 second clips."},
        {"category": "IMMERSIVE_SPORTS_CLIPS", "subcategory": "Gymnastics & Acrobatics", "description": "Broadcast-quality gymnastics or acrobatic competition clips with powerful landings, loops, flips, and precision movement. Prioritize 1080p+ landscape footage, clean ambient or equipment audio, visually impressive effort, and minimal overlays or commentary in 8-16 second segments."},
        {"category": "IMMERSIVE_SPORTS_CLIPS", "subcategory": "Running, Track & Field", "description": "Immersive track and field footage with explosive starts, sprint finishes, hurdles, relay exchanges, or field-event impact moments. Prefer 1080p+ professional broadcast visuals, natural footsteps or stadium sound, dynamic angles, and minimal commentary in 8-16 second landscape clips."},
        {"category": "IMMERSIVE_SPORTS_CLIPS", "subcategory": "Skating & Winter Sports", "description": "Professional skating or winter sports clips with speed, graceful motion, hard landings, or dramatic turns. Look for 1080p+ landscape footage, immersive ice or snow audio, slow-motion impact when useful, and clean broadcast visuals without distracting overlays."},
        {"category": "IMMERSIVE_SPORTS_CLIPS", "subcategory": "Precision & Equipment Sports", "description": "Broadcast-quality sports moments where gear or equipment sound matters, such as archery bow releases, rowing strokes, racket hits, weightlifting strain, or climbing effort. Prioritize 1080p+ landscape clips with audible sport sounds, clean visuals, and authentic athletic intensity."},
        {"category": "IMMERSIVE_SPORTS_CLIPS", "subcategory": "Team, Contact & Stadium Sports", "description": "Visually impressive team or contact sports clips with strong effort, collision, crowd energy, or stadium scale. Focus on 1080p+ landscape broadcast footage, dynamic camera angles, audible sport action, and diverse athletes. Avoid fan-cam, vertical, mobile-shot, or heavily watermarked footage."},
    ]

    inserted = 0
    updated = 0
    for item in categories_data:
        existing = await database.categories.find_one(
            {"category": item["category"], "subcategory": item["subcategory"]},
            {"_id": 1},
        )
        result = await database.categories.update_one(
            {"category": item["category"], "subcategory": item["subcategory"]},
            {
                "$set": {"description": item["description"]},
                "$setOnInsert": {
                    "category": item["category"],
                    "subcategory": item["subcategory"],
                },
            },
            upsert=True,
        )
        if not existing:
            inserted += 1
        elif getattr(result, "modified_count", 0):
            updated += 1

    total = await database.categories.count_documents({})
    logger.info("Categories synced: %s inserted, %s updated, %s total", inserted, updated, total)

@app.on_event("shutdown")
async def shutdown_db_client():
    await cron_job.stop()
    await grammar_close_client()
    await db.close()


def _resolve_local_secret_path(env_var: str) -> Optional[Path]:
    raw_path = (os.environ.get(env_var) or "").strip()
    if not raw_path:
        return None
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = (ROOT_DIR / path).resolve()
    return path


def _discover_local_service_account_path() -> Optional[Path]:
    candidate_names = (
        "service_account.json",
        "service-account.json",
        "google-service-account.json",
    )
    search_roots = (
        ROOT_DIR.parent,
        ROOT_DIR,
    )
    for root in search_roots:
        for name in candidate_names:
            path = (root / name).resolve()
            if path.exists() and path.is_file():
                return path
    return None


def _load_service_account_from_env() -> Optional[dict]:
    raw_json = (os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON") or "").strip()
    source = "GOOGLE_SERVICE_ACCOUNT_JSON"
    if not raw_json:
        file_path = _resolve_local_secret_path("GOOGLE_SERVICE_ACCOUNT_JSON_FILE")
        if not file_path:
            file_path = _discover_local_service_account_path()
        if not file_path:
            return None
        if not file_path.exists():
            logger.warning("GOOGLE_SERVICE_ACCOUNT_JSON_FILE does not exist: %s", file_path)
            return None
        raw_json = file_path.read_text(encoding="utf-8")
        source = str(file_path)

    try:
        payload = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        logger.warning("Invalid Google Drive service account JSON from %s: %s", source, exc)
        return None

    required_keys = ("type", "client_email", "private_key", "token_uri")
    missing_keys = [key for key in required_keys if not payload.get(key)]
    if missing_keys:
        logger.warning("Google Drive service account is missing required keys: %s", ", ".join(missing_keys))
        return None
    return payload


def _load_local_cookies_content() -> Optional[str]:
    raw_content = os.environ.get("YOUTUBE_COOKIES_CONTENT")
    if raw_content and raw_content.strip():
        return raw_content

    file_path = _resolve_local_secret_path("YOUTUBE_COOKIES_FILE")
    if not file_path:
        default_path = Path(COOKIES_PATH)
        if default_path.exists() and default_path.stat().st_size > 50:
            file_path = default_path
    if not file_path:
        return None
    if not file_path.exists():
        logger.warning("YouTube cookies file does not exist: %s", file_path)
        return None
    return file_path.read_text(encoding="utf-8")


async def seed_service_account(database):
    """Seed Google Drive service account from env or a local JSON file."""
    sa_json = _load_service_account_from_env()
    if not sa_json:
        existing = await database.settings.find_one({"key": "google_drive_service_account"})
        if existing:
            logger.info("Google Drive service account already configured in settings")
        else:
            logger.info(
                "No GOOGLE_SERVICE_ACCOUNT_JSON or GOOGLE_SERVICE_ACCOUNT_JSON_FILE provided; "
                "Drive credentials must be configured in Settings"
            )
        return
    await database.settings.update_one(
        {"key": "google_drive_service_account"},
        {"$set": {
            "key": "google_drive_service_account",
            "value": None,
            "value_encrypted": encrypt_json(sa_json),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True
    )
    logger.info("Google Drive service account seeded from local config")


async def restore_cookies(database):
    """Restore cookies.txt from local config or DB on startup."""
    local_content = _load_local_cookies_content()
    if local_content:
        info = validate_cookies_content(local_content)
        if not info["valid"]:
            logger.error("Local YouTube cookies were not loaded: %s", info["message"])
        else:
            with open(COOKIES_PATH, 'w') as f:
                f.write(local_content)
            await database.settings.update_one(
                {"key": "youtube_cookies"},
                {"$set": {
                    "key": "youtube_cookies",
                    "content": None,
                    "content_encrypted": encrypt_text(local_content),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }},
                upsert=True
            )
            logger.info("YouTube cookies loaded from local config")
            return

    cookies_doc = await database.settings.find_one({"key": "youtube_cookies"})
    encrypted_content = cookies_doc.get("content_encrypted") if cookies_doc else None
    plain_content = cookies_doc.get("content") if cookies_doc else None
    try:
        content = decrypt_text(encrypted_content) if encrypted_content else plain_content
    except Exception as exc:
        logger.error("Failed to decrypt stored YouTube cookies: %s", exc)
        content = None
    if content:
        with open(COOKIES_PATH, 'w') as f:
            f.write(content)
        logger.info("YouTube cookies restored from DB")
    else:
        logger.info("No YouTube cookies configured")
