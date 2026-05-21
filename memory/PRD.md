# PRD - AI Video Curation Platform

## Architecture
React + FastAPI + MongoDB + yt-dlp + FFmpeg + Google Drive (SA) + language_tool_python

## Key Flow (Updated)
1. **Approve** → Move to TRIM step (no download)
2. **Trim** → yt-dlp --download-sections downloads ONLY the trimmed clip to cache → shows local video player (not YouTube embed)
3. **Metadata/Prompt** → Fill metadata + prompt (5-180 words) → Run linter
4. **Submit** → Upload cached clip to Drive → Save Drive link + full metadata to MongoDB → Auto-next task

## Drive Status
- Service account: service-account@example-project.iam.gserviceaccount.com
- Shared folder: 173bRvzxI_DrLRDPuc3EHi0Vhgssk1ylf
- **KNOWN ISSUE**: Service accounts have 0 storage quota - cannot upload to personal "My Drive" folders. Fix: Create a **Shared Drive** (Team Drive) instead of using a personal folder, OR set up domain-wide delegation.

## Implemented Features
- JWT auth + RBAC (@ethara.ai), admin seeding, password reset
- 38 pre-seeded categories, 24/7 cron job, clickable dashboards
- Dual-handle timeline slider with zoom for long videos
- Bidirectional sync: slider ↔ number inputs
- yt-dlp --download-sections for partial downloads
- Local video cache + serve via /api/tasks/{id}/video
- 5-180 word prompt limit, relevance validation, grammar check
- QR review, bypass queue, audit logs, export

## Backlog
- [ ] Fix Drive: Switch to Shared Drive or domain-wide delegation
- [ ] Auto-save (30s)
- [ ] Task lock timeout (30-min)
- [ ] Mobile responsive
