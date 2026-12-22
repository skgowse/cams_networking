export type RoleName =
  | "super_admin"
  | "college_admin"
  | "principal"
  | "hod"
  | "network_engineer"
  | "faculty"
  | "student";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  college_id: string | null;
  department_id: string | null;
  is_active: boolean;
  roles: RoleName[];
  last_login_at: string | null;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_seconds: number;
  user: UserProfile;
}

export interface VendorProfile {
  manufacturer: string;
  display_name: string;
  default_rtsp_port: number;
  supports_onvif_profiles: string[];
  notes: string;
}

export interface ArchitectureStatus {
  platform: string;
  environment: string;
  architectural_invariants: {
    vendor_agnostic_cctv: boolean;
    frontend_direct_camera_access: boolean;
    networking_decoupled_from_ai: boolean;
    ai_can_submit_to_ecap: boolean;
    faculty_approval_required: boolean;
  };
  adapters: {
    network_monitor_mode: string;
    cctv_adapter_mode: string;
    ecap_adapter_mode: string;
    stream_proxy_enabled: boolean;
  };
  supported_cctv_vendors: VendorProfile[];
}

export interface ReadinessResponse {
  status: string;
  environment: string;
  database: string;
  modules: {
    network_monitor_mode: string;
    cctv_adapter_mode: string;
    ecap_adapter_mode: string;
    ai_enabled: boolean;
    ai_auto_submit_to_ecap: boolean;
  };
  timestamp: string;
}

export interface OnboardingStepItem {
  id: string;
  step_key: string;
  step_order: number;
  is_completed: boolean;
  completed_at: string | null;
}

export interface CollegeItem {
  id: string;
  code: string;
  name: string;
  city: string | null;
  state: string | null;
  ecap_portal_type: string;
  onboarding_completed: boolean;
  is_active: boolean;
  created_at: string;
  steps: OnboardingStepItem[];
  progress_percent: number;
}

export interface CollegeSummaryResources {
  college: CollegeItem;
  departments_count: number;
  academic_years_count: number;
  classrooms_count: number;
  network_sites_count: number;
  network_vlans_count: number;
  users_count: number;
}

export type DeviceStatus = "ONLINE" | "OFFLINE" | "DEGRADED" | "MAINTENANCE" | "UNCONFIGURED";

export type NetworkDeviceType =
  | "router"
  | "core_switch"
  | "access_switch"
  | "nvr_dvr"
  | "app_server"
  | "ai_worker"
  | "camera";

export interface NetworkSiteItem {
  id: string;
  college_id: string;
  code: string;
  name: string;
  building: string | null;
}

export interface NetworkVlanItem {
  id: string;
  college_id: string;
  site_id: string | null;
  vlan_tag: number;
  name: string;
  subnet_cidr: string;
  purpose: string;
}

export interface NetworkDeviceItem {
  id: string;
  college_id: string;
  site_id: string | null;
  vlan_id: string | null;
  hostname: string;
  device_type: NetworkDeviceType;
  vendor: string | null;
  management_ip: string | null;
  status: DeviceStatus;
  last_seen_at: string | null;
  latest_latency_ms: number | null;
}

export interface NetworkLinkItem {
  id: string;
  college_id: string;
  source_device_id: string;
  target_device_id: string;
  source_port: string | null;
  target_port: string | null;
  bandwidth_mbps: number;
  status: DeviceStatus;
}

export interface NetworkTopologyGraph {
  college_id: string;
  sites: NetworkSiteItem[];
  vlans: NetworkVlanItem[];
  devices: NetworkDeviceItem[];
  links: NetworkLinkItem[];
  summary: {
    total_devices: number;
    online_count: number;
    degraded_count: number;
    offline_count: number;
    unconfigured_count: number;
    avg_latency_ms: number | null;
    ai_independent: boolean;
    monitor_mode: string;
  };
}

export type CameraManufacturer =
  | "hikvision"
  | "dahua"
  | "uniview"
  | "generic_onvif"
  | "analog_dvr"
  | "simulated";

export type StreamProtocol = "rtsp" | "onvif_rtsp" | "http_snapshot" | "simulated";

export interface NvrDvrItem {
  id: string;
  college_id: string;
  network_device_id: string | null;
  code: string;
  name: string;
  manufacturer: CameraManufacturer;
  channel_count: number;
  status: DeviceStatus;
  has_credentials_configured: boolean;
  created_at: string;
}

export interface CameraItem {
  id: string;
  college_id: string;
  department_id: string;
  classroom_id: string;
  nvr_dvr_id: string | null;
  network_device_id: string | null;
  camera_code: string;
  name: string;
  manufacturer: CameraManufacturer;
  protocol: StreamProtocol;
  supports_onvif: boolean;
  onvif_profile: string | null;
  nvr_channel_number: number | null;
  sample_interval_sec: number;
  status: DeviceStatus;
  last_connected_at: string | null;
  has_stream_credentials: boolean;
}

