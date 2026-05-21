# PRD - AI Video Curation, Annotation, QC & Dataset Management Platform

## Original Problem Statement
Build a full AI Video Curation, Annotation, QC & Dataset Management Platform. 3 user roles (Admin, Tasker, QR). Features: JWT auth with RBAC, video discovery from YouTube via yt-dlp, task assignment, tasker workflow, QR review, admin dashboard, export, audit logs.

## Architecture
- **Frontend**: React 19 + TailwindCSS + Radix UI + Phosphor Icons
- **Backend**: FastAPI + Motor (async MongoDB)
- **Database**: MongoDB
- **Video**: yt-dlp (YouTube search & download), FFmpeg (trimming)
- **Auth**: JWT + RBAC with @ethara.ai domain restriction
- **Storage**: Google Drive API (service account)
- **Theme**: Teal + Black professional enterprise UI

## What's Been Implemented

### Iteration 1 - Full MVP (2026-05-21)
- JWT auth with RBAC, @ethara.ai domain restriction, brute force protection
- All 3 dashboards (Admin, Tasker, QR) with role-based sidebar nav
- Video discovery, task assignment, tasker workflow, QR review, bypass queue
- Prompt linter, metadata forms, export system, audit logs

### Iteration 2 - Category Pre-fill & yt-dlp Fix (2026-05-21)
- Fixed yt-dlp PATH issue, shortened search queries
- Seeded 38 categories from CSV, dropdown selectors

### Iteration 3 - Cron Job, Drive, Password Reset, Trim UI (2026-05-21)
- **24/7 Background Cron Job**: Auto-discovers videos for all 38 categories with content filters (no music, no commentary for sports, animated for animated categories). 2-min delay between categories.
- **Google Drive Integration**: Service account auto-seeded, real upload via googleapiclient
- **Auto Download + Upload Pipeline**: Video auto-downloads (yt-dlp) on approve, FFmpeg trims on save, auto-uploads trimmed clip to Drive
- **Admin Password Reset**: Admin can reset any user's password from User Management
- **Redesigned Trim UI**: Range slider bar + precise input boxes (no arrow buttons) + trimmed video preview + duration indicator + Drive link display
- **Admin Dashboard**: Live cron job status panel with Start/Stop controls, auto-refresh every 15s

## Prioritized Backlog
### P0 (Next)
- [ ] Auto-save every 30 seconds for tasker workspace
- [ ] Task lock timeout (30 min release mechanism)

### P1 (High)
- [ ] Responsive mobile layout
- [ ] Video player controls (play/pause/seek)
- [ ] Bulk video discovery (all categories at once)

### P2 (Medium)
- [ ] Notification system
- [ ] Advanced prompt linter (API-powered)
- [ ] Pagination for all list views
- [ ] Performance score calculation
