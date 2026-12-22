# SmartAttend AI — Linux Production Deployment & Operations Guide

## 1. Prerequisites
- Ubuntu 22.04+ / RHEL 9+ host inside the college network or VPN perimeter
- Docker Engine 26+ with Docker Compose v2 plugin
- Institutional TLS certificate (`fullchain.pem`, `privkey.pem`) for Nginx HTTPS
- Authorised Postgres credentials, 32+ character `JWT_SECRET_KEY`, and valid Fernet `ENCRYPTION_MASTER_KEY`

Generate keys safely on Linux:
```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## 2. Production Configuration (`.env`)
Copy `.env.example` to `.env` (`chmod 600 .env`) and configure:
- `APP_ENV=production`
- `DEBUG=false`
- `JWT_SECRET_KEY=<generated 48+ char secret>`
- `ENCRYPTION_MASTER_KEY=<generated Fernet key>`
- `CORS_ORIGINS=["https://smartattend.college.edu"]`
- `AI_ALLOW_AUTO_SUBMIT_TO_ECAP=false` (mandatory invariant)
- Keep `CCTV_ADAPTER_MODE=simulated` and `ECAP_ADAPTER_MODE=simulated` until college IT provides authorised network access and integration credentials.

When `APP_ENV=production`, backend startup runs `validate_production_settings()` and refuses to boot if default `CHANGE_ME` secrets, wildcard CORS, or `DEBUG=true` are present.

## 3. Deploy with Docker Compose
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```
The `backend-migrate` service runs `python -m alembic upgrade head` against PostgreSQL 16 before `backend` starts. Prometheus (`127.0.0.1:9090`) and Grafana (`127.0.0.1:3001`) bind only to localhost so internal metrics are never exposed directly on public interfaces.

## 4. TLS / HTTPS Termination (`Nginx`)
Mount institutional certificates into `./infrastructure/nginx/certs/` and enable the HTTPS server block in `infrastructure/nginx/nginx.conf`. Public access to `/metrics` is denied at Nginx (`deny all`), and `/api/v1/auth/login` is protected by both Nginx `auth_limit` and FastAPI's sliding-window login limiter.

## 5. Verification, Backup & Recovery
Verify live runtime invariants after deployment:
```bash
python3 scripts/verify_deployment.py https://smartattend.college.edu
```
Create compressed PostgreSQL backups (cron / scheduled maintenance):
```bash
./scripts/backup_postgres.sh /var/backups/smartattend
```
Restore from backup:
```bash
./scripts/restore_postgres.sh /var/backups/smartattend/smartattend_smartattend_db_YYYYMMDDTHHMMSSZ.sql.gz
```

## 6. Production Readiness Checklist
- [ ] `.env` secrets replaced (`JWT_SECRET_KEY`, `ENCRYPTION_MASTER_KEY`, `POSTGRES_PASSWORD`)
- [ ] `APP_ENV=production` and `DEBUG=false` confirmed
- [ ] TLS certificates mounted in Nginx and HSTS enabled
- [ ] Daily cron configured for `scripts/backup_postgres.sh`
- [ ] Prometheus alert rules loaded (`infrastructure/prometheus/alerts.yml`)
- [ ] GitHub Actions CI/CD `production` environment protection rule enabled
- [ ] College IT sign-off obtained before switching CCTV/eCAP adapters out of `simulated` mode