export interface ClassroomOption {
  id: string;
  department_id: string;
  building: string;
  floor: string;
  room_number: string;
  capacity: number;
  is_lab: boolean;
}

export interface DepartmentOption {
  id: string;
  code: string;
  name: string;
  is_active: boolean;
}

export interface OnvifCapabilityItem {
  camera_id: string;
  camera_code: string;
  manufacturer: CameraManufacturer;
  protocol: StreamProtocol;
  onvif_supported: boolean;
  detected_profiles: string[];
  resolved_transport: string;
  fallback_used: boolean;
  notes: string;
}

export interface StreamSessionItem {
  id: string;
  camera_id: string;
  camera_code: string;
  camera_name: string;
  manufacturer: CameraManufacturer;
  consumer_type: string;
  is_active: boolean;
  started_at: string;
  ended_at: string | null;
  proxy_preview_path: string | null;
  direct_camera_access_blocked: boolean;
}

export interface PreviewFrameItem {
  session_id: string;
  camera_id: string;
  camera_code: string;
  captured_at: string;
  encoding: string;
  width: number;
  height: number;
  frame_data_uri: string;
  proxied_by_backend: boolean;
}

export interface MonitoringOverview {
  college_id: string;
  generated_at: string;
  ai_independent: boolean;
  ai_subsystem_enabled: boolean;
  network: {
    total_devices: number;
    online: number;
    degraded: number;
    offline: number;
    unconfigured: number;
    avg_latency_ms: number | null;
  };
  cctv: {
    total_nvrs: number;
    total_cameras: number;
    online_cameras: number;
    offline_cameras: number;
    degraded_cameras: number;
    unconfigured_cameras: number;
    active_streams: number;
  };
  latency_series: {
    label: string;
    hostname: string;
    latency_ms: number;
    status: DeviceStatus;
    checked_at: string;
  }[];
  vendor_distribution: {
    manufacturer: string;
    count: number;
  }[];
  alerts: {
    severity: string;
    source_type: string;
    code_or_host: string;
    status: DeviceStatus;
    message: string;
  }[];
}

export interface ModelVersionItem {
  id: string;
  name: string;
  version_tag: string;
  detector_backend: string;
  recognizer_backend: string;
  present_threshold: number;
  review_threshold: number;
  is_active: boolean;
  created_at: string;
}

export interface AiBenchmarkResult {
  total_students: number;
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  true_negatives: number;
  needs_review_count: number;
  uncertain_rate: number;
  precision: number;
  recall: number;
  false_positive_rate: number;
  timestamp: string;
}

export interface PeriodItem {
  id: string;
  college_id: string;
  department_id: string;
  period_number: number;
  label: string;
  start_time: string;
  end_time: string;
}

export interface TimetableVersionItem {
  id: string;
  college_id: string;
  department_id: string;
  academic_year_id: string;
  version_number: number;
  effective_from: string;
  is_active: boolean;
}

export interface TimetableEntryItem {
  id: string;
  college_id: string;
  timetable_version_id: string;
  day_of_week: number;
  period_id: string;
  section_id: string;
  subject_id: string;
  faculty_id: string;
  classroom_id: string;
  is_cancelled: boolean;
  period_label: string;
  section_code: string;
  subject_code: string;
  subject_name: string;
  faculty_name: string;
  classroom_label: string;
}

export interface TimetableSetupOptions {
  departments: { id: string; code: string; name: string }[];
  academic_years: { id: string; code: string; label: string; is_current: boolean }[];
  sections: {
    id: string;
    department_id: string;
    academic_year_id: string;
    code: string;
    semester: number;
  }[];
  subjects: { id: string; department_id: string; code: string; name: string }[];
  classrooms: { id: string; department_id: string; label: string }[];
  faculty: { id: string; department_id: string; employee_code: string; full_name: string }[];
}

export interface AttendanceSessionSummary {
  id: string;
  college_id: string;
  timetable_entry_id: string;
  department_id: string;
  section_id: string;
  section_code: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  assigned_faculty_id: string;
  faculty_name: string;
  classroom_label: string;
  session_date: string;
  status: string;
  ai_generated_at: string | null;
  approved_at: string | null;
  ecap_posted_at: string | null;
  total_students: number;
  ai_present_count: number;
  ai_absent_count: number;
  needs_review_count: number;
}

export interface AttendanceRecordDetail {
  id: string;
  student_id: string;
  roll_number: string;
  student_name: string;
  ai_status: "PRESENT" | "ABSENT" | "UNCERTAIN" | "NEEDS_REVIEW";
  ai_confidence: number | null;
  ai_frames_matched: number;
  faculty_status: "PRESENT" | "ABSENT" | "EXCUSED" | "NEEDS_REVIEW" | null;
  review_note: string | null;
}

export interface AttendanceSessionDetail {
  session: AttendanceSessionSummary;
  records: AttendanceRecordDetail[];
}

