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

## Sourcing Pipeline (Feb 2026)
`/app/backend/sourcing.py` is the central heuristics + validation module. Per-query flow:

1. **Query variants** (`query_variants`) — every search ends with `1080p` + universal negatives (`-shorts -trailer -teaser -promo -reaction -lyrics`) plus category-specific negatives (e.g. `-broadcast -official -highlights -commentary` for sports / high motion).
2. **Text-risk reject** (`is_text_risky`) — regex scan over title/channel/description for `shorts|trailer|teaser|promo|pov|gopro|onboard|dashcam|broadcast|live|highlights|official|montage|compilation|top \d+|best of|tutorial|how to|lesson|music video|dance cover|full performance|lyrics|scene|movie|film|reaction|review`. Fast pre-filter before any metadata fetch.
3. **Metadata enrichment** — for survivors, a second yt-dlp call (with cookies) returns real `width/height/fps/asr/duration/is_live/webpage_url`.
4. **Technical assessment** (`assess_video`) — hard rules: resolution ∈ {1920x1080, 1280x720}; 16:9 aspect (±3 % tolerance); fps ∈ {24,25,30,50,60}; asr ∈ {44100,48000} when present; duration ∈ [30 s, 2 h]; reject `is_live` / `/shorts/` URLs.
5. **Dedupe + insert** — `seen_ids` cache per cycle plus `candidate_videos.find_one` guard.

Cron stats now expose `total_rejected` + `reject_breakdown {text_risk, tech_fail, enrich_fail, duplicate}` for the admin dashboard.

## Path-agnostic Binary Resolution + yt-dlp Self-Heal (Feb 2026)
**Production failure**: deploys were silently breaking because `/root/.venv/bin/yt-dlp` doesn't exist on the production container (different install location vs preview). Every download failed with `[Errno 2] No such file or directory`. Same class of failure as the ffmpeg disappearance from previous rounds.

**Permanent fix**:
1. **`resolve_bin(name)`** in `drive_utils.py` is a path-agnostic resolver. Tries known install prefixes (`/root/.venv/bin`, `/usr/local/bin`, `/usr/bin`, `/opt/...`) then falls back to `shutil.which()`. Caches the first hit and auto-invalidates if the cached path disappears mid-session.
2. **All hardcoded binary paths replaced** in `server.py`, `drive_utils.py`, and `cron_job.py` (yt-dlp + ffmpeg + ffprobe — 7 call sites in total).
3. **`ensure_ytdlp_installed()`** runs on every backend startup alongside `ensure_ffmpeg_installed()`. Runs `pip install --upgrade --pre 'yt-dlp[default]'` (180 s cap) when the binary is missing. Result logged.
4. **`/api/health/system`** now reports `ytdlp.installed/path/version` alongside ffmpeg. **Settings page** gained a "YouTube Downloader" status card.

**Result**: ffmpeg version mismatches (5.x preview vs 7.x production) no longer matter — both speak the same trim command. yt-dlp missing in production no longer matters — startup self-heals before the first request lands.

## Production Hardening — 5 Failure Modes Mitigated (Feb 2026)
Targeted fixes for the production failure modes the user reported:

1. **Container sleep / restart** → in-flight downloads die silently leaving tasks stuck in `download_status="downloading"`. New `resurrect_stuck_downloads()` runs on every backend startup, finds any task in that state older than 15 minutes, and re-queues the download as a fresh background task. Tasker sees the spinner clear automatically.

2. **OOM crash** → unbounded yt-dlp downloads can balloon to multi-GB on long-form videos. Added `--max-filesize 1500M` (1080p tier) and `800M` (720p tier) to every download strategy. ffmpeg trim also gains `-fs 200M` to cap output size as a second line of defence.

3. **Stuck FFmpeg subprocess** → trim now uses `-nostdin`, force-kills the process on `asyncio.TimeoutError`, then `proc.wait()`-reaps so the OS reclaims the pid + memory pages. Half-written output files are removed.

4. **yt-dlp hanging** → per-strategy timeout already tightened to 90–120 s; the kill path now also `proc.wait()`-reaps. With the file-size cap above, a runaway download self-terminates.

5. **Long blocking request** → `POST /api/tasks/{id}/submit` now returns within ~50 ms. Drive video upload + JSON metadata snapshot + audit + notification all execute in `_background_finalise_submission()`. `drive_upload_status` field on the task records the outcome (`pending → completed | failed`) so admins can spot any backlog.

6. **Disk fill** → `prune_stale_cache_files()` runs on startup, deletes anything in `/app/backend/downloads` or `/app/backend/trimmed` older than 3 days.

## FFmpeg Self-Healing (Feb 2026)
The container environment keeps losing `/usr/bin/ffmpeg` on restarts, silently breaking the trim step (downloads worked, but no cached clip appeared).
Three permanent safeguards now in place:
1. **`ensure_ffmpeg_installed()`** runs on every backend startup — checks for `/usr/bin/ffmpeg` + `/usr/bin/ffprobe` and triggers `apt-get install -y ffmpeg` (180 s cap) if either is missing. Result is logged.
2. **`trim_video_ffmpeg()`** now short-circuits with a clear error log if the binary is missing instead of producing a silent empty file.
3. **`GET /api/health/system`** + new "Trim Engine" card on the Settings page surface `ffmpeg.installed / path / version` so admins see the status at a glance — no more debugging through supervisor logs.

