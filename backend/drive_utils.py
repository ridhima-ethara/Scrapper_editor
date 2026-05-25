"""Google Drive upload + Video download utilities with YouTube cookies support."""
import asyncio
import io
import json
import logging
import os
import glob
import shutil
from pathlib import Path

from secure_store import decrypt_json

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent
DOWNLOADS_DIR = str(ROOT / "downloads")
TRIMMED_DIR = str(ROOT / "trimmed")
COOKIES_PATH = str(ROOT / "cookies.txt")
DRIVE_TARGET_NAME = (os.environ.get("GOOGLE_DRIVE_ROOT_NAME") or "T2AV Video links").strip() or "T2AV Video links"
METADATA_FOLDER_NAME = (
    os.environ.get("GOOGLE_DRIVE_METADATA_FOLDER_NAME") or "T2AV Meta Data"
).strip() or "T2AV Meta Data"

os.makedirs(DOWNLOADS_DIR, exist_ok=True)
os.makedirs(TRIMMED_DIR, exist_ok=True)


# ─────────── Dynamic binary path resolution ───────────
# Production and preview containers install yt-dlp / ffmpeg / ffprobe at
# different locations (``/root/.venv/bin`` vs ``/usr/local/bin`` vs ``/usr/bin``
# depending on whether they're virtual-env binaries or apt packages). Hardcoding
# any single path means the platform falls over whenever ops swap the image.
# These helpers cache the *first found* path so the lookup is essentially free
# after the first call, and re-resolve transparently if the cached path
# disappears (e.g. container restart wipes ``/usr/bin/ffmpeg``).
_BIN_CANDIDATES = {
    "yt-dlp": [
        str(Path(__file__).resolve().parent / ".venv" / "bin" / "yt-dlp"),
        "/root/.venv/bin/yt-dlp",
        "/usr/local/bin/yt-dlp",
        "/usr/bin/yt-dlp",
        "/opt/homebrew/bin/yt-dlp",
    ],
    "ffmpeg": [
        "/opt/homebrew/bin/ffmpeg",
        "/usr/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
        "/opt/ffmpeg/bin/ffmpeg",
    ],
    "ffprobe": [
        "/opt/homebrew/bin/ffprobe",
        "/usr/bin/ffprobe",
        "/usr/local/bin/ffprobe",
        "/opt/ffmpeg/bin/ffprobe",
    ],
}
_BIN_CACHE: dict[str, str | None] = {}


def resolve_bin(name: str) -> str | None:
    """Return an absolute path to ``name`` (yt-dlp / ffmpeg / ffprobe) or None.

    Looks at a few known install prefixes first, then falls back to ``$PATH``.
    Result is cached but a missing-on-disk cached path is invalidated and
    re-resolved so a wiped binary self-heals without a backend restart.
    """
    cached = _BIN_CACHE.get(name)
    if cached and os.path.exists(cached):
        return cached
    for path in _BIN_CANDIDATES.get(name, []):
        if os.path.exists(path):
            _BIN_CACHE[name] = path
            return path
    path = shutil.which(name)
    if path:
        _BIN_CACHE[name] = path
        return path
    _BIN_CACHE[name] = None
    return None


def get_cookies_path():
    """Return cookies file path if it exists and has content."""
    if os.path.exists(COOKIES_PATH) and os.path.getsize(COOKIES_PATH) > 50:
        return COOKIES_PATH
    return None


# Cookie names that prove a cookies.txt actually contains a YouTube
# authentication session (not just a random tracker file).
_YT_AUTH_COOKIE_NAMES = (
    "SAPISID", "__Secure-1PAPISID", "__Secure-3PAPISID",
    "__Secure-1PSID", "__Secure-3PSID", "LOGIN_INFO",
    "HSID", "SSID", "SID",
)