export interface StudentAttendanceSummary {
  student_id: string;
  roll_number: string;
  total_sessions: number;
  present_count: number;
  absent_count: number;
  pending_count: number;
  attendance_percentage: number;
  history: {
    session_id: string;
    session_date: string;
    subject_code: string;
    subject_name: string;
    session_status: string;
    ai_status: string;
    faculty_status: string | null;
    effective_status: string;
  }[];
}

export type FacultyDecisionStatus = "PRESENT" | "ABSENT" | "EXCUSED" | "NEEDS_REVIEW";

export interface ApprovalItem {
  id: string;
  session_id: string;
  approved_by_faculty_id: string;
  approved_by_user_id: string;
  present_count: number;
  absent_count: number;
  approved_at: string;
}

export interface EcapSubmissionItem {
  id: string;
  session_id: string;
  approval_id: string;
  idempotency_key: string;
  adapter_mode: string;
  status: "PENDING" | "IN_PROGRESS" | "SUCCESS" | "FAILED";
  external_reference_id: string | null;
  attempt_count: number;
  error_message: string | null;
  submitted_at: string | null;
  confirmed_at: string | null;
  simulated: boolean;
  session_status: string | null;
}

export type ImportCategory =
  | "departments"
  | "faculty"
  | "students"
  | "classrooms"
  | "subjects"
  | "timetable"
  | "cameras"
  | "nvr_dvrs";

export type ImportJobStatus =
  | "UPLOADED"
  | "PARSED"
  | "MAPPED"
  | "VALIDATED"
  | "PROCESSING"
  | "COMPLETED"
  | "FAILED"
  | "ROLLED_BACK";

export type DuplicateStrategy = "skip" | "update" | "reject";

export interface ImportFieldSpec {
  key: string;
  label: string;
  required: boolean;
  description: string;
  aliases: string[];
  example: string;
}

export interface ImportCategoryMetadata {
  category: ImportCategory;
  label: string;
  description: string;
  fields: ImportFieldSpec[];
}

export interface ImportMappingItem {
  id: string;
  college_id: string;
  category: ImportCategory;
  profile_name: string;
  column_mapping_json: Record<string, string>;
  is_default: boolean;
  created_at: string;
}

export interface ImportErrorItem {
  id: string;
  row_number: number;
  field_name: string | null;
  error_code: string;
  error_message: string;
  raw_row_json: Record<string, unknown> | null;
}

export interface ImportRowPreviewItem {
  row_number: number;
  status: "valid" | "invalid" | "skip" | "update" | string;
  planned_action: "create" | "update" | "skip" | "error" | string;
  mapped_data: Record<string, unknown>;
  errors: string[];
}

export interface ImportValidationResponse {
  job_id: string;
  status: ImportJobStatus;
  duplicate_strategy: DuplicateStrategy;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  create_count: number;
  update_count: number;
  skip_count: number;
  preview_rows: ImportRowPreviewItem[];
  errors: ImportErrorItem[];
}

export interface ImportJobItem {
  id: string;
  college_id: string;
  uploaded_by_user_id: string;
  category: ImportCategory;
  status: ImportJobStatus;
  duplicate_strategy: DuplicateStrategy;
  column_mapping_json: Record<string, string> | null;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  created_count: number;
  updated_count: number;
  skipped_count: number;
  failed_count: number;
  summary_json: Record<string, unknown> | null;
  rollback_available: boolean;
  started_at: string | null;
  completed_at: string | null;
  rolled_back_at: string | null;
  created_at: string;
  original_filename: string | null;
  file_format: string | null;
  detected_headers: string[];
  preview_raw_rows: Record<string, unknown>[];
}

export interface ImportHistoryItem {
  id: string;
  job_id: string;
  event_type: string;
  target_table: string | null;
  target_record_id: string | null;
  action: string;
  before_state_json: Record<string, unknown> | null;
  after_state_json: Record<string, unknown> | null;
  rolled_back: boolean;
  created_at: string;
}

export interface ImportRollbackResponse {
  job_id: string;
  status: ImportJobStatus;
  reverted_created: number;
  restored_updated: number;
  message: string;
}

export interface VideoSampleFrameRead {
  frame_index: number;
  timestamp_sec: number;
  brightness_score: number;
  blur_score: number;
  quality_passed: boolean;
  faces_detected: number;
  bounding_boxes: { x: number; y: number; w: number; h: number }[];
  preview_data_url: string | null;
}

export interface VideoTestResultRead {
  filename: string;
  file_size_bytes: number;
  width: number;
  height: number;
  fps: number;
  total_frames: number;
  duration_sec: number;
  detector_backend: string;
  sampled_frames: VideoSampleFrameRead[];
  total_faces_detected: number;
  dry_run: boolean;
  generated_session: {
    session_id: string;
    college_id: string;
    timetable_entry_id: string;
    session_date: string;
    status: string;
    model_version_tag: string;
    ai_can_submit_to_ecap: boolean;
    records: {
      record_id: string;
      student_id: string;
      ai_status: string;
      ai_confidence: number | null;
      ai_frames_matched: number;
      faculty_status: string | null;
    }[];
  } | null;
}
