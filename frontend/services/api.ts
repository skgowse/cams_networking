import type {
  AiBenchmarkResult,
  ApprovalItem,
  ArchitectureStatus,
  AttendanceSessionDetail,
  AttendanceSessionSummary,
  CameraItem,
  CameraManufacturer,
  ClassroomOption,
  CollegeItem,
  CollegeSummaryResources,
  DepartmentOption,
  DuplicateStrategy,
  EcapSubmissionItem,
  FacultyDecisionStatus,
  ImportCategory,
  ImportCategoryMetadata,
  ImportHistoryItem,
  ImportJobItem,
  ImportMappingItem,
  ImportRollbackResponse,
  ImportValidationResponse,
  ModelVersionItem,
  MonitoringOverview,
  NetworkDeviceItem,
  NetworkDeviceType,
  NetworkLinkItem,
  NetworkSiteItem,
  NetworkTopologyGraph,
  NetworkVlanItem,
  NvrDvrItem,
  OnvifCapabilityItem,
  PeriodItem,
  PreviewFrameItem,
  ReadinessResponse,
  StreamProtocol,
  StreamSessionItem,
  StudentAttendanceSummary,
  TimetableEntryItem,
  TimetableSetupOptions,
  TimetableVersionItem,
  TokenResponse,
  UserProfile,
  VideoTestResultRead,
} from "@/types/platform";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

const API_ORIGIN = API_BASE.replace(/\/api\/v1\/?$/, "");

