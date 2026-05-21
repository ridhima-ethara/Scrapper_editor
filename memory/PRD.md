# PRD - AI Video Curation, Annotation, QC & Dataset Management Platform

## Architecture
- **Frontend**: React 19 + TailwindCSS + Radix UI + Phosphor Icons
- **Backend**: FastAPI + Motor (async MongoDB)
- **Database**: MongoDB  
- **Video**: yt-dlp + FFmpeg
- **Auth**: JWT + RBAC (@ethara.ai)
- **Storage**: Google Drive API (service account → folder 173bRvzxI_DrLRDPuc3EHi0Vhgssk1ylf)
- **Grammar**: language_tool_python
- **Theme**: Teal + Black, rounded cards, shadows, hover animations

## Implemented (Iterations 1-4)

### Core Platform
- JWT auth with RBAC (admin, tasker, qr, pending) + @ethara.ai domain restriction
- Admin seeding, brute force protection, password reset
- 38 pre-seeded categories from CSV with dropdown selectors

### Admin Dashboard
- Clickable metric cards with detail popups (users, videos, tasks)
- Cron job status panel (Start/Stop, discovered count, cycles, errors)
- User Management with search, role assignment, status toggle, password reset modal
- Submissions with Approved/Rejected/Blacklisted tabs + integrated Export (CSV/Excel)
- Tasker Performance Analytics, Audit Logs

### Cron Job (24/7)
- Auto-discovers videos for all 38 categories continuously
- Content-type filters: no music, no commentary for sports, animated for animated
- 2-minute delay between categories, auto-starts on backend startup

### Tasker Workspace
- Step-by-step flow: Review → Trim → Metadata → Prompt QC → Submit
- Trim UI: Range slider + number inputs (no arrows) + trimmed preview
- Auto-download (yt-dlp) on approve, FFmpeg trim + Drive upload on save
- Metadata auto-fill: video_file, duration_seconds, resolution, fps
- 200 word prompt limit with live counter
- Retrim option (go back to TRIM step)
- Reject/Skip task mid-flow (moves to blacklisted with reason)
- Auto-populate next task after submission

### QR Review Dashboard
- Grammar/punctuation check via language_tool_python
- Approve / Reject Prompt (→ SBQ rework) / Reject Video (→ blacklisted)
- Bypass request queue for admin + QR

### Google Drive
- Service account auto-seeded, uploads to shared folder
- Trimmed clips auto-uploaded with public shareable link

## Backlog
- [ ] Auto-save every 30s
- [ ] Task lock timeout (30-min release)
- [ ] Responsive mobile layout
- [ ] Custom video player controls
- [ ] Notification system
