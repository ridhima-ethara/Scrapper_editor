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
- Multi-step tasker workflow (Review → Trim → Metadata → Prompt QC → Submit)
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
### Backend (FastAPI)
- [x] JWT auth with RBAC (admin, tasker, qr, pending)
- [x] Registration with @ethara.ai domain restriction
- [x] Login with brute force protection
- [x] Admin seeding on startup
- [x] Video discovery engine (yt-dlp search)
- [x] Task assignment engine
- [x] Tasker workflow (review, trim, metadata, prompt QC, submit)
- [x] Prompt linter (grammar, spelling, quality, gibberish detection)
- [x] Bypass request workflow
- [x] QR review endpoints (approve, reject prompt, reject video)
- [x] Admin dashboard metrics
- [x] User management (role, status)
- [x] Submissions view
- [x] Tasker performance analytics
- [x] Export system (CSV/XLSX via pandas)
- [x] Audit trail logging
- [x] Google Drive setup endpoint (service account)
- [x] MongoDB indexes

### Frontend (React)
- [x] Login/Register page with background image
- [x] Auth context with cookie-based sessions
- [x] Protected routes with role-based access
- [x] Admin Dashboard (metrics cards)
- [x] User Management (table with role dropdowns, status toggles)
- [x] Video Discovery page
- [x] Submissions page (3 tabs: approved/rejected/blacklisted)
- [x] Tasker Performance Analytics
- [x] Audit Logs page
- [x] Export page (CSV/XLSX)
- [x] Tasker Dashboard (task stats, active tasks)
- [x] Tasker Workspace (split-pane: video player + workflow panel)
- [x] QR Dashboard (stats overview)
- [x] QR Review Queue (expandable task cards)
- [x] Bypass Queue page
- [x] My Tasks page (filters)
- [x] Pending Page (awaiting role assignment)
- [x] Sidebar navigation (role-based links)
- [x] Topbar with user info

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

### P3 (Nice to Have)
- [ ] Keyboard shortcuts in workspace
- [ ] Bulk operations in admin
- [ ] Dark/light theme toggle
- [ ] CSV import for batch video URLs

## Next Tasks
1. Google Drive integration - admin uploads service_account.json
2. Video download pipeline with yt-dlp
3. FFmpeg-based video trimming
4. Auto-save mechanism
5. Lock timeout implementation
