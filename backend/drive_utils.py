"""Google Drive upload helper using service account."""
import asyncio
import logging
import os
import tempfile

logger = logging.getLogger(__name__)

DOWNLOADS_DIR = "/app/backend/downloads"
TRIMMED_DIR = "/app/backend/trimmed"

os.makedirs(DOWNLOADS_DIR, exist_ok=True)
os.makedirs(TRIMMED_DIR, exist_ok=True)


async def download_video(video_id, youtube_url):
    """Download video via yt-dlp with impersonation + EJS solver. Returns local file path."""
    output_path = os.path.join(DOWNLOADS_DIR, f"{video_id}.mp4")
    if os.path.exists(output_path):
        return output_path

    # Also check for other extensions from previous downloads
    for ext in ['.mkv', '.webm']:
        alt = os.path.join(DOWNLOADS_DIR, f"{video_id}{ext}")
        if os.path.exists(alt):
            return alt

    # Use yt-dlp output template that handles extension auto-detection
    outtmpl = os.path.join(DOWNLOADS_DIR, f"{video_id}.%(ext)s")

    env = os.environ.copy()
    env["PATH"] = f"/root/.deno/bin:{env.get('PATH', '')}"

    cmd = [
        "/root/.venv/bin/yt-dlp",
        "--impersonate", "chrome",
        "--remote-components", "ejs:github",
        "-f", "best[height<=720]/best",
        "-o", outtmpl,
        "--no-playlist",
        "--no-warnings",
        youtube_url
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            env=env
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)

        # Find downloaded file (could be mp4, mkv, webm)
        for ext in ['.mp4', '.mkv', '.webm']:
            fpath = os.path.join(DOWNLOADS_DIR, f"{video_id}{ext}")
            if os.path.exists(fpath):
                logger.info(f"Downloaded video {video_id} to {fpath} ({os.path.getsize(fpath)} bytes)")
                return fpath

        logger.error(f"Download failed for {video_id}: {stderr.decode()[:300]}")
        return None
    except asyncio.TimeoutError:
        logger.error(f"Download timed out for {video_id}")
        return None
    except Exception as e:
        logger.error(f"Download error for {video_id}: {e}")
        return None


async def trim_video_ffmpeg(input_path, video_id, trim_start, trim_end):
    """Trim video using FFmpeg. Returns trimmed file path."""
    output_path = os.path.join(TRIMMED_DIR, f"{video_id}_trimmed.mp4")
    duration = trim_end - trim_start

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(trim_start),
        "-i", input_path,
        "-t", str(duration),
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", "fast",
        "-movflags", "+faststart",
        output_path
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=120)
        if proc.returncode == 0 and os.path.exists(output_path):
            logger.info(f"Trimmed video {video_id}: {trim_start}s-{trim_end}s -> {output_path}")
            return output_path
        logger.error(f"FFmpeg trim failed for {video_id}: {stderr.decode()[:300]}")
        return None
    except asyncio.TimeoutError:
        logger.error(f"FFmpeg trim timed out for {video_id}")
        return None
    except Exception as e:
        logger.error(f"FFmpeg trim error: {e}")
        return None


async def upload_to_drive(db, file_path, filename, folder_name=None):
    """Upload file to Google Drive using service account. Uploads to shared folder."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    # Target folder ID from user's shared Drive folder
    TARGET_FOLDER_ID = "173bRvzxI_DrLRDPuc3EHi0Vhgssk1ylf"

    setting = await db.settings.find_one({"key": "google_drive_service_account"})
    if not setting:
        logger.error("Google Drive service account not configured")
        return None, None

    try:
        creds = service_account.Credentials.from_service_account_info(
            setting["value"],
            scopes=["https://www.googleapis.com/auth/drive"]
        )
        service = build('drive', 'v3', credentials=creds)

        # Upload file to the target folder
        file_metadata = {'name': filename, 'parents': [TARGET_FOLDER_ID]}

        media = MediaFileUpload(file_path, mimetype='video/mp4', resumable=True)
        file = service.files().create(body=file_metadata, media_body=media, fields='id,webViewLink').execute()

        file_id = file.get('id')
        # Make publicly accessible
        try:
            service.permissions().create(
                fileId=file_id,
                body={'type': 'anyone', 'role': 'reader'}
            ).execute()
        except Exception as pe:
            logger.warning(f"Could not set permissions: {pe}")

        drive_link = f"https://drive.google.com/file/d/{file_id}/view?usp=sharing"
        logger.info(f"Uploaded {filename} to Drive: {drive_link}")
        return file_id, drive_link

    except Exception as e:
        logger.error(f"Drive upload error: {e}")
        return None, None