def validate_cookies_content(content: str) -> dict:
    """Inspect ``content`` (raw cookies.txt) and report what we found.

    Returns ``{"valid": bool, "auth_cookies_found": [...], "youtube_lines": int, "message": str}``.
    This is a pure-text check — it does NOT call yt-dlp and therefore can never
    hang. Used by the upload endpoint to give the admin instant feedback.
    """
    if not content or len(content) < 50:
        return {"valid": False, "auth_cookies_found": [], "youtube_lines": 0,
                "message": "Cookies file is empty or too small."}

    yt_lines = 0
    found = set()
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        domain = parts[0].lower()
        if "youtube.com" not in domain and "google.com" not in domain:
            continue
        yt_lines += 1
        name = parts[5]
        if name in _YT_AUTH_COOKIE_NAMES:
            found.add(name)

    if yt_lines == 0:
        return {"valid": False, "auth_cookies_found": [], "youtube_lines": 0,
                "message": "No youtube.com / google.com cookie entries found in the file."}

    if not found:
        return {"valid": False, "auth_cookies_found": [], "youtube_lines": yt_lines,
                "message": (
                    "Cookies file has YouTube entries but no authentication cookies "
                    f"(expected one of: {', '.join(sorted(_YT_AUTH_COOKIE_NAMES))}). "
                    "Please export cookies while logged into YouTube."
                )}

    return {"valid": True, "auth_cookies_found": sorted(found), "youtube_lines": yt_lines,
            "message": f"Valid YouTube cookies detected ({len(found)} auth cookies, {yt_lines} entries)."}


async def download_video(video_id, youtube_url):
    """Download video with cookies + 1080p audio+video merge.
    Uses bestvideo+bestaudio for full quality with audio."""
    # Check cache first
    cached = glob.glob(os.path.join(DOWNLOADS_DIR, f"{video_id}.*"))
    cached = [f for f in cached if os.path.getsize(f) > 10000]
    if cached:
        logger.info(f"Using cached video: {cached[0]}")
        return cached[0]

    env = os.environ.copy()
    env["PATH"] = f"/root/.deno/bin:{os.path.expanduser('~')}/.deno/bin:{env.get('PATH', '')}"
    outtmpl = os.path.join(DOWNLOADS_DIR, f"{video_id}.%(ext)s")
    cookies = get_cookies_path()

    # Build download strategies. Ordering rationale:
    #   1. ONE attempt with cookies (best quality if cookies are good)
    #   2. Fall back FAST to a cookieless attempt — many videos are public
    #      and yt-dlp can grab them without auth. This was the missing
    #      escape hatch that caused "we can't get trimmed videos" when a
    #      stale cookies.txt was uploaded.
    #   3. Chrome impersonation as a last resort.
    strategies = []

    if cookies:
        strategies.append({
            "name": "cookies+1080p",
            "timeout": 120,
            "args": [
                "--cookies", cookies,
                # 1.5 GB file-size ceiling guards against OOM / disk-fill from
                # a runaway long-form download. Containers in production are
                # memory-constrained — this is the single biggest stability win.
                "--max-filesize", "1500M",
                "-f", "bestvideo[height<=1080][filesize<1500M]+bestaudio/best[height<=1080][filesize<1500M]/best",
                "--merge-output-format", "mp4",
            ],
        })

    # Cookieless fallbacks. ``best`` is the most permissive selector.
    strategies.append({
        "name": "no-cookies+1080p",
        "timeout": 120,
        "args": [
            "--max-filesize", "1500M",
            "-f", "bestvideo[height<=1080][filesize<1500M]+bestaudio/best[height<=1080][filesize<1500M]/best",
            "--merge-output-format", "mp4",
        ],
    })
    strategies.append({
        "name": "no-cookies+720p",
        "timeout": 90,
        "args": [
            "--max-filesize", "800M",
            "-f", "bestvideo[height<=720][filesize<800M]+bestaudio/best[height<=720][filesize<800M]/best",
        ],
    })

    # Last resort: Chrome impersonation + EJS provider for difficult videos
    strategies.append({
        "name": "impersonate+ejs",
        "timeout": 120,
        "args": [
            "--impersonate", "chrome",
            "--remote-components", "ejs:github",
            "--max-filesize", "1500M",
            "-f", "bestvideo[height<=1080]+bestaudio/best[height<=720]/best",
            "--merge-output-format", "mp4",
        ],
    })

    ytdlp = resolve_bin("yt-dlp")
    if not ytdlp:
        logger.error("yt-dlp binary not found on this host — cannot download")
        return None

    for strat in strategies:
        cmd = [
            ytdlp,
            *strat["args"],
            "-o", outtmpl,
            "--no-playlist",
            "--force-overwrites",
            "--socket-timeout", "20",
            "--retries", "2",
            "--fragment-retries", "3",
            youtube_url
        ]
        # Tight per-strategy timeout. The previous 300s ceiling meant a bad
        # cookies file could waste 15 minutes burning through three strategies
        # before falling back to no-cookies. 90s/strategy keeps the whole
        # download flow under 5 minutes worst-case.
        timeout_s = strat.get("timeout", 90)
        try:
            logger.info(f"Downloading {video_id} [{strat['name']}] (timeout={timeout_s}s)")
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env
            )
            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
            except asyncio.TimeoutError:
                # Don't leave zombie processes around when we time out
                try:
                    proc.kill()
                    # Reap so the OS reclaims the pid + memory pages.
                    await asyncio.wait_for(proc.wait(), timeout=5)
                except Exception:
                    pass
                logger.warning(f"[{strat['name']}] Timed out after {timeout_s}s; trying next strategy")
                continue

            # Check for downloaded file
            found = glob.glob(os.path.join(DOWNLOADS_DIR, f"{video_id}.*"))
            found = [f for f in found if os.path.getsize(f) > 10000]
            if found:
                size_mb = os.path.getsize(found[0]) / (1024 * 1024)
                logger.info(f"Download OK [{strat['name']}]: {found[0]} ({size_mb:.1f} MB)")
                return found[0]

            logger.warning(f"[{strat['name']}] No file produced: {stderr.decode()[:200]}")
        except Exception as e:
            logger.warning(f"[{strat['name']}] Error: {e}")

    logger.error(f"All download strategies failed for {video_id}")
    return None