async function requestJson<T>(
  url: string,
  options: RequestInit & { token?: string | null } = {}
): Promise<T> {
  const { token, headers, ...rest } = options;
  const merged = new Headers(headers);
  if (!merged.has("Content-Type") && rest.body) {
    merged.set("Content-Type", "application/json");
  }
  if (token) {
    merged.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(url, { ...rest, headers: merged, cache: "no-store" });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = (await res.json()) as { detail?: string };
      if (data?.detail) detail = data.detail;
    } catch {
      // ignore non-JSON body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function fetchReadiness(): Promise<ReadinessResponse> {
  return requestJson<ReadinessResponse>(`${API_ORIGIN}/health/ready`);
}

export function fetchArchitectureStatus(): Promise<ArchitectureStatus> {
  return requestJson<ArchitectureStatus>(`${API_BASE}/system/architecture-status`);
}

export function loginWithPassword(
  email: string,
  password: string
): Promise<TokenResponse> {
  return requestJson<TokenResponse>(`${API_BASE}/auth/login`, {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function fetchCurrentUser(token: string): Promise<UserProfile> {
  return requestJson<UserProfile>(`${API_BASE}/auth/me`, { token });
}

export function fetchColleges(token: string): Promise<CollegeItem[]> {
  return requestJson<CollegeItem[]>(`${API_BASE}/colleges`, { token });
}

export function fetchCollegeSummary(
  token: string,
  collegeId: string
): Promise<CollegeSummaryResources> {
  return requestJson<CollegeSummaryResources>(`${API_BASE}/colleges/${collegeId}`, { token });
}

export function registerCollege(
  token: string,
  payload: {
    code: string;
    name: string;
    city?: string;
    state?: string;
    ecap_portal_type?: string;
  }
): Promise<CollegeItem> {
  return requestJson<CollegeItem>(`${API_BASE}/colleges`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function submitOnboardingAdminStep(
  token: string,
  collegeId: string,
  payload: { email: string; full_name: string; password: string }
): Promise<CollegeItem> {
  return requestJson<CollegeItem>(`${API_BASE}/colleges/${collegeId}/onboarding/admin`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function submitOnboardingAcademicsStep(
  token: string,
  collegeId: string,
  payload: {
    academic_year_code: string;
    academic_year_label: string;
    start_date: string;
    end_date: string;
    departments: { code: string; name: string }[];
    classrooms: {
      department_code: string;
      building: string;
      floor: string;
      room_number: string;
      capacity: number;
    }[];
  }
): Promise<CollegeItem> {
  return requestJson<CollegeItem>(`${API_BASE}/colleges/${collegeId}/onboarding/academics`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function submitOnboardingInfrastructureStep(
  token: string,
  collegeId: string,
  payload: {
    site_code: string;
    site_name: string;
    building?: string;
    cctv_vlan_tag: number;
    cctv_vlan_name: string;
    subnet_cidr: string;
    default_cctv_vendor: string;
  }
): Promise<CollegeItem> {
  return requestJson<CollegeItem>(
    `${API_BASE}/colleges/${collegeId}/onboarding/infrastructure`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    }
  );
}

export function completeCollegeOnboarding(
  token: string,
  collegeId: string,
  payload: {
    ecap_portal_type: string;
    confirm_faculty_approval_governance: boolean;
  }
): Promise<CollegeItem> {
  return requestJson<CollegeItem>(`${API_BASE}/colleges/${collegeId}/onboarding/complete`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

// --- Phase 3: Network & Topology ---
export function fetchNetworkTopology(
  token: string,
  collegeId: string
): Promise<NetworkTopologyGraph> {
  return requestJson<NetworkTopologyGraph>(
    `${API_BASE}/network/colleges/${collegeId}/topology`,
    { token }
  );
}

export function createNetworkSite(
  token: string,
  collegeId: string,
  payload: { code: string; name: string; building?: string }
): Promise<NetworkSiteItem> {
  return requestJson<NetworkSiteItem>(`${API_BASE}/network/colleges/${collegeId}/sites`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function createNetworkVlan(
  token: string,
  collegeId: string,
  payload: {
    site_id?: string | null;
    vlan_tag: number;
    name: string;
    subnet_cidr: string;
    purpose: string;
  }
): Promise<NetworkVlanItem> {
  return requestJson<NetworkVlanItem>(`${API_BASE}/network/colleges/${collegeId}/vlans`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function createNetworkDevice(
  token: string,
  collegeId: string,
  payload: {
    site_id?: string | null;
    vlan_id?: string | null;
    hostname: string;
    device_type: NetworkDeviceType;
    vendor?: string;
    management_ip?: string;
  }
): Promise<NetworkDeviceItem> {
  return requestJson<NetworkDeviceItem>(
    `${API_BASE}/network/colleges/${collegeId}/devices`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    }
  );
}

export function createNetworkLink(
  token: string,
  collegeId: string,
  payload: {
    source_device_id: string;
    target_device_id: string;
    source_port?: string;
    target_port?: string;
    bandwidth_mbps: number;
  }
): Promise<NetworkLinkItem> {
  return requestJson<NetworkLinkItem>(`${API_BASE}/network/colleges/${collegeId}/links`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function triggerNetworkProbe(
  token: string,
  collegeId: string,
  payload: { device_id?: string; simulate_offline_hostnames?: string[] } = {}
): Promise<NetworkTopologyGraph> {
  return requestJson<NetworkTopologyGraph>(`${API_BASE}/network/colleges/${collegeId}/probe`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

// --- Phase 4: NVR/DVR & Camera Management ---
export function fetchCollegeDepartments(
  token: string,
  collegeId: string
): Promise<DepartmentOption[]> {
  return requestJson<DepartmentOption[]>(`${API_BASE}/colleges/${collegeId}/departments`, {
    token,
  });
}

export function fetchCollegeClassrooms(
  token: string,
  collegeId: string
): Promise<ClassroomOption[]> {
  return requestJson<ClassroomOption[]>(`${API_BASE}/cctv/colleges/${collegeId}/classrooms`, {
    token,
  });
}

export function fetchNvrDvrs(token: string, collegeId: string): Promise<NvrDvrItem[]> {
  return requestJson<NvrDvrItem[]>(`${API_BASE}/cctv/colleges/${collegeId}/nvr-dvrs`, {
    token,
  });
}

export function registerNvrDvr(
  token: string,
  collegeId: string,
  payload: {
    code: string;
    name: string;
    manufacturer: CameraManufacturer;
    channel_count: number;
    host?: string;
    port?: number;
    username?: string;
    password?: string;
  }
): Promise<NvrDvrItem> {
  return requestJson<NvrDvrItem>(`${API_BASE}/cctv/colleges/${collegeId}/nvr-dvrs`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function fetchCameras(token: string, collegeId: string): Promise<CameraItem[]> {
  return requestJson<CameraItem[]>(`${API_BASE}/cctv/colleges/${collegeId}/cameras`, {
    token,
  });
}

export function registerCamera(
  token: string,
  collegeId: string,
  payload: {
    department_id: string;
    classroom_id: string;
    nvr_dvr_id?: string | null;
    nvr_channel_number?: number | null;
    camera_code: string;
    name: string;
    manufacturer: CameraManufacturer;
    protocol: StreamProtocol;
    supports_onvif: boolean;
    onvif_profile?: string;
    sample_interval_sec: number;
    stream_host?: string;
    username?: string;
    password?: string;
  }
): Promise<CameraItem> {
  return requestJson<CameraItem>(`${API_BASE}/cctv/colleges/${collegeId}/cameras`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function triggerCameraHealthCheck(
  token: string,
  collegeId: string,
  payload: { camera_id?: string } = {}
): Promise<CameraItem[]> {
  return requestJson<CameraItem[]>(
    `${API_BASE}/cctv/colleges/${collegeId}/cameras/health-check`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    }
  );
}

// --- Phase 5: Controlled Streaming & ONVIF ---
export function discoverCameraOnvif(
  token: string,
  collegeId: string,
  cameraId: string
): Promise<OnvifCapabilityItem> {
  return requestJson<OnvifCapabilityItem>(
    `${API_BASE}/streams/colleges/${collegeId}/cameras/${cameraId}/discover`,
    { method: "POST", token }
  );
}

export function fetchStreamSessions(
  token: string,
  collegeId: string
): Promise<StreamSessionItem[]> {
  return requestJson<StreamSessionItem[]>(
    `${API_BASE}/streams/colleges/${collegeId}/sessions`,
    { token }
  );
}

export function startStreamSession(
  token: string,
  collegeId: string,
  cameraId: string
): Promise<StreamSessionItem> {
  return requestJson<StreamSessionItem>(
    `${API_BASE}/streams/colleges/${collegeId}/sessions`,
    {
      method: "POST",
      token,
      body: JSON.stringify({ camera_id: cameraId, consumer_type: "admin_proxy" }),
    }
  );
}

export function stopStreamSession(
  token: string,
  collegeId: string,
  sessionId: string
): Promise<StreamSessionItem> {
  return requestJson<StreamSessionItem>(
    `${API_BASE}/streams/colleges/${collegeId}/sessions/${sessionId}/stop`,
    { method: "POST", token }
  );
}

export function fetchProxiedPreviewFrame(
  token: string,
  collegeId: string,
  sessionId: string
): Promise<PreviewFrameItem> {
  return requestJson<PreviewFrameItem>(
    `${API_BASE}/streams/colleges/${collegeId}/sessions/${sessionId}/preview-frame`,
    { token }
  );
}

// --- Phase 6: Monitoring Dashboard ---
export function fetchMonitoringOverview(
  token: string,
  collegeId: string
): Promise<MonitoringOverview> {
  return requestJson<MonitoringOverview>(
    `${API_BASE}/monitoring/colleges/${collegeId}/overview`,
    { token }
  );
}

export function triggerMonitoringSweep(
  token: string,
  collegeId: string
): Promise<MonitoringOverview> {
  return requestJson<MonitoringOverview>(
    `${API_BASE}/monitoring/colleges/${collegeId}/refresh-probes`,
    {
      method: "POST",
      token,
      body: JSON.stringify({}),
    }
  );
}

// --- Phase 7: AI Model Versions & Evaluation ---
export function fetchModelVersions(token: string): Promise<ModelVersionItem[]> {
  return requestJson<ModelVersionItem[]>(`${API_BASE}/ai/model-versions`, { token });
}

export function runAiBenchmarkEvaluation(token: string): Promise<AiBenchmarkResult> {
  return requestJson<AiBenchmarkResult>(`${API_BASE}/ai/evaluate`, {
    method: "POST",
    token,
    body: JSON.stringify({
      present_threshold: 0.78,
      review_threshold: 0.55,
      min_frames_for_present: 3,
      enrolled_templates: {
        stu_present: [1.0, 0.0, 0.0, 0.0],
        stu_single_frame: [0.0, 1.0, 0.0, 0.0],
        stu_absent: [0.0, 0.0, 1.0, 0.0],
      },
      ground_truth_present: ["stu_present"],
      observations: [
        {
          frame_index: 0,
          brightness_score: 0.85,
          blur_score: 0.9,
          face_quality_score: 0.9,
          probe_embedding: [0.99, 0.04, 0.0, 0.0],
        },
        {
          frame_index: 1,
          brightness_score: 0.85,
          blur_score: 0.9,
          face_quality_score: 0.9,
          probe_embedding: [0.98, 0.05, 0.0, 0.0],
        },
        {
          frame_index: 2,
          brightness_score: 0.85,
          blur_score: 0.9,
          face_quality_score: 0.9,
          probe_embedding: [0.99, 0.02, 0.0, 0.0],
        },
        {
          frame_index: 3,
          brightness_score: 0.85,
          blur_score: 0.9,
          face_quality_score: 0.9,
          probe_embedding: [0.02, 0.98, 0.0, 0.0],
        },
      ],
    }),
  });
}

// --- Phase 8: Dynamic Timetable & Scoped Attendance ---
export function fetchTimetableSetup(
  token: string,
  collegeId: string
): Promise<TimetableSetupOptions> {
  return requestJson<TimetableSetupOptions>(
    `${API_BASE}/timetable/colleges/${collegeId}/setup-options`,
    { token }
  );
}

export function fetchPeriods(token: string, collegeId: string): Promise<PeriodItem[]> {
  return requestJson<PeriodItem[]>(`${API_BASE}/timetable/colleges/${collegeId}/periods`, {
    token,
  });
}

export function createPeriod(
  token: string,
  collegeId: string,
  payload: {
    department_id: string;
    period_number: number;
    label: string;
    start_time: string;
    end_time: string;
  }
): Promise<PeriodItem> {
  return requestJson<PeriodItem>(`${API_BASE}/timetable/colleges/${collegeId}/periods`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function fetchTimetableVersions(
  token: string,
  collegeId: string
): Promise<TimetableVersionItem[]> {
  return requestJson<TimetableVersionItem[]>(
    `${API_BASE}/timetable/colleges/${collegeId}/versions`,
    { token }
  );
}

export function createTimetableVersion(
  token: string,
  collegeId: string,
  payload: {
    department_id: string;
    academic_year_id: string;
    effective_from: string;
    activate: boolean;
  }
): Promise<TimetableVersionItem> {
  return requestJson<TimetableVersionItem>(
    `${API_BASE}/timetable/colleges/${collegeId}/versions`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    }
  );
}

export function fetchTimetableEntries(
  token: string,
  collegeId: string,
  versionId?: string
): Promise<TimetableEntryItem[]> {
  const qs = versionId ? `?timetable_version_id=${encodeURIComponent(versionId)}` : "";
  return requestJson<TimetableEntryItem[]>(
    `${API_BASE}/timetable/colleges/${collegeId}/entries${qs}`,
    { token }
  );
}

export function createTimetableEntry(
  token: string,
  collegeId: string,
  payload: {
    timetable_version_id: string;
    day_of_week: number;
    period_id: string;
    section_id: string;
    subject_id: string;
    faculty_id: string;
    classroom_id: string;
  }
): Promise<TimetableEntryItem> {
  return requestJson<TimetableEntryItem>(
    `${API_BASE}/timetable/colleges/${collegeId}/entries`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    }
  );
}

export function toggleTimetableEntryCancel(
  token: string,
  collegeId: string,
  entryId: string,
  is_cancelled: boolean
): Promise<TimetableEntryItem> {
  return requestJson<TimetableEntryItem>(
    `${API_BASE}/timetable/colleges/${collegeId}/entries/${entryId}`,
    {
      method: "PATCH",
      token,
      body: JSON.stringify({ is_cancelled }),
    }
  );
}

export function fetchAttendanceSessions(
  token: string,
  collegeId: string
): Promise<AttendanceSessionSummary[]> {
  return requestJson<AttendanceSessionSummary[]>(
    `${API_BASE}/attendance/colleges/${collegeId}/sessions`,
    { token }
  );
}

export function fetchAttendanceSessionDetail(
  token: string,
  collegeId: string,
  sessionId: string
): Promise<AttendanceSessionDetail> {
  return requestJson<AttendanceSessionDetail>(
    `${API_BASE}/attendance/colleges/${collegeId}/sessions/${sessionId}`,
    { token }
  );
}

export function fetchMyAttendance(
  token: string,
  collegeId: string
): Promise<StudentAttendanceSummary> {
  return requestJson<StudentAttendanceSummary>(
    `${API_BASE}/attendance/colleges/${collegeId}/my-attendance`,
    { token }
  );
}

// --- Phase 9: Faculty Verification & eCAP Submission ---
export function saveFacultyDraft(
  token: string,
  collegeId: string,
  sessionId: string,
  decisions: {
    student_id: string;
    faculty_status: FacultyDecisionStatus;
    review_note?: string;
  }[]
): Promise<AttendanceSessionDetail> {
  return requestJson<AttendanceSessionDetail>(
    `${API_BASE}/attendance/colleges/${collegeId}/sessions/${sessionId}/draft`,
    {
      method: "POST",
      token,
      body: JSON.stringify({ decisions }),
    }
  );
}

export function approveFacultyAttendance(
  token: string,
  collegeId: string,
  sessionId: string,
  confirmation_note?: string
): Promise<ApprovalItem> {
  return requestJson<ApprovalItem>(
    `${API_BASE}/attendance/colleges/${collegeId}/sessions/${sessionId}/approve`,
    {
      method: "POST",
      token,
      body: JSON.stringify({ confirm_approval: true, confirmation_note }),
    }
  );
}

export function submitApprovedToEcap(
  token: string,
  collegeId: string,
  sessionId: string,
  simulate_failure = false
): Promise<EcapSubmissionItem> {
  return requestJson<EcapSubmissionItem>(
    `${API_BASE}/attendance/colleges/${collegeId}/sessions/${sessionId}/submit-ecap`,
    {
      method: "POST",
      token,
      body: JSON.stringify({ simulate_failure }),
    }
  );
}

export function fetchEcapSubmissions(
  token: string,
  collegeId: string,
  sessionId: string
): Promise<EcapSubmissionItem[]> {
  return requestJson<EcapSubmissionItem[]>(
    `${API_BASE}/attendance/colleges/${collegeId}/sessions/${sessionId}/ecap-submissions`,
    { token }
  );
}

// --- Phase 11: Bulk Data Import & Export ---
async function downloadAuthenticatedFile(
  url: string,
  token: string,
  fallbackFilename: string
): Promise<void> {
  const response = await fetch(url, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    let message = `Download failed (${response.status})`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload.detail) message = payload.detail;
    } catch {
      // ignore non-json
    }
    throw new Error(message);
  }
  const blob = await response.blob();
  const disposition = response.headers.get("content-disposition") || "";
  const match = disposition.match(/filename="([^"]+)"/i);
  const filename = match ? match[1] : fallbackFilename;

  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(objectUrl);
}

export function fetchImportCategories(token: string): Promise<ImportCategoryMetadata[]> {
  return requestJson<ImportCategoryMetadata[]>(`${API_BASE}/imports/categories`, { token });
}

export function downloadImportTemplate(
  token: string,
  category: ImportCategory,
  fileFormat: "csv" | "xlsx"
): Promise<void> {
  return downloadAuthenticatedFile(
    `${API_BASE}/imports/templates/${category}?file_format=${fileFormat}`,
    token,
    `smartattend_${category}_template.${fileFormat}`
  );
}

export function fetchCollegeMappings(
  token: string,
  collegeId: string,
  category?: ImportCategory
): Promise<ImportMappingItem[]> {
  const qs = category ? `?category=${category}` : "";
  return requestJson<ImportMappingItem[]>(
    `${API_BASE}/imports/colleges/${collegeId}/mappings${qs}`,
    { token }
  );
}

export function saveCollegeMapping(
  token: string,
  collegeId: string,
  payload: {
    category: ImportCategory;
    profile_name: string;
    column_mapping: Record<string, string>;
    is_default?: boolean;
  }
): Promise<ImportMappingItem> {
  return requestJson<ImportMappingItem>(`${API_BASE}/imports/colleges/${collegeId}/mappings`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function uploadImportFile(
  token: string,
  collegeId: string,
  params: {
    category: ImportCategory;
    file: File;
    duplicateStrategy: DuplicateStrategy;
    mappingProfileId?: string;
    onProgress?: (percent: number) => void;
  }
): Promise<ImportJobItem> {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append("category", params.category);
    formData.append("duplicate_strategy", params.duplicateStrategy);
    if (params.mappingProfileId) {
      formData.append("mapping_profile_id", params.mappingProfileId);
    }
    formData.append("file", params.file);

    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/imports/colleges/${collegeId}/upload`);
    xhr.setRequestHeader("Authorization", `Bearer ${token}`);

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && params.onProgress) {
        params.onProgress(Math.round((evt.loaded / evt.total) * 100));
      }
    };
    xhr.onload = () => {
      try {
        const parsed = JSON.parse(xhr.responseText);
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsed as ImportJobItem);
        } else {
          reject(new Error((parsed as { detail?: string }).detail || `Upload error (${xhr.status})`));
        }
      } catch {
        reject(new Error(`Upload failed (${xhr.status})`));
      }
    };
    xhr.onerror = () => reject(new Error("Network error while uploading file."));
    xhr.send(formData);
  });
}

export function validateImportJob(
  token: string,
  collegeId: string,
  jobId: string,
  payload: {
    column_mapping: Record<string, string>;
    duplicate_strategy: DuplicateStrategy;
    save_profile_name?: string;
    set_as_default?: boolean;
  }
): Promise<ImportValidationResponse> {
  return requestJson<ImportValidationResponse>(
    `${API_BASE}/imports/colleges/${collegeId}/jobs/${jobId}/validate`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    }
  );
}

export function fetchImportJobStatus(
  token: string,
  collegeId: string,
  jobId: string
): Promise<ImportJobItem> {
  return requestJson<ImportJobItem>(
    `${API_BASE}/imports/colleges/${collegeId}/jobs/${jobId}`,
    { token }
  );
}

export function downloadImportErrorReport(
  token: string,
  collegeId: string,
  jobId: string,
  fileFormat: "csv" | "xlsx"
): Promise<void> {
  return downloadAuthenticatedFile(
    `${API_BASE}/imports/colleges/${collegeId}/jobs/${jobId}/errors/download?file_format=${fileFormat}`,
    token,
    `smartattend_import_errors.${fileFormat}`
  );
}

export function confirmImportJob(
  token: string,
  collegeId: string,
  jobId: string,
  duplicateStrategy?: DuplicateStrategy
): Promise<ImportJobItem> {
  return requestJson<ImportJobItem>(
    `${API_BASE}/imports/colleges/${collegeId}/jobs/${jobId}/confirm`,
    {
      method: "POST",
      token,
      body: JSON.stringify({
        confirm_import: true,
        duplicate_strategy: duplicateStrategy,
      }),
    }
  );
}

export function rollbackImportJob(
  token: string,
  collegeId: string,
  jobId: string
): Promise<ImportRollbackResponse> {
  return requestJson<ImportRollbackResponse>(
    `${API_BASE}/imports/colleges/${collegeId}/jobs/${jobId}/rollback`,
    { method: "POST", token }
  );
}

export function fetchImportHistory(
  token: string,
  collegeId: string,
  category?: ImportCategory
): Promise<ImportJobItem[]> {
  const qs = category ? `?category=${category}` : "";
  return requestJson<ImportJobItem[]>(
    `${API_BASE}/imports/colleges/${collegeId}/history${qs}`,
    { token }
  );
}

export function fetchJobMutations(
  token: string,
  collegeId: string,
  jobId: string
): Promise<ImportHistoryItem[]> {
  return requestJson<ImportHistoryItem[]>(
    `${API_BASE}/imports/colleges/${collegeId}/jobs/${jobId}/history`,
    { token }
  );
}

export function exportCollegeData(
  token: string,
  collegeId: string,
  category: ImportCategory,
  fileFormat: "csv" | "xlsx"
): Promise<void> {
  return downloadAuthenticatedFile(
    `${API_BASE}/imports/colleges/${collegeId}/export/${category}?file_format=${fileFormat}`,
    token,
    `smartattend_${category}_export.${fileFormat}`
  );
}

// --- Recorded CCTV Video Testing ---
export function uploadCctvTestVideo(
  token: string,
  collegeId: string,
  params: {
    file: File;
    sampleCount: number;
    dryRun: boolean;
    cameraId?: string;
    timetableEntryId?: string;
    sessionDate?: string;
    tileGrid?: "1x1" | "2x2" | "3x2";
    roiTopPct?: number;
    roiBottomPct?: number;
    roiLeftPct?: number;
    roiRightPct?: number;
    minDetScore?: number;
    onProgress?: (percent: number) => void;
  }
): Promise<VideoTestResultRead> {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append("file", params.file);
    formData.append("sample_count", String(params.sampleCount));
    formData.append("dry_run", String(params.dryRun));
    if (params.cameraId) formData.append("camera_id", params.cameraId);
    if (params.timetableEntryId) formData.append("timetable_entry_id", params.timetableEntryId);
    if (params.sessionDate) formData.append("session_date", params.sessionDate);
    if (params.tileGrid) formData.append("tile_grid", params.tileGrid);
    if (params.roiTopPct !== undefined) formData.append("roi_top_pct", String(params.roiTopPct));
    if (params.roiBottomPct !== undefined)
      formData.append("roi_bottom_pct", String(params.roiBottomPct));
    if (params.roiLeftPct !== undefined) formData.append("roi_left_pct", String(params.roiLeftPct));
    if (params.roiRightPct !== undefined)
      formData.append("roi_right_pct", String(params.roiRightPct));
    if (params.minDetScore !== undefined)
      formData.append("min_det_score", String(params.minDetScore));

    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/ai/colleges/${collegeId}/test-video`);
    xhr.setRequestHeader("Authorization", `Bearer ${token}`);

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && params.onProgress) {
        params.onProgress(Math.round((evt.loaded / evt.total) * 100));
      }
    };
    xhr.onload = () => {
      try {
        const parsed = JSON.parse(xhr.responseText);
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsed as VideoTestResultRead);
        } else {
          reject(new Error((parsed as { detail?: string }).detail || `Video test failed (${xhr.status})`));
        }
      } catch {
        reject(new Error(`Video test failed (${xhr.status})`));
      }
    };
    xhr.onerror = () => reject(new Error("Network error while uploading test video."));
    xhr.send(formData);
  });
}
