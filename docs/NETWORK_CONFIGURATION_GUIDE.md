# SmartAttend AI — Network Configuration Guide

## 1. Campus Network Segmentation

To protect 200–250+ classroom CCTV cameras and NVR/DVR units per college, deploy SmartAttend AI across segmented VLANs:

| VLAN / Zone | Purpose | Access Policy |
|---|---|---|
| `VLAN_CCTV` | IP cameras, analog NVR/DVR encoders | No direct Internet access; inbound only from SmartAttend Backend/Streaming workers on authorised RTSP (`554`) and ONVIF/HTTPS (`80`/`443`) ports. |
| `VLAN_APP` | SmartAttend Backend API, Streaming Proxy, AI Workers | Reaches `VLAN_CCTV` via firewall allowlist; reaches PostgreSQL & Redis on `VLAN_DATA`. |
| `VLAN_DATA` | PostgreSQL 16, Redis 7, Encrypted Object Storage | Isolated from user browsers and `VLAN_CCTV`. |
| `DMZ / Edge` | Nginx TLS Reverse Proxy (`443`) | Terminates HTTPS/WSS for `frontend/` and `/api/v1/*`. |

## 2. Independent Networking & Topology Module (`backend/app/networking/`)

- Operates independently of `backend/app/ai/`.
- Tracks `network_sites` (campus/building), `network_vlans`, `network_devices` (core/distribution/access switches, NVR/DVR appliances, compute servers), `network_links` (uplink/port topology), and `network_health_logs` (RTT latency, packet loss, interface status).
- Supports dry-run/simulated topology mode in development and controlled ICMP/TCP/SNMP probes once college IT approves campus subnet access.