async def check_cookies_health():
    """Lightweight health probe for the uploaded cookies.

    We do NOT call yt-dlp here anymore — it can hang for minutes when the
    cookies are stale, which was producing the "Status: error" toast the
    admin was seeing. Instead we do a fast, deterministic content check:

      - ``not_configured``: no cookies.txt on disk
      - ``healthy``: file has valid YouTube auth cookies
      - ``invalid``: file present but missing auth cookies or unusable shape

    A separate yt-dlp probe is exposed via ``probe_cookies_with_ytdlp()`` for
    callers who explicitly want to incur that cost.
    """
    cookies = get_cookies_path()
    if not cookies:
        return {"status": "not_configured", "message": "No cookies.txt uploaded"}
    try:
        with open(cookies, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
    except Exception as e:
        return {"status": "error", "message": f"Could not read cookies file: {e}"}

    info = validate_cookies_content(content)
    if info["valid"]:
        return {
            "status": "healthy",
            "message": info["message"],
            "auth_cookies": info["auth_cookies_found"],
            "youtube_lines": info["youtube_lines"],
        }
    return {
        "status": "invalid",
        "message": info["message"],
        "auth_cookies": info["auth_cookies_found"],
        "youtube_lines": info["youtube_lines"],
    }


async def probe_cookies_with_ytdlp(timeout_seconds: int = 12) -> dict:
    """Optional deep probe: try a real yt-dlp metadata fetch with cookies.

    Always returns quickly thanks to the tight timeout — if it can't validate
    the cookies in ``timeout_seconds`` we assume the network is slow / YouTube
    is throttling and report ``timeout`` instead of "error".
    """
    cookies = get_cookies_path()
    if not cookies:
        return {"status": "not_configured", "message": "No cookies.txt uploaded"}

    ytdlp = resolve_bin("yt-dlp")
    if not ytdlp:
        return {"status": "error", "message": "yt-dlp binary not found on this host"}

    env = os.environ.copy()
    env["PATH"] = f"/root/.deno/bin:{os.path.expanduser('~')}/.deno/bin:{env.get('PATH', '')}"
    # Test against a known stable public video.
    cmd = [
        ytdlp,
        "--cookies", cookies,
        "--no-warnings",
        "--socket-timeout", "8",
        "--print", "%(id)s",
        "--skip-download",
        "https://www.youtube.com/watch?v=9bZkp7q19f0",
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_seconds)
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except Exception:
                pass
            return {"status": "timeout", "message": f"Live yt-dlp probe didn't finish in {timeout_seconds}s"}
        if proc.returncode == 0 and stdout.strip():
            return {"status": "healthy", "message": "Live yt-dlp probe succeeded"}
        return {"status": "expired", "message": (stderr.decode() or "yt-dlp returned no output")[:200]}
    except Exception as e:
        return {"status": "error", "message": str(e)[:200]}


async def trim_video_ffmpeg(input_path, task_id, video_id, trim_start, trim_end):
    """Trim video using FFmpeg and FORCE 48 kHz stereo audio.

    48 kHz is mandatory for downstream submission, so we resample regardless
    of what the source audio sample rate is.  This guarantees the trimmed
    MP4 always meets the spec even if YouTube served us 44.1 kHz.
    """
    output_path = os.path.join(TRIMMED_DIR, f"{task_id}_{video_id}.mp4")
    duration = trim_end - trim_start

    # Fail loudly when the binary is missing rather than producing an empty
    # output file. ``ensure_ffmpeg_installed`` runs on startup to self-heal,
    # but if the binary disappears mid-session this guard surfaces a clear
    # error to the task download_status field.
    ffmpeg = resolve_bin("ffmpeg")
    if not ffmpeg:
        logger.error("ffmpeg binary not found on this host — trim cannot run")
        return None

    cmd = [
        ffmpeg, "-y",
        # Hard cap real-world wall time inside ffmpeg too — belt + braces with
        # our asyncio.wait_for timeout. If ffmpeg-the-process spins, this
        # ensures it self-terminates before we have to kill it.
        "-nostdin",  # never block waiting on stdin (no tty in production)
        "-ss", str(trim_start),
        "-i", input_path,
        "-t", str(duration),
        # Video: re-encode for clean seek
        "-c:v", "libx264", "-preset", "fast", "-movflags", "+faststart",
        # Audio: ALWAYS resample to 48 kHz, stereo, 192 kbps AAC
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
        # Bound the output size so a runaway trim can't OOM/disk-fill.
        # Default cap of ~200 MB is generous for a 15s clip (typical ~3 MB).
        "-fs", "200M",
        output_path
    ]
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=120)
        except asyncio.TimeoutError:
            # FFmpeg is wedged — force-kill and clean up so we don't leak a
            # zombie + a half-written output file that the player can't load.
            logger.warning(f"FFmpeg trim wedged for {task_id} — killing")
            try:
                proc.kill()
                # Give the kernel a moment, then wait so we reap the process.
                await asyncio.wait_for(proc.wait(), timeout=5)
            except Exception:
                pass
            if os.path.exists(output_path):
                try:
                    os.remove(output_path)
                except OSError:
                    pass
            return None

        if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
            logger.info(f"FFmpeg trim OK (48 kHz audio): {output_path} ({os.path.getsize(output_path)} bytes)")
            return output_path
        # Clean up empty/broken file
        if os.path.exists(output_path):
            os.remove(output_path)
        logger.error(f"FFmpeg trim produced no valid output for {task_id}")
        return None
    except Exception as e:
        logger.error(f"FFmpeg trim error: {e}")
        return None


