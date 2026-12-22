import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  cameraRegisterSchema,
  collegeInfraStepSchema,
  collegeProfileSchema,
  loginSchema,
  networkDeviceSchema,
  networkLinkSchema,
  nvrRegisterSchema,
} from "../services/validators.ts";

describe("loginSchema", () => {
  it("accepts valid institutional email and strong password", () => {
    const parsed = loginSchema.safeParse({
      email: "admin@college.edu",
      password: "StrongPassword123!",
    });
    assert.equal(parsed.success, true);
  });

  it("rejects short passwords and invalid emails", () => {
    const parsed = loginSchema.safeParse({
      email: "invalid",
      password: "123",
    });
    assert.equal(parsed.success, false);
  });
});

describe("college onboarding schemas", () => {
  it("validates college profile and vendor-agnostic CCTV policy", () => {
    const profile = collegeProfileSchema.safeParse({
      code: "NIT-A",
      name: "National Institute of Tech A",
      city: "Bengaluru",
      state: "Karnataka",
      ecap_portal_type: "simulated",
    });
    assert.equal(profile.success, true);

    const infra = collegeInfraStepSchema.safeParse({
      site_code: "MAIN",
      site_name: "Main Campus",
      cctv_vlan_tag: 120,
      cctv_vlan_name: "VLAN_CCTV",
      subnet_cidr: "10.120.0.0/24",
      default_cctv_vendor: "dahua",
    });
    assert.equal(infra.success, true);
  });
});

describe("network and topology schemas", () => {
  it("validates devices and rejects self-links", () => {
    const dev = networkDeviceSchema.safeParse({
      hostname: "sw-core-01",
      device_type: "core_switch",
      vendor: "Cisco",
      management_ip: "10.120.0.1",
    });
    assert.equal(dev.success, true);

    const badLink = networkLinkSchema.safeParse({
      source_device_id: "dev-1",
      target_device_id: "dev-1",
      bandwidth_mbps: 1000,
    });
    assert.equal(badLink.success, false);
  });
});

describe("cctv nvr and camera schemas", () => {
  it("validates NVR/DVR and classroom camera inputs", () => {
    const nvr = nvrRegisterSchema.safeParse({
      code: "NVR-BLK-A",
      name: "Block A Hikvision NVR",
      manufacturer: "hikvision",
      channel_count: 16,
    });
    assert.equal(nvr.success, true);

    const cam = cameraRegisterSchema.safeParse({
      department_id: "dept-1",
      classroom_id: "room-1",
      camera_code: "CAM-A101",
      name: "Room A101 Cam",
      manufacturer: "dahua",
      protocol: "onvif_rtsp",
      sample_interval_sec: 8,
    });
    assert.equal(cam.success, true);
  });
});
