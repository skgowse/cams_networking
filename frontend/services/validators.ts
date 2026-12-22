import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().email("Enter a valid institutional email address"),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

export type LoginInput = z.infer<typeof loginSchema>;

export const collegeProfileSchema = z.object({
  code: z.string().min(2, "College code must be at least 2 characters").max(30),
  name: z.string().min(3, "College name must be at least 3 characters").max(200),
  city: z.string().max(100).optional(),
  state: z.string().max(100).optional(),
  ecap_portal_type: z.string().min(2).max(60),
});

export const collegeAdminStepSchema = z.object({
  full_name: z.string().min(2, "Full name is required"),
  email: z.string().email("Valid institutional admin email required"),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

export const collegeInfraStepSchema = z.object({
  site_code: z.string().min(2, "Site code is required"),
  site_name: z.string().min(2, "Site name is required"),
  building: z.string().optional(),
  cctv_vlan_tag: z.number().int().min(1).max(4094),
  cctv_vlan_name: z.string().min(2),
  subnet_cidr: z.string().min(7, "Enter a valid CIDR subnet (e.g. 10.120.0.0/24)"),
  default_cctv_vendor: z.enum([
    "hikvision",
    "dahua",
    "uniview",
    "generic_onvif",
    "analog_dvr",
    "simulated",
  ]),
});

export const networkDeviceSchema = z.object({
  hostname: z.string().min(2, "Hostname is required").max(120),
  device_type: z.enum([
    "router",
    "core_switch",
    "access_switch",
    "nvr_dvr",
    "app_server",
    "ai_worker",
    "camera",
  ]),
  vendor: z.string().max(80).optional(),
  management_ip: z.string().max(64).optional(),
});

export const networkLinkSchema = z
  .object({
    source_device_id: z.string().min(1),
    target_device_id: z.string().min(1),
    bandwidth_mbps: z.number().int().min(10).max(100000),
  })
  .refine((val) => val.source_device_id !== val.target_device_id, {
    message: "Source and target devices must be different",
  });

export const nvrRegisterSchema = z.object({
  code: z.string().min(2, "NVR code is required").max(50),
  name: z.string().min(2, "NVR name is required").max(120),
  manufacturer: z.enum([
    "hikvision",
    "dahua",
    "uniview",
    "generic_onvif",
    "analog_dvr",
    "simulated",
  ]),
  channel_count: z.number().int().min(1).max(128),
});

export const cameraRegisterSchema = z.object({
  department_id: z.string().min(1, "Department is required"),
  classroom_id: z.string().min(1, "Classroom is required"),
  camera_code: z.string().min(2, "Camera code is required").max(50),
  name: z.string().min(2, "Camera name is required").max(120),
  manufacturer: z.enum([
    "hikvision",
    "dahua",
    "uniview",
    "generic_onvif",
    "analog_dvr",
    "simulated",
  ]),
  protocol: z.enum(["rtsp", "onvif_rtsp", "http_snapshot", "simulated"]),
  sample_interval_sec: z.number().int().min(2).max(120),
});
