# SmartAttend AI — Security & Privacy Architecture

## 1. Authentication & Authorization
- **Password Hashing**: Argon2id (`argon2-cffi`). Zero plaintext passwords stored in source or database.
- **Session Tokens**: Short-lived signed JWT access tokens (15 min) + refresh token rotation (`7 days`).
- **Multi-College & Role RBAC**: Every sensitive endpoint enforces both role membership (`super_admin`, `college_admin`, `principal`, `hod`, `faculty`, `student`, `network_engineer`) and tenant/department ownership (`college_id`, `department_id`).

## 2. Camera & Network Credential Protection
- Camera/NVR RTSP credentials and connection strings are encrypted at rest with `ENCRYPTION_MASTER_KEY` (Fernet AEAD).
- API serializers strictly strip encrypted secrets and internal camera IPs/RTSP URLs from frontend responses.
- Frontend clients never establish direct connections to CCTV devices.

## 3. Biometric & Institutional Privacy (DPDP Act 2023 Alignment)
- Explicit `biometric_consents` records govern student enrollment.
- Biometric embeddings (`student_face_templates`) are encrypted at rest, versioned, and isolated from general operational tables.
- Students opting out or unable to be reliably recognized use a faculty-verified alternative manual verification workflow.
- All authentication, configuration, review, approval, and eCAP submission actions emit immutable `audit_logs`.

## 4. Transport, Rate Limiting & Runtime Controls
- **Login Rate Limiting**: Per-client sliding-window brute-force protection (`429 Too Many Requests` + `Retry-After`) in `backend/app/core/rate_limit.py` and Nginx `auth_limit` / `api_limit` zones.
- **HTTP Security Headers**: Backend and Next.js emit `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, `Content-Security-Policy` on API responses, `Cache-Control: no-store` on `/api/v1/*`, and `Strict-Transport-Security` in staging/production.
- **Startup Secret Guard**: `validate_production_settings()` prevents `APP_ENV=production` boot with default `CHANGE_ME` keys, `DEBUG=true`, wildcard CORS, or `AI_ALLOW_AUTO_SUBMIT_TO_ECAP=true`.
- **Least-Privilege Containers**: Both `backend.Dockerfile` and `frontend.Dockerfile` run as non-root user `smartattend` (`UID 10001`), while `/metrics` is denied at Nginx ingress.