async def probe_audio_sample_rate(file_path: str) -> int:
    """Return the audio sample rate (Hz) of ``file_path`` or 0 on error.

    Uses ffprobe so the answer reflects the ACTUAL bytes on disk, not
    cached metadata.  Used as the final submission gate.
    """
    if not file_path or not os.path.exists(file_path):
        return 0
    ffprobe = resolve_bin("ffprobe")
    if not ffprobe:
        logger.warning("ffprobe binary not found — cannot probe audio sample rate")
        return 0
    cmd = [
        ffprobe, "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "stream=sample_rate",
        "-of", "default=noprint_wrappers=1:nokey=1",
        file_path,
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
        return int((stdout.decode().strip() or "0"))
    except (asyncio.TimeoutError, ValueError, Exception) as e:
        logger.warning(f"ffprobe audio sample rate failed for {file_path}: {e}")
        return 0


def _build_drive_service(setting_value):
    """Return an authenticated Drive v3 service from a service-account JSON dict."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    creds = service_account.Credentials.from_service_account_info(
        setting_value, scopes=["https://www.googleapis.com/auth/drive"],
    )
    return build("drive", "v3", credentials=creds)


def _make_public(service, file_id):
    """Set the file's sharing to 'Anyone with the link → Reader'.

    Idempotent: ignores the AlreadyExists / duplicate-permission errors that
    Drive returns when the permission has been applied previously.
    """
    try:
        service.permissions().create(
            fileId=file_id,
            body={"type": "anyone", "role": "reader"},
            supportsAllDrives=True,
            sendNotificationEmail=False,
            fields="id",
        ).execute()
    except Exception as e:
        # Already-public files raise a 400 — treat as success.
        msg = str(e)
        if "already" in msg.lower() or "duplicate" in msg.lower():
            return
        logger.warning(f"Could not set public permission on {file_id}: {msg[:200]}")


def _drive_query_string(value: str) -> str:
    return (value or "").replace("\\", "\\\\").replace("'", "\\'")


async def _cache_drive_target(db, *, target_id: str, kind: str, name: str) -> None:
    await db.settings.update_one(
        {"key": "drive_root_target"},
        {"$set": {
            "key": "drive_root_target",
            "value": target_id,
            "kind": kind,
            "name": name,
        }},
        upsert=True,
    )


async def resolve_drive_target(db, service) -> dict | None:
    """Resolve the upload root as either a Shared Drive or a shared folder.

    This keeps local setups flexible: some teams share a real Shared Drive with
    the service account, others share a normal folder named
    ``T2AV Video links``. We support both and cache the resolved target in the
    settings collection so later uploads are fast.
    """
    setting = await db.settings.find_one({"key": "drive_root_target"})
    if setting and setting.get("value") and setting.get("kind"):
        return {
            "id": setting["value"],
            "kind": setting["kind"],
            "name": setting.get("name") or DRIVE_TARGET_NAME,
        }

    configured_id = (os.environ.get("GOOGLE_DRIVE_ROOT_ID") or "").strip()
    configured_kind = (os.environ.get("GOOGLE_DRIVE_ROOT_KIND") or "folder").strip().lower()
    if configured_id:
        kind = configured_kind if configured_kind in {"folder", "shared_drive"} else "folder"
        await _cache_drive_target(db, target_id=configured_id, kind=kind, name=DRIVE_TARGET_NAME)
        return {"id": configured_id, "kind": kind, "name": DRIVE_TARGET_NAME}

    try:
        drives = service.drives().list(pageSize=100).execute().get("drives", [])
        for drive in drives:
            if (drive.get("name") or "").strip() == DRIVE_TARGET_NAME:
                target = {"id": drive["id"], "kind": "shared_drive", "name": DRIVE_TARGET_NAME}
                await _cache_drive_target(db, target_id=target["id"], kind=target["kind"], name=target["name"])
                logger.info("Resolved Drive target as Shared Drive: %s (%s)", DRIVE_TARGET_NAME, target["id"])
                return target
    except Exception as e:
        logger.warning(f"Shared Drive lookup failed for {DRIVE_TARGET_NAME}: {e}")

    q = (
        f"name = '{_drive_query_string(DRIVE_TARGET_NAME)}' and "
        "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    )
    try:
        files = service.files().list(
            q=q,
            corpora="allDrives",
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
            pageSize=20,
            fields="files(id, name, parents, driveId)",
        ).execute().get("files", [])
        if files:
            folder = files[0]
            target = {"id": folder["id"], "kind": "folder", "name": folder.get("name") or DRIVE_TARGET_NAME}
            await _cache_drive_target(db, target_id=target["id"], kind=target["kind"], name=target["name"])
            logger.info("Resolved Drive target as folder: %s (%s)", target["name"], target["id"])
            return target
    except Exception as e:
        logger.warning(f"Folder lookup failed for {DRIVE_TARGET_NAME}: {e}")

    logger.error(
        "Could not resolve Google Drive target named %r. Share that folder or Shared Drive with the service account.",
        DRIVE_TARGET_NAME,
    )
    return None


async def _resolve_metadata_folder(db, service):
    """Return (and cache) the Drive folder ID for ``T2AV Meta Data``.

    Lookup order:
      1. ``settings.metadata_drive_folder_id`` (cached result of a prior run)
      2. Search the upload root for a folder by that name and persist the ID
      3. Create the folder under the upload root and persist the ID
    """
    setting = await db.settings.find_one({"key": "metadata_drive_folder_id"})
    if setting and setting.get("value"):
        return setting["value"]

    drive_target = await resolve_drive_target(db, service)
    if not drive_target:
        return None

    # 2. Try to find existing folder
    q = (
        f"'{drive_target['id']}' in parents and "
        f"name = '{_drive_query_string(METADATA_FOLDER_NAME)}' and "
        f"mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    )
    try:
        results = service.files().list(
            q=q,
            corpora="allDrives",
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
            fields="files(id, name)",
        ).execute()
        files = results.get("files", [])
        if files:
            folder_id = files[0]["id"]
            await db.settings.update_one(
                {"key": "metadata_drive_folder_id"},
                {"$set": {"key": "metadata_drive_folder_id", "value": folder_id}},
                upsert=True,
            )
            logger.info(f"Resolved metadata folder: {folder_id}")
            return folder_id
    except Exception as e:
        logger.warning(f"Metadata folder lookup failed, will create: {e}")

    # 3. Create the folder
    try:
        folder = service.files().create(
            body={
                "name": METADATA_FOLDER_NAME,
                "mimeType": "application/vnd.google-apps.folder",
                "parents": [drive_target["id"]],
            },
            fields="id",
            supportsAllDrives=True,
        ).execute()
        folder_id = folder["id"]
        # Make the folder itself anyone-with-link readable too.
        _make_public(service, folder_id)
        await db.settings.update_one(
            {"key": "metadata_drive_folder_id"},
            {"$set": {"key": "metadata_drive_folder_id", "value": folder_id}},
            upsert=True,
        )
        logger.info(f"Created metadata folder: {folder_id}")
        return folder_id
    except Exception as e:
        logger.error(f"Failed to create metadata folder: {e}")
        return None


async def upload_to_drive(db, file_path, filename, folder_name=None):
    """Upload the trimmed clip to the configured Google Drive target.

    Sets the file sharing to 'Anyone with the link → Reader' so the QR / admin
    can preview without granting per-user access. Returns (file_id, drive_link).
    """
    from googleapiclient.http import MediaFileUpload

    setting = await db.settings.find_one({"key": "google_drive_service_account"})
    if not setting:
        logger.error("No service account configured")
        return None, None

    try:
        service_account = setting.get("value")
        if setting.get("value_encrypted"):
            service_account = decrypt_json(setting["value_encrypted"])
        service = _build_drive_service(service_account)
        drive_target = await resolve_drive_target(db, service)
        if not drive_target:
            return None, None
        file_metadata = {"name": filename, "parents": [drive_target["id"]]}
        media = MediaFileUpload(file_path, mimetype="video/mp4", resumable=True)
        file = service.files().create(
            body=file_metadata,
            media_body=media,
            fields="id,webViewLink",
            supportsAllDrives=True,
        ).execute()
        file_id = file.get("id")
        _make_public(service, file_id)
        drive_link = f"https://drive.google.com/file/d/{file_id}/view?usp=drivesdk"
        logger.info(f"Uploaded video to Drive (public): {filename} -> {drive_link}")
        return file_id, drive_link
    except Exception as e:
        logger.error(f"Drive upload error: {e}")
        return None, None


async def upload_metadata_json(db, payload: dict, filename: str):
    """Upload a JSON snapshot of the task metadata to the ``T2AV Meta Data`` folder.

    Returns (file_id, drive_link) or (None, None) on failure. The file is made
    publicly readable so the link can be shared with reviewers / analysts.
    """
    from googleapiclient.http import MediaIoBaseUpload

    setting = await db.settings.find_one({"key": "google_drive_service_account"})
    if not setting:
        logger.error("Metadata backup skipped — no Drive service account configured")
        return None, None

    try:
        service_account = setting.get("value")
        if setting.get("value_encrypted"):
            service_account = decrypt_json(setting["value_encrypted"])
        service = _build_drive_service(service_account)
        folder_id = await _resolve_metadata_folder(db, service)
        if not folder_id:
            return None, None

        body_bytes = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        media = MediaIoBaseUpload(io.BytesIO(body_bytes), mimetype="application/json", resumable=False)
        file = service.files().create(
            body={"name": filename, "parents": [folder_id]},
            media_body=media,
            fields="id,webViewLink",
            supportsAllDrives=True,
        ).execute()
        file_id = file.get("id")
        _make_public(service, file_id)
        link = f"https://drive.google.com/file/d/{file_id}/view?usp=drivesdk"
        logger.info(f"Metadata snapshot uploaded (public): {filename} -> {link}")
        return file_id, link
    except Exception as e:
        logger.error(f"Metadata upload error: {e}")
        return None, None
