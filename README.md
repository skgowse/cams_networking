# SmartAttend AI

Multi-college, vendor-agnostic CCTV attendance, network topology monitoring, faculty verification, and eCAP integration platform.

## Core Architectural Principles

1. **Vendor-Agnostic CCTV**: Supports Hikvision, Dahua, Uniview, generic ONVIF profiles, analog NVR/DVR channels, and simulated adapters via `backend/app/cctv/`.
2. **Backend-Mediated Device Security**: The frontend never connects directly to CCTV cameras or receives raw RTSP URLs/credentials.
3. **Networking Decoupled from AI**: `backend/app/networking/` monitors cameras, NVRs, switches, servers, and connectivity independently of `backend/app/ai/`.
4. **Faculty Governance**: AI never posts directly to eCAP; faculty verification and explicit approval are mandatory.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Network Configuration Guide](docs/NETWORK_CONFIGURATION_GUIDE.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Security & Privacy](docs/SECURITY.md)
- [Deployment & Operations](docs/DEPLOYMENT.md)

## Local Quick Start

```bash
# Backend
cd backend
python -m venv .venv
# Activate venv, then:
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev
```
