# SmartAttend AI — API Documentation (Phase 1–9)

Base URL: `/api/v1`

## Health, Auth & System
- `GET /health/live`, `GET /health/ready`, `GET /metrics`
- `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `GET /api/v1/auth/me`
- `GET /api/v1/system/architecture-status`

## Multi-College Onboarding (`/api/v1/colleges`)
- `GET/POST /api/v1/colleges`, `GET/PATCH /api/v1/colleges/{college_id}`, `GET /api/v1/colleges/{college_id}/departments`
- `POST /api/v1/colleges/{college_id}/onboarding/{admin|academics|infrastructure|complete}`

## Independent Network & Topology (`/api/v1/network/colleges/{college_id}`)
- `GET /topology`, `GET/POST /sites`, `GET/POST /vlans`, `GET/POST /devices`, `PATCH /devices/{device_id}`, `GET /devices/{device_id}/logs`, `POST /links`, `DELETE /links/{link_id}`, `POST /probe`

## Multi-Vendor CCTV, NVR/DVR & Streaming (`/api/v1/cctv/...`, `/api/v1/streams/...`)
- `GET /classrooms`, `GET/POST /nvr-dvrs`, `PATCH /nvr-dvrs/{nvr_id}`, `GET/POST /cameras`, `PATCH /cameras/{camera_id}`, `POST /cameras/health-check`, `GET /cameras/{camera_id}/logs`
- `POST /cameras/{camera_id}/discover`, `GET/POST /sessions`, `POST /sessions/{session_id}/stop`, `GET /sessions/{session_id}/preview-frame`

## Monitoring & AI Processing (`/api/v1/monitoring/...`, `/api/v1/ai/...`)
- `GET /overview`, `POST /refresh-probes`
- `GET/POST /model-versions`, `POST /colleges/{college_id}/students/{student_id}/consent`, `POST /colleges/{college_id}/students/{student_id}/templates`, `POST /colleges/{college_id}/process-period`, `POST /evaluate`

## Dynamic Timetable (`/api/v1/timetable/colleges/{college_id}`)
- `GET /setup-options`, `GET/POST /periods`, `GET/POST /versions`, `GET/POST /entries`, `PATCH /entries/{entry_id}`

## Faculty Verification, eCAP Submission & Corrections (`/api/v1/attendance/colleges/{college_id}`)
- `GET /sessions`, `GET /sessions/{session_id}`, `GET /my-attendance`
- `POST /sessions/{session_id}/draft` — Assigned faculty saves verification decisions without altering AI predictions.
- `POST /sessions/{session_id}/approve` — Assigned faculty explicitly confirms and approves (`422` if any `NEEDS_REVIEW` remains).
- `POST /sessions/{session_id}/submit-ecap` — Idempotent eCAP submission requiring `AttendanceApproval` (`409` if unapproved; supports safe retry on `SUBMISSION_FAILED`).
- `GET /sessions/{session_id}/ecap-submissions` — Submission transaction & reference history.
- `POST /records/{record_id}/corrections`, `GET /corrections`, `PATCH /corrections/{correction_id}` — Post-submission correction request & HOD review workflow.

## Bulk Data Import & Export (`/api/v1/imports`)

- `GET /categories` — Lists supported import categories (`departments`, `faculty`, `students`, `classrooms`, `subjects`, `timetable`, `cameras`, `nvr_dvrs`) and institutional column aliases.
- `GET /templates/{category}?file_format=csv|xlsx` — Downloads pre-formatted CSV or Excel template.
- `GET /colleges/{college_id}/mappings`, `POST /colleges/{college_id}/mappings` — Reads and saves college-specific column mapping profiles.
- `POST /colleges/{college_id}/upload` — Uploads `.xlsx`, `.xls`, or `.csv` file with magic-byte/macro/formula checks and auto-maps columns.
- `POST /colleges/{college_id}/jobs/{job_id}/validate` — Validates rows against DB constraints, duplicates (`skip`/`update`/`reject`), FKs, and timetable conflicts.
- `GET /colleges/{college_id}/jobs/{job_id}/errors/download?file_format=csv|xlsx` — Downloads row-level validation error report.
- `POST /colleges/{college_id}/jobs/{job_id}/confirm` — Commits valid rows inside a college-scoped transaction (background tasks for large files).
- `POST /colleges/{college_id}/jobs/{job_id}/rollback` — Safely reverts records created or updated by a specific import job when no external dependencies block reversal.
- `GET /colleges/{college_id}/history`, `GET /colleges/{college_id}/jobs/{job_id}/history` — Lists college import jobs and mutation audit trails.
- `GET /colleges/{college_id}/export/{category}?file_format=csv|xlsx` — Exports sanitized college-scoped datasets without credentials or password hashes.
