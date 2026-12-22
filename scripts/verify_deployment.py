"""Verify running SmartAttend AI backend deployment invariants and security headers."""

import json
import sys
import urllib.request


def _fetch_json(url: str) -> tuple[int, dict[str, str], dict]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, method="GET")
    with opener.open(req, timeout=10) as resp:  # noqa: S310
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return resp.status, headers, json.loads(resp.read().decode("utf-8"))


def main() -> int:
    base_url = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"

    status, headers, live = _fetch_json(f"{base_url}/health/live")
    assert status == 200 and live.get("status") == "ok", f"Liveness failed: {live}"
    for req_header in ("x-content-type-options", "x-frame-options", "referrer-policy"):
        assert req_header in headers, f"Missing security header: {req_header}"

    status, _, ready = _fetch_json(f"{base_url}/health/ready")
    assert status == 200 and ready.get("status") == "ready", f"Readiness failed: {ready}"
    assert ready["modules"]["ai_auto_submit_to_ecap"] is False, "Unsafe AI eCAP auto-submit state"

    status, api_headers, arch = _fetch_json(f"{base_url}/api/v1/system/architecture-status")
    assert status == 200
    assert api_headers.get("cache-control") == "no-store"
    invariants = arch["architectural_invariants"]
    assert invariants["vendor_agnostic_cctv"] is True
    assert invariants["frontend_direct_camera_access"] is False
    assert invariants["networking_decoupled_from_ai"] is True
    assert invariants["ai_can_submit_to_ecap"] is False
    assert invariants["faculty_approval_required"] is True

    print(f"Deployment verification passed for {base_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
