# SmartAttend AI — System Architecture

## 1. Overview

SmartAttend AI is a multi-college, enterprise-grade AI CCTV attendance generation, network infrastructure monitoring, faculty verification, and eCAP integration platform.

## 2. Three Core Architectural Decisions

### Decision 1: Vendor-Agnostic CCTV Integration
- SmartAttend AI **never** hardcodes support to a single camera or recorder manufacturer.
- `backend/app/cctv/` defines a canonical `CCTVDeviceAdapter` protocol and vendor capability registry supporting:
  - **Hikvision** (ISAPI / RTSP / ONVIF Profile S)
  - **Dahua** (HTTP/CGI / RTSP / ONVIF Profile S)
  - **Generic ONVIF** (WS-Discovery / Profile S / Profile T where supported)
  - **Analog NVR/DVR Channels** (multi-channel RTSP channel mapping behind NVR/DVR units)
  - **Simulated Adapter** (development & offline verification until college IT authorisation)
- Because ONVIF feature completeness varies across hardware models and firmware, each device stores a negotiated capability profile (`supports_onvif`, `supports_rtsp`, `supports_ptz`, `substream_uri_template`).

### Decision 2: Backend-Mediated Camera & Stream Access (Zero Direct Frontend Connections)
- Frontend browsers **never** connect directly to CCTV cameras, NVRs, or RTSP ports, and **never** receive raw RTSP URLs or camera passwords.
- `backend/app/cctv/` and `backend/app/streaming/` hold encrypted device credentials (`ENCRYPTION_MASTER_KEY`) and manage all connections inside the campus VLAN/VPN boundary.
- Authorized previews for admins/monitoring are delivered only as authenticated, rate-limited, short-lived backend-proxied stream tokens or sanitized snapshots, while the AI pipeline consumes controlled internal frames from `streaming/`.

### Decision 3: Strict Separation of Networking & AI Processing
- `backend/app/networking/` is completely independent of `backend/app/ai/`.
- Campus switches, routers, VLANs, NVR/DVR hosts, servers, and cameras are monitored continuously for reachability, ICMP/TCP latency, link topology, and stream uptime—even when AI inference services or GPU nodes are offline or disabled.
- Network health failures raise infrastructure alerts without crashing attendance governance or dashboard operations.

## 3. Core Attendance Governance Invariant

**AI never directly posts attendance to the college eCAP portal.**
1. `streaming/` supplies scheduled period frames to `ai/`.
2. `ai/` generates period attendance suggestions (`GENERATED` → `PENDING_VERIFICATION`) with confidence scores and model versions; uncertain predictions default to `NEEDS_REVIEW`.
3. Assigned faculty verify, edit, save drafts, and explicitly approve (`APPROVED_BY_FACULTY` → `READY_FOR_ECAP`).
4. Only after explicit faculty approval does `integrations/ecap/` submit via an idempotent adapter (`POSTED_SUCCESSFULLY`), keeping eCAP as the official institutional attendance record.

## 4. Multi-College Isolation

Every college onboarded into SmartAttend AI is represented by `colleges.id` (`college_id`), scoping departments, academic years, network sites/devices, NVR/DVRs, cameras, timetables, attendance sessions, and user accounts. Super Admins manage cross-college onboarding; College Admins, Principals, HODs, Faculty, and Students are strictly isolated to their assigned college and permitted departments/classes.

## 5. Bulk Data Import, Mapping & Rollback Engine

- **Storage Tables**: `import_jobs`, `import_files`, `import_mappings`, `import_errors`, and `import_history` track every uploaded file, college-specific mapping profile, row validation issue, and record mutation.
- **File Security**: Uploads validate extensions (`.xlsx`, `.xls`, `.csv`), archive/OLE2 signatures, embedded VBA macro absence, size/row/column caps, and formula injection neutralization on both import and export.
- **Configurable Column Mapping**: Colleges save custom column header mappings (`import_mappings`) combined with automatic alias resolution across heterogeneous institutional ERP spreadsheets.
- **Transactional Execution & Rollback**: Confirming an import commits valid rows inside database transactions (offloaded to background tasks above `IMPORT_BACKGROUND_THRESHOLD`) and supports deterministic job-level rollback whenever downstream attendance/timetable dependencies do not block reversal.
