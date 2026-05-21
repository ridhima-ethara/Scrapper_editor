"""Google Drive upload + Video download utilities."""
import asyncio
import logging
import os
import glob

logger = logging.getLogger(__name__)

DOWNLOADS_DIR = "/app/backend/downloads"
TRIMMED_DIR = "/app/backend/trimmed"
SHARED_DRIVE_ID = "0AO00gp5CeLMPUk9PVA"  # T2AV Video links

os.makedirs(DOWNLOADS_DIR, exist_ok=True)
os.makedirs(TRIMMED_DIR, exist_ok=True)


async def download_video(video_id, youtube_url):
    """Download video via yt-dlp with multiple fallback strategies.
    Returns local file path or None."""
    # Check cache first
    cached = glob.glob(os.path.join(DOWNLOADS_DIR, f"{video_id}.*"))
    cached = [f for f in cached if os.path.getsize(f) > 10000]
    if cached:
        logger.info(f"Using cached video: {cached[0]}")
        return cached[0]

    env = os.environ.copy()
    env["PATH"] = f"/root/.deno/bin:{env.get('PATH', '')}"
    outtmpl = os.path.join(DOWNLOADS_DIR, f"{video_id}.%(ext)s")

    # Strategy 1: Chrome impersonation + EJS solver (best success rate)
    strategies = [
        {
            "name": "chrome+ejs",
            "args": ["--impersonate", "chrome", "--remote-components", "ejs:github",
                     "-f", "best[height<=720]/best"]
        },
        {
            "name": "chrome+ejs+360p",
            "args": ["--impersonate", "chrome", "--remote-components", "ejs:github",
                     "-f", "best[height<=360]/best"]
        },
        {
            "name": "no-impersonate",
            "args": ["-f", "best[height<=480]/best",
                     "--extractor-args", "youtube:player_client=web_creator,mweb"]
        },
    ]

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
            logger.info(f"Downloading {video_id} with strategy: {strat['name']}")
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=240)

            # Check if file was created
            found = glob.glob(os.path.join(DOWNLOADS_DIR, f"{video_id}.*"))
            found = [f for f in found if os.path.getsize(f) > 10000]
            if found:
                logger.info(f"Download OK ({strat['name']}): {found[0]} ({os.path.getsize(found[0])} bytes)")
                return found[0]

            logger.warning(f"Strategy {strat['name']} produced no file: {stderr.decode()[:200]}")
        except asyncio.TimeoutError:
            logger.warning(f"Strategy {strat['name']} timed out")
        except Exception as e:
            logger.warning(f"Strategy {strat['name']} error: {e}")

    logger.error(f"All download strategies failed for {video_id}")
    return None


async def trim_video_ffmpeg(input_path, task_id, video_id, trim_start, trim_end):
    """Trim video using FFmpeg. Returns trimmed file path."""
    output_path = os.path.join(TRIMMED_DIR, f"{task_id}_{video_id}.mp4")
    duration = trim_end - trim_start

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(trim_start),
        "-i", input_path,
        "-t", str(duration),
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", "fast", "-movflags", "+faststart",
        output_path
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        await asyncio.wait_for(proc.communicate(), timeout=120)
        if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
            logger.info(f"FFmpeg trim OK: {output_path} ({os.path.getsize(output_path)} bytes)")
            return output_path
        logger.error(f"FFmpeg trim produced no output for {task_id}")
        return None
    except Exception as e:
        logger.error(f"FFmpeg trim error: {e}")
        return None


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

        # Upload to Shared Drive root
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
