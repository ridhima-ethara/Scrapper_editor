"""Google Drive upload + Video download utilities with YouTube cookies support."""
import asyncio
import io
import json
import logging
import os
import glob

logger = logging.getLogger(__name__)

DOWNLOADS_DIR = "/app/backend/downloads"
TRIMMED_DIR = "/app/backend/trimmed"
COOKIES_PATH = "/app/backend/cookies.txt"
SHARED_DRIVE_ID = "0AO00gp5CeLMPUk9PVA"   # T2AV Video links (Shared Drive root)
METADATA_FOLDER_NAME = "T2AV Meta Data"   # sibling subfolder created on demand

os.makedirs(DOWNLOADS_DIR, exist_ok=True)
os.makedirs(TRIMMED_DIR, exist_ok=True)


def get_cookies_path():
    """Return cookies file path if it exists and has content."""
    if os.path.exists(COOKIES_PATH) and os.path.getsize(COOKIES_PATH) > 50:
        return COOKIES_PATH
    return None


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
    env["PATH"] = f"/root/.deno/bin:{env.get('PATH', '')}"
    outtmpl = os.path.join(DOWNLOADS_DIR, f"{video_id}.%(ext)s")
    cookies = get_cookies_path()

    # Build download strategies - cookies first (most reliable), then fallbacks
    strategies = []

    if cookies:
        # Strategy 1: Cookies + 1080p bestvideo+bestaudio (BEST quality)
        strategies.append({
            "name": "cookies+1080p",
            "args": [
                "--cookies", cookies,
                "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
                "--merge-output-format", "mp4",
            ]
        })
        # Strategy 2: Cookies + 720p fallback
        strategies.append({
            "name": "cookies+720p",
            "args": [
                "--cookies", cookies,
                "-f", "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
                "--merge-output-format", "mp4",
            ]
        })
        # Strategy 3: Cookies + any format
        strategies.append({
            "name": "cookies+any",
            "args": [
                "--cookies", cookies,
                "-f", "best",
            ]
        })

    # Strategy 4: Chrome impersonation + EJS (no cookies fallback)
    strategies.append({
        "name": "impersonate+ejs",
        "args": [
            "--impersonate", "chrome",
            "--remote-components", "ejs:github",
            "-f", "bestvideo[height<=1080]+bestaudio/best[height<=720]/best",
            "--merge-output-format", "mp4",
        ]
    })

    for strat in strategies:
        cmd = [
            "/root/.venv/bin/yt-dlp",
            *strat["args"],
            "-o", outtmpl,
            "--no-playlist",
            "--force-overwrites",
            "--socket-timeout", "30",
            "--retries", "3",
            "--fragment-retries", "5",
            youtube_url
        ]
        try:
            logger.info(f"Downloading {video_id} [{strat['name']}]")
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)

            # Check for downloaded file
            found = glob.glob(os.path.join(DOWNLOADS_DIR, f"{video_id}.*"))
            found = [f for f in found if os.path.getsize(f) > 10000]
            if found:
                size_mb = os.path.getsize(found[0]) / (1024 * 1024)
                logger.info(f"Download OK [{strat['name']}]: {found[0]} ({size_mb:.1f} MB)")
                return found[0]

            logger.warning(f"[{strat['name']}] No file produced: {stderr.decode()[:200]}")
        except asyncio.TimeoutError:
            logger.warning(f"[{strat['name']}] Timed out")
        except Exception as e:
            logger.warning(f"[{strat['name']}] Error: {e}")

    logger.error(f"All download strategies failed for {video_id}")
    return None


async def check_cookies_health():
    """Test if cookies work by trying to extract info for a known video."""
    cookies = get_cookies_path()
    if not cookies:
        return {"status": "not_configured", "message": "No cookies.txt uploaded"}

    env = os.environ.copy()
    env["PATH"] = f"/root/.deno/bin:{env.get('PATH', '')}"

    cmd = [
        "/root/.venv/bin/yt-dlp",
        "--cookies", cookies,
        "--dump-json",
        "--no-download",
        "--no-playlist",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
        if proc.returncode == 0 and stdout:
            return {"status": "healthy", "message": "Cookies are working"}
        return {"status": "expired", "message": "Cookies may be expired. Please re-upload."}
    except asyncio.TimeoutError:
        return {"status": "timeout", "message": "Cookie check timed out"}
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

    cmd = [
        "/usr/bin/ffmpeg", "-y",
        "-ss", str(trim_start),
        "-i", input_path,
        "-t", str(duration),
        # Video: re-encode for clean seek
        "-c:v", "libx264", "-preset", "fast", "-movflags", "+faststart",
        # Audio: ALWAYS resample to 48 kHz, stereo, 192 kbps AAC
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
        output_path
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        await asyncio.wait_for(proc.communicate(), timeout=120)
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
    cmd = [
        "/usr/bin/ffprobe", "-v", "error",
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


async def _resolve_metadata_folder(db, service):
    """Return (and cache) the Drive folder ID for ``T2AV Meta Data``.

    Lookup order:
      1. ``settings.metadata_drive_folder_id`` (cached result of a prior run)
      2. Search the Shared Drive for a folder by that name and persist the ID
      3. Create the folder under the Shared Drive root and persist the ID
    """
    setting = await db.settings.find_one({"key": "metadata_drive_folder_id"})
    if setting and setting.get("value"):
        return setting["value"]

    # 2. Try to find existing folder
    q = (
        f"name = '{METADATA_FOLDER_NAME}' and "
        f"mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    )
    try:
        results = service.files().list(
            q=q,
            corpora="drive",
            driveId=SHARED_DRIVE_ID,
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
                "parents": [SHARED_DRIVE_ID],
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
    """Upload the trimmed clip to the 'T2AV Video links' Shared Drive.

    Sets the file sharing to 'Anyone with the link → Reader' so the QR / admin
    can preview without granting per-user access. Returns (file_id, drive_link).
    """
    from googleapiclient.http import MediaFileUpload

    setting = await db.settings.find_one({"key": "google_drive_service_account"})
    if not setting:
        logger.error("No service account configured")
        return None, None

    try:
        service = _build_drive_service(setting["value"])
        file_metadata = {"name": filename, "parents": [SHARED_DRIVE_ID]}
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
        service = _build_drive_service(setting["value"])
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
