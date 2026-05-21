# PRD - AI Video Curation Platform

## Architecture
React 19 + FastAPI + MongoDB + yt-dlp + FFmpeg + Google Drive (SA) + language_tool_python

## Implemented (Iterations 1-5)

### Auth & Users
- JWT+RBAC, @ethara.ai domain, admin seeding, brute force, password reset

### Admin Dashboard  
- Clickable metric cards with detail modals, cron panel (Start/Stop), user/dataset/productivity metrics
- User Management: search, role assign, status toggle, password reset
- Submissions: Approved/Rejected/Blacklisted tabs + integrated Export (CSV/Excel)
- Analytics, Audit Logs, Video Discovery

### Cron Job (24/7)
- 38 categories auto-discovery, content-type filters, 2min delay

### Tasker Dashboard & Workspace
- Clickable stat cards with detail modals (tasks info, Continue button)
- Dual-handle trim slider + precise number inputs + preview
- 5-180 word prompt limit with live counter
- Drive link required for submission
- Relevance validation (category match, duplicate check, duration, drive link)
- Auto-fill metadata: video_file, duration_seconds, resolution, fps
- Retrim option, Reject/Skip mid-flow, Auto-next task
- Background: yt-dlp download → FFmpeg trim → Drive upload to folder 173bRvzxI_DrLRDPuc3EHi0Vhgssk1ylf

### QR Dashboard
- Grammar check (language_tool_python), Approve/Reject prompt/video
- Approved: saves full record to approved_videos collection with all metadata
- Bypass request queue for Admin + QR

### Google Drive
- Service account auto-seeded, uploads to shared folder, public links

## Backlog
- [ ] Auto-save (30s) for workspace
- [ ] Task lock timeout (30-min release)  
- [ ] Mobile responsive
- [ ] Custom video player controls