## Cookies & Download Flow — Bulletproof Refactor (Feb 2026)
**Root causes**:
1. `check_cookies_health()` was invoking `yt-dlp --dump-json` against a hard-coded test video (Rick Roll) which now returns "format not available" due to YouTube's PO Token enforcement → returncode 1, empty stdout. The health check then returned `expired` or, when an exception bubbled, `error` — surfacing as "Cookies uploaded! Status: error" in the UI.
2. With a stale cookies file, yt-dlp downloads were **hanging indefinitely** (rc=124 timeout, no stderr). The download wrapper had a 300 s per-strategy timeout × 3 cookie strategies = 15-minute stalls before the no-cookie fallback even ran. That's why "we are not able to get the trimmed videos."

**Fixes**:
- New **`validate_cookies_content()`** does a pure-text inspection of the uploaded cookies.txt — checks for at least one YouTube auth cookie (SAPISID / __Secure-3PSID / LOGIN_INFO / etc.). Fast, deterministic, can never hang.
- **`check_cookies_health()`** now delegates to `validate_cookies_content` instead of calling yt-dlp; statuses are `healthy / invalid / not_configured`.
- New **`probe_cookies_with_ytdlp(timeout_seconds=12)`** is the optional live probe with a hard 12 s cap (uses a more permissive test video). Exposed at `POST /api/cookies/probe`.
- **`download_video()`** restructured: cookie strategies reduced to ONE attempt, then fast no-cookie fallbacks (90 s per strategy). Subprocess is force-killed on timeout so we never leak zombies. Worst case stall: ~4 minutes for 4 strategies vs the previous 15+.
- **Upload endpoint** rejects obviously-invalid cookies *before* writing the file, so a stale upload can't keep silently breaking downloads.
- **SettingsPage** shows the new content-based message verbatim (e.g. "Valid YouTube cookies detected (9 auth cookies, 21 entries)"). New "Live yt-dlp probe" button for an optional deep check.

**Verified end-to-end**: real candidate video `lxU5OxZfJcw` now downloads successfully (834 KB file produced). Lint clean.

## Drive Public Sharing + Metadata Backup (Feb 2026)
- Every Drive upload (videos AND the new metadata JSON snapshots) now has `type=anyone, role=reader` permission applied automatically via `_make_public()` in `drive_utils.py`. Idempotent — already-shared files are a no-op.
- New helper `upload_metadata_json(db, payload, filename)` writes a per-submission JSON file to a `T2AV Meta Data` subfolder inside the same Shared Drive. The folder is auto-discovered or created on first use and the folder ID is cached in `settings.metadata_drive_folder_id`.
- Hooked into `/api/tasks/{id}/submit` — every submission now produces a JSON snapshot containing: candidate name/email/user_id, task_id, video metadata (resolution/fps/asr/duration/trim_start_end/youtube_url/title/channel), category/subcategory/description, topic/prompt/style/word_count, QC state (linter passed, bypass status, snapshot, checked_at), Drive video link/file_id, submitted_at, exported_at. Filename pattern: `{tasker_name}__{task_id}.json`.
- Backfilled the public-link permission on the 4 pre-existing video files in `T2AV Video links`.

## Notifications + Profile + QR Actions (Feb 2026)
- **Notifications inbox** (`/api/notifications`): per-user with unread counter. Fan-out helpers `notify_user()` and `notify_role()` push events into the `notifications` collection. Hooked into: task approved → tasker; prompt issue → tasker; task rejected → tasker; bypass requested → all QRs; new submission → all QRs; QR picks up own task → self.
- **Bell in Topbar** polls `/api/notifications` every 30 s. Unread badge + dropdown. Clicking a notification routes the user to the relevant page and marks it read. `Mark all read` button included.
- **Profile dropdown** in Topbar: avatar with initials, full identity card (name/email/active role/all roles/status/tasks completed), shortcuts to Manage Users / Activity Log / Platform Settings (role-gated), and Sign Out.
- **QR action rename + new "Send to Self"**:
  - `Reject prompt` → "Prompt Issue · SBQ to Tasker" (unchanged backend behaviour)
  - `Reject video` → "Reject Task"
  - **NEW** "Send to Self" — `POST /qr/tasks/{id}/review {action:"send_to_self"}` reassigns the task to the QR as an SBQ rework, resets `step=METADATA`, clears the linter, and the UI jumps the QR straight into the workspace on that task.
- **Layout alignment**: Admin/Tasker/QR dashboards + Review Queue all use `max-w-7xl mx-auto space-y-6` so content edges line up identically.

