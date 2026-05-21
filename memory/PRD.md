# PRD - AI Video Curation Platform

## Architecture
React + FastAPI + MongoDB + yt-dlp (with cookies) + FFmpeg + Google Shared Drive + language_tool_python

## Download Pipeline
1. **Cookies-first strategy**: Uses YouTube cookies.txt for authenticated downloads (bypasses 403 errors)
2. **Quality**: `bestvideo[height<=1080]+bestaudio` → FFmpeg merge → 1080p MP4 with original audio
3. **Fallback**: Chrome impersonation + EJS solver if cookies not available
4. **Trim**: FFmpeg extracts trimmed section from full video (reliable, no HLS issues)
5. **Upload**: Shared Drive "T2AV Video links" (ID: 0AO00gp5CeLMPUk9PVA)

## Flow
1. Approve → move to TRIM step (no download)
2. Trim → download full video → FFmpeg cut → cache locally → show local video player
3. Metadata/Prompt → fill fields, 5-180 words, run linter
4. Submit → upload cached clip to Shared Drive → save Drive link + metadata to MongoDB → auto-next task

## Admin Settings (/settings)
- Google Drive status (Shared Drive connection)
- YouTube Cookies upload (cookies.txt) with step-by-step instructions
- Cookie health check (tests if cookies still valid)
- Download configuration info (quality, format, strategy)

## All Features
- JWT auth + RBAC (@ethara.ai), admin seeding, password reset, brute force protection
- 38 pre-seeded categories, 24/7 cron job, clickable dashboards with detail modals
- Dual-handle timeline slider with zoom, bidirectional sync with inputs
- 5-180 word prompt limit, relevance validation, grammar check (language_tool_python)
- QR review (approve/reject prompt/reject video), bypass queue, audit logs
- Export (CSV/Excel) integrated in Submissions, tasker performance analytics
- Retrim, reject task mid-flow, auto-next task after submit
- Approved video record saved to approved_videos collection with full metadata

## Recent Fixes (Feb 2026)
- **Video auto-restart bug**: `<video>` src no longer uses `Date.now()` on every render. Memoized via `useMemo` keyed to `task.id` + `trimmed_path`. Removed `autoPlay` so video starts only when tasker clicks play. Typing in Prompt/Topic/Style no longer restarts the clip.
- **Submit redirect bug**: After submit, `autoNextTask` no longer navigates to `/` on errors or empty queue. It stays on the workspace and either loads the next task or shows a friendly inline message.
- **State reset on task switch**: When `taskId` changes, stale state (prompt, topic, linter, success/error) is cleared before `loadTask`, ensuring a clean editing surface for each new task.
