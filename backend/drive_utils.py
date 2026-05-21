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
    """Download video via yt-dlp. Returns local file path."""
    output_path = os.path.join(DOWNLOADS_DIR, f"{video_id}.mp4")
    if os.path.exists(output_path):
        return output_path

    cmd = [
        "/root/.venv/bin/yt-dlp",
        "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "-o", output_path,
        "--no-warnings",
        "--quiet",
        "--no-playlist",
        youtube_url
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)
        if proc.returncode == 0 and os.path.exists(output_path):
            logger.info(f"Downloaded video {video_id} to {output_path}")
            return output_path
        # Check if yt-dlp used a different extension
        for ext in ['.mkv', '.webm']:
            alt_path = os.path.join(DOWNLOADS_DIR, f"{video_id}{ext}")
            if os.path.exists(alt_path):
                logger.info(f"Downloaded video {video_id} to {alt_path}")
                return alt_path
        logger.error(f"Download failed for {video_id}: {stderr.decode()[:200]}")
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
    """Upload file to Google Drive using service account. Returns shareable link."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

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

        # Find or create folder
        folder_id = None
        if folder_name:
            query = f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
            results = service.files().list(q=query, spaces='drive', fields='files(id)').execute()
            folders = results.get('files', [])
            if folders:
                folder_id = folders[0]['id']
            else:
                folder_metadata = {
                    'name': folder_name,
                    'mimeType': 'application/vnd.google-apps.folder'
                }
                folder = service.files().create(body=folder_metadata, fields='id').execute()
                folder_id = folder['id']
                # Make folder publicly accessible
                service.permissions().create(
                    fileId=folder_id,
                    body={'type': 'anyone', 'role': 'reader'}
                ).execute()

        # Upload file
        file_metadata = {'name': filename}
        if folder_id:
            file_metadata['parents'] = [folder_id]

        media = MediaFileUpload(file_path, mimetype='video/mp4', resumable=True)
        file = service.files().create(body=file_metadata, media_body=media, fields='id,webViewLink').execute()

        file_id = file.get('id')
        # Make publicly accessible
        service.permissions().create(
            fileId=file_id,
            body={'type': 'anyone', 'role': 'reader'}
        ).execute()

        drive_link = f"https://drive.google.com/file/d/{file_id}/view?usp=sharing"
        logger.info(f"Uploaded {filename} to Drive: {drive_link}")
        return file_id, drive_link

    except Exception as e:
        logger.error(f"Drive upload error: {e}")
        return None, None