## Recent Fixes (Feb 2026)
- **Prompt-edit invalidates QC**: the linter now stores a `prompt_snapshot`. Saving metadata with a different prompt wipes `linter_result`; the `/submit` endpoint additionally guards against stale snapshots and rejects with a clear message. UI shows an amber "Prompt edited — run Prompt QC again" warning and disables the submit button.
- **Misleading trim copy**: "Trim saved! Uploading to Drive..." replaced with "Trim saved. Preparing the cached clip..." — Drive upload only happens on final submit (already correct further down the flow).
- **QR Dashboard parity**: now uses the same clickable `StatCard`+`DetailModal` pattern as Admin/Tasker. Pending Reviews / Bypass / Active Taskers / Approved (You) are all clickable; recent submissions table rows navigate straight into the review queue. Added a top-performing-taskers leaderboard.
- **Login page redesign**: split-pane layout — branded marketing copy on the left, glassmorphism auth card on the right. Animated colour orbs + subtle grid mask replace the old static photo. Pill role tabs, depth via backdrop-blur, and a 1080p/48 kHz/8–15 s stats strip reinforce the platform's spec.

## Multi-Role + QR UX (Feb 2026)
- Users now carry a `roles: [...]` array (allowed roles) AND a `role` (currently-active role driving the dashboard view). `seed_admin`, `register`, and a startup `backfill_user_roles()` migration keep `roles` in sync.
- **Admin UI** (`UserManagement.js`): the single-role `<select>` is replaced with a checkbox popover (`RoleMultiSelect`) — admins can grant any combination of `admin/tasker/qr/pending`. Endpoint `PUT /api/admin/users/{id}/role` accepts either `{role: "x"}` (legacy) or `{roles: [...]}` (new).
- **Role switcher** (`Topbar.js`): visible when the user has more than one role. Calls `POST /api/auth/switch-role`, which reissues the access-token JWT with the new role and persists `role` on the user doc. 403s if the user tries to switch into a role they don't have.
- **QR Review Queue search**: `GET /api/qr/tasks?q=...` filters by `tasker_name` / `tasker_email` (case-insensitive regex). Frontend has a debounced search bar.
- **QR edit-then-approve**: `prompt`, `topic`, `style` are inline-editable on the expanded review panel. On Approve, the modified values are sent in the request body, persisted to the task (with `qr_edited=true` + timestamp), and reflected in the saved `approved_videos` record. `POST /api/qr/tasks/{id}/review` returns `edits_applied: [...]` so the UI can show what changed.

## 48 kHz Audio Guarantee (Feb 2026)
Three layers of defense to ensure every submitted clip carries 48 kHz audio:

1. **Discovery filter** (`sourcing.py`): `ALLOWED_ASR = {48000}` — videos reporting any other sample rate are rejected before they ever enter the queue.
2. **Trim-time resample** (`drive_utils.trim_video_ffmpeg`): every FFmpeg trim now runs `-c:a aac -ar 48000 -ac 2 -b:a 192k` so the cached clip is always 48 kHz stereo AAC regardless of source.
3. **Submission gate** (`server.validate_relevance`): probes the actual bytes on disk via `ffprobe` and fails with `AUDIO_SAMPLE_RATE` if the file isn't exactly 48 kHz. The probed value is also stored on the task as `audio_sample_rate` so the workspace UI can show it.

Frontend (`TaskerWorkspace.js`): the info bar above the player now shows audio sample rate in emerald (when 48 kHz) or red (anything else) — taskers see compliance status at a glance.

## Grammar / Spelling / Punctuation Service (Feb 2026)
`/app/backend/grammar.py` wraps the **LanguageTool public HTTP API** (`https://api.languagetool.org/v2/check`) — Java-free, async, with a pooled `httpx.AsyncClient`. Configurable via `LANGUAGETOOL_URL` env var for self-hosted instances.

- Issues are mapped to three buckets: `SPELLING`, `GRAMMAR`, `PUNCTUATION`
- Errors surface (no silent passes) — log + return `{"error": ...}` to the caller
- Wired into BOTH the tasker `/api/tasks/{id}/lint` endpoint AND `/api/qr/grammar-check` so the same check runs in tasker + QR flows
- Diagnostic: `GET /api/admin/grammar-health` probes the service with a known typo and returns `healthy/detected_issues/summary/error`
- Tests: `/app/backend/tests/test_grammar.py` (6 cases — clean, spelling, punctuation, grammar, empty, replacements). Run with `pytest tests/test_grammar.py --asyncio-mode=auto`.

## Recent Fixes (Feb 2026)
- **Video auto-restart bug**: `<video>` src no longer uses `Date.now()` on every render. Memoized via `useMemo` keyed to `task.id` + `trimmed_path`. Removed `autoPlay` so video starts only when tasker clicks play. Typing in Prompt/Topic/Style no longer restarts the clip.
- **Submit redirect bug**: After submit, `autoNextTask` no longer navigates to `/` on errors or empty queue. It stays on the workspace and either loads the next task or shows a friendly inline message.
- **State reset on task switch**: When `taskId` changes, stale state (prompt, topic, linter, success/error) is cleared before `loadTask`, ensuring a clean editing surface for each new task.
