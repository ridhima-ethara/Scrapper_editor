# PRD - AI Video Curation, Annotation, QC & Dataset Management Platform

## Original Problem Statement
Build a full AI Video Curation, Annotation, QC & Dataset Management Platform based on a comprehensive PRD document. The platform supports 3 user roles (Admin, Tasker, Quality Reviewer) with distinct dashboards and workflows for creating high-quality AI training datasets from YouTube video content.

## Architecture
- **Frontend**: React 19 + TailwindCSS + Radix UI + Phosphor Icons
- **Backend**: FastAPI + Motor (async MongoDB driver)
- **Database**: MongoDB
- **Video Processing**: yt-dlp (YouTube search & download), FFmpeg
- **Auth**: JWT + RBAC with @ethara.ai domain restriction
- **Storage**: Google Drive API (via service account)
- **Theme**: Teal + Black professional enterprise UI

## User Personas
1. **Admin** - Platform administrator managing users, discovering videos, reviewing submissions, exporting datasets
2. **Tasker** - Annotator reviewing videos, trimming clips, creating metadata & prompts, submitting tasks
3. **Quality Reviewer (QR)** - Reviews tasker submissions, approves/rejects prompts & videos, handles bypass requests

## Core Requirements
- JWT authentication with RBAC (3 roles + pending)
- Email domain restriction (@ethara.ai)
- Admin seeding on startup
- Video discovery engine (YouTube via yt-dlp)
- Task assignment with locking mechanism
- Multi-step tasker workflow (Review -> Trim -> Metadata -> Prompt QC -> Submit)
- Prompt linter with grammar/spelling/quality checks
- Linter bypass workflow
- QR review dashboard (approve/reject prompt/reject video)
- Admin dashboard with metrics
- User management (role assignment, activate/deactivate)
- Submissions view (approved/rejected/blacklisted tabs)
- Tasker performance analytics
- Export system (CSV/XLSX)
- Audit trail for all actions
- Google Drive integration (service account based)

## What's Been Implemented (2026-05-21)

### Iteration 1 - Full MVP
- JWT auth with RBAC, @ethara.ai domain restriction, brute force protection
- All 3 dashboards (Admin, Tasker, QR) with role-based sidebar nav
- Video discovery engine via yt-dlp (YouTube search)
- Task assignment engine, tasker workflow, QR review, bypass queue
- Prompt linter, metadata forms, export system, audit logs

### Iteration 2 - Bug Fixes (2026-05-21)
- Fixed: yt-dlp PATH issue (used full path /root/.venv/bin/yt-dlp)
- Fixed: Search queries were too long/verbose - shortened to key terms
- Fixed: Thumbnail parsing (thumbnails array instead of thumbnail field)
- Added: 38 pre-seeded categories from CSV (4 main categories: AV_SYNC, DIALOGUE, ACTION, EMOTING)
- Changed: Discovery & Workspace forms use dropdown selectors instead of free text
- Auto-fill: Description populates when subcategory is selected

## Prioritized Backlog
### P0 (Critical - Next)
- [ ] Real video download pipeline (yt-dlp download to local/Drive)
- [ ] Google Drive upload integration (needs service_account.json from admin)
- [ ] Video trimming with FFmpeg (actual clip extraction)

### P1 (High)
- [ ] Auto-save every 30 seconds for tasker workspace
- [ ] Task lock timeout (30 min release mechanism)
- [ ] Responsive mobile layout
- [ ] Password reset flow

### P2 (Medium)
- [ ] Advanced prompt linter (API-powered grammar checking)
- [ ] Notification system
- [ ] Search and filter for all tables
- [ ] Pagination for all list views
- [ ] Performance score calculation

## Next Tasks
1. Google Drive integration - admin uploads service_account.json
2. Video download pipeline with yt-dlp
3. FFmpeg-based video trimming
4. Auto-save mechanism
5. Lock timeout implementation
