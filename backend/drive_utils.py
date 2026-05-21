"""Google Drive upload + Video download utilities with YouTube cookies support."""
import asyncio
import logging
import os
import glob

logger = logging.getLogger(__name__)

DOWNLOADS_DIR = "/app/backend/downloads"
TRIMMED_DIR = "/app/backend/trimmed"
COOKIES_PATH = "/app/backend/cookies.txt"
SHARED_DRIVE_ID = "0AO00gp5CeLMPUk9PVA"  # T2AV Video links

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


async def upload_to_drive(db, file_path, filename, folder_name=None):
    """Upload file to Shared Drive 'T2AV Video links'. Returns (file_id, drive_link)."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    setting = await db.settings.find_one({"key": "google_drive_service_account"})
    if not setting:
        logger.error("No service account configured")
        return None, None

    try:
        creds = service_account.Credentials.from_service_account_info(
            setting["value"], scopes=["https://www.googleapis.com/auth/drive"]
        )
        service = build('drive', 'v3', credentials=creds)

        file_metadata = {
            'name': filename,
            'parents': [SHARED_DRIVE_ID]
        }

        media = MediaFileUpload(file_path, mimetype='video/mp4', resumable=True)
        file = service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id,webViewLink',
            supportsAllDrives=True
        ).execute()

        file_id = file.get('id')
        drive_link = f"https://drive.google.com/file/d/{file_id}/view?usp=drivesdk"
        logger.info(f"Uploaded to Shared Drive: {filename} -> {drive_link}")
        return file_id, drive_link

    except Exception as e:
        logger.error(f"Drive upload error: {e}")
        return None, None
