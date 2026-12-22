import re
from io import BytesIO

import pandas as pd

from app.models.enums import ImportCategory
from app.schemas.imports import ImportCategoryMetadata, ImportFieldSpec

CATEGORY_SPECS: dict[ImportCategory, ImportCategoryMetadata] = {
    ImportCategory.DEPARTMENTS: ImportCategoryMetadata(
        category=ImportCategory.DEPARTMENTS,
        label="Department Import",
        description="Academic departments scoped to the college.",
        fields=[
            ImportFieldSpec(
                key="code",
                label="Department Code",
                required=True,
                description="Unique short code within the college (e.g., CSE, ECE).",
                aliases=["code", "dept_code", "department_code", "dept_id", "branch_code"],
                example="CSE",
            ),
            ImportFieldSpec(
                key="name",
                label="Department Name",
                required=True,
                description="Official full department title.",
                aliases=["name", "dept_name", "department_name", "branch_name", "title"],
                example="Computer Science and Engineering",
            ),
            ImportFieldSpec(
                key="is_active",
                label="Active Status",
                required=False,
                description="Whether the department is active (true/false).",
                aliases=["is_active", "active", "status", "enabled"],
                example="true",
            ),
        ],
    ),
    ImportCategory.FACULTY: ImportCategoryMetadata(
        category=ImportCategory.FACULTY,
        label="Faculty Import",
        description="Faculty members with institutional email, employee ID, and department link.",
        fields=[
            ImportFieldSpec(
                key="employee_code",
                label="Faculty ID / Employee Code",
                required=True,
                description="Unique faculty identifier within the college.",
                aliases=[
                    "employee_code",
                    "faculty_id",
                    "emp_id",
                    "emp_code",
                    "staff_id",
                    "teacher_id",
                ],
                example="FAC-CSE-001",
            ),
            ImportFieldSpec(
                key="full_name",
                label="Full Name",
                required=True,
                description="Faculty member's full display name.",
                aliases=["full_name", "faculty_name", "name", "teacher_name", "staff_name"],
                example="Dr. Ananya Rao",
            ),
            ImportFieldSpec(
                key="email",
                label="Institutional Email",
                required=True,
                description="Unique valid email address for SmartAttend login.",
                aliases=["email", "email_id", "faculty_email", "official_email", "mail"],
                example="ananya.rao@college.edu",
            ),
            ImportFieldSpec(
                key="department_code",
                label="Department Code",
                required=True,
                description="Must match an existing department code in this college.",
                aliases=["department_code", "dept_code", "dept", "department", "branch"],
                example="CSE",
            ),
            ImportFieldSpec(
                key="designation",
                label="Designation",
                required=False,
                description="Academic designation (default: Assistant Professor).",
                aliases=["designation", "role", "title", "position", "rank"],
                example="Associate Professor",
            ),
            ImportFieldSpec(
                key="ecap_faculty_id",
                label="eCAP Faculty ID",
                required=False,
                description="Optional mapping ID for institutional eCAP portal.",
                aliases=["ecap_faculty_id", "ecap_id", "erp_faculty_id"],
                example="ECAP-FAC-101",
            ),
        ],
    ),
    ImportCategory.STUDENTS: ImportCategoryMetadata(
        category=ImportCategory.STUDENTS,
        label="Student Import",
        description="Student roster mapped to department, academic year, and section.",
        fields=[
            ImportFieldSpec(
                key="roll_number",
                label="Roll Number / Student ID",
                required=True,
                description="Unique student roll number within the college.",
                aliases=[
                    "roll_number",
                    "roll_no",
                    "student_id",
                    "reg_no",
                    "registration_number",
                    "usn",
                ],
                example="23CSE001",
            ),
            ImportFieldSpec(
                key="full_name",
                label="Student Full Name",
                required=True,
                description="Official enrolled student name.",
                aliases=["full_name", "student_name", "name"],
                example="Kiran Kumar",
            ),
            ImportFieldSpec(
                key="email",
                label="Student Email",
                required=True,
                description="Valid unique institutional email address.",
                aliases=["email", "student_email", "email_id", "mail"],
                example="23cse001@college.edu",
            ),
            ImportFieldSpec(
                key="department_code",
                label="Department Code",
                required=True,
                description="Must match an existing department code.",
                aliases=["department_code", "dept_code", "dept", "department", "branch"],
                example="CSE",
            ),
            ImportFieldSpec(
                key="academic_year_code",
                label="Academic Year Code",
                required=True,
                description="Must match an existing academic year code (e.g., 2025-26).",
                aliases=[
                    "academic_year_code",
                    "academic_year",
                    "ay_code",
                    "year_code",
                    "batch_year",
                ],
                example="2025-26",
            ),
            ImportFieldSpec(
                key="section_code",
                label="Section Code",
                required=True,
                description="Must match an existing section inside the department & academic year.",
                aliases=["section_code", "section", "sec", "class_section"],
                example="CSE-A",
            ),
            ImportFieldSpec(
                key="ecap_student_id",
                label="eCAP Student ID",
                required=False,
                description="Optional eCAP student reference.",
                aliases=["ecap_student_id", "ecap_id", "erp_student_id"],
                example="ECAP-STU-001",
            ),
            ImportFieldSpec(
                key="alternative_verification_required",
                label="Alternative Verification",
                required=False,
                description=(
                    "True if student uses manual faculty verification instead of biometrics."
                ),
                aliases=["alternative_verification_required", "alt_verification", "manual_verify"],
                example="false",
            ),
        ],
    ),
    ImportCategory.CLASSROOMS: ImportCategoryMetadata(
        category=ImportCategory.CLASSROOMS,
        label="Classroom Import",
        description="Classrooms and labs mapped to department, building, and campus site.",
        fields=[
            ImportFieldSpec(
                key="department_code",
                label="Department Code",
                required=True,
                description="Owning department code.",
                aliases=["department_code", "dept_code", "dept", "department"],
                example="CSE",
            ),
            ImportFieldSpec(
                key="building",
                label="Building / Block",
                required=True,
                description="Campus building or academic block name.",
                aliases=["building", "block", "building_name", "block_name"],
                example="Block-A",
            ),
            ImportFieldSpec(
                key="floor",
                label="Floor",
                required=True,
                description="Floor identifier (e.g., 1, 2, Ground).",
                aliases=["floor", "floor_no", "level"],
                example="2",
            ),
            ImportFieldSpec(
                key="room_number",
                label="Classroom / Room Number",
                required=True,
                description="Unique room number inside the building.",
                aliases=["room_number", "room_no", "classroom_id", "classroom", "room"],
                example="A-204",
            ),
            ImportFieldSpec(
                key="campus_code",
                label="Campus / Network Site Code",
                required=False,
                description="Optional network site/campus code verified against registered sites.",
                aliases=["campus_code", "site_code", "campus", "site"],
                example="MAIN-CAMPUS",
            ),
            ImportFieldSpec(
                key="capacity",
                label="Seating Capacity",
                required=False,
                description="Positive integer student capacity (default: 60).",
                aliases=["capacity", "seats", "seating_capacity"],
                example="60",
            ),
            ImportFieldSpec(
                key="is_lab",
                label="Is Laboratory",
                required=False,
                description="true for labs, false for lecture halls.",
                aliases=["is_lab", "lab", "room_type_lab"],
                example="false",
            ),
        ],
    ),
    ImportCategory.SUBJECTS: ImportCategoryMetadata(
        category=ImportCategory.SUBJECTS,
        label="Subject Import",
        description="Departmental curriculum subjects and credit definitions.",
        fields=[
            ImportFieldSpec(
                key="department_code",
                label="Department Code",
                required=True,
                description="Owning department code.",
                aliases=["department_code", "dept_code", "dept", "department"],
                example="CSE",
            ),
            ImportFieldSpec(
                key="code",
                label="Subject Code",
                required=True,
                description="Unique course/subject code within the department.",
                aliases=["code", "subject_code", "course_code", "sub_code"],
                example="CS301",
            ),
            ImportFieldSpec(
                key="name",
                label="Subject Name",
                required=True,
                description="Course title.",
                aliases=["name", "subject_name", "course_name", "title"],
                example="Operating Systems",
            ),
            ImportFieldSpec(
                key="credits",
                label="Credits",
                required=False,
                description="Course credit count (default: 3).",
                aliases=["credits", "credit", "credit_hours"],
                example="4",
            ),
            ImportFieldSpec(
                key="ecap_subject_code",
                label="eCAP Subject Code",
                required=False,
                description="Optional eCAP subject code mapping.",
                aliases=["ecap_subject_code", "ecap_code", "erp_subject_code"],
                example="ECAP-CS301",
            ),
        ],
    ),
    ImportCategory.TIMETABLE: ImportCategoryMetadata(
        category=ImportCategory.TIMETABLE,
        label="Timetable Import",
        description="Conflict-checked period allocations per section, faculty, and classroom.",
        fields=[
            ImportFieldSpec(
                key="department_code",
                label="Department Code",
                required=True,
                description="Owning department code.",
                aliases=["department_code", "dept_code", "dept", "department"],
                example="CSE",
            ),
            ImportFieldSpec(
                key="academic_year_code",
                label="Academic Year Code",
                required=True,
                description="Academic year code for timetable version resolution.",
                aliases=["academic_year_code", "academic_year", "ay_code", "year_code"],
                example="2025-26",
            ),
            ImportFieldSpec(
                key="day_of_week",
                label="Working Day",
                required=True,
                description="1-6 (Mon-Sat) or day name (Mon, Monday, Tue...).",
                aliases=["day_of_week", "day", "working_day", "weekday"],
                example="Monday",
            ),
            ImportFieldSpec(
                key="period_number",
                label="Period Number",
                required=True,
                description="Configured department period integer (e.g., 1..8).",
                aliases=["period_number", "period_no", "period", "slot"],
                example="1",
            ),
            ImportFieldSpec(
                key="section_code",
                label="Section Code",
                required=True,
                description="Target section code.",
                aliases=["section_code", "section", "sec"],
                example="CSE-A",
            ),
            ImportFieldSpec(
                key="subject_code",
                label="Subject Code",
                required=True,
                description="Existing subject code in this department.",
                aliases=["subject_code", "course_code", "subject"],
                example="CS301",
            ),
            ImportFieldSpec(
                key="employee_code",
                label="Faculty ID / Employee Code",
                required=True,
                description="Assigned faculty member ID.",
                aliases=["employee_code", "faculty_id", "faculty_code", "emp_code"],
                example="FAC-CSE-001",
            ),
            ImportFieldSpec(
                key="building",
                label="Building",
                required=True,
                description="Classroom building name.",
                aliases=["building", "block", "building_name"],
                example="Block-A",
            ),
            ImportFieldSpec(
                key="room_number",
                label="Room Number",
                required=True,
                description="Classroom number in that building.",
                aliases=["room_number", "room_no", "classroom", "room"],
                example="A-204",
            ),
        ],
    ),
    ImportCategory.NVR_DVRS: ImportCategoryMetadata(
        category=ImportCategory.NVR_DVRS,
        label="NVR / DVR Inventory Import",
        description="Vendor-agnostic NVR and analog DVR recorders linked to network topology.",
        fields=[
            ImportFieldSpec(
                key="code",
                label="NVR / DVR Code",
                required=True,
                description="Unique NVR/DVR code within the college.",
                aliases=["code", "nvr_code", "dvr_code", "recorder_id", "device_code"],
                example="NVR-BLKA-01",
            ),
            ImportFieldSpec(
                key="name",
                label="Device Name",
                required=True,
                description="Human-readable recorder label.",
                aliases=["name", "device_name", "nvr_name"],
                example="Block-A Main NVR",
            ),
            ImportFieldSpec(
                key="manufacturer",
                label="Manufacturer",
                required=False,
                description="hikvision, dahua, uniview, generic_onvif, analog_dvr, simulated.",
                aliases=["manufacturer", "vendor", "brand", "make"],
                example="hikvision",
            ),
            ImportFieldSpec(
                key="channel_count",
                label="Channel Count",
                required=False,
                description="Number of recorder channels (1-256, default 16).",
                aliases=["channel_count", "channels", "total_channels"],
                example="32",
            ),
            ImportFieldSpec(
                key="network_hostname",
                label="Linked Network Hostname",
                required=False,
                description="Optional hostname matching registered network_devices.",
                aliases=["network_hostname", "hostname", "network_device"],
                example="nvr-blka-01.lan",
            ),
            ImportFieldSpec(
                key="host",
                label="Management Host / IP (Encrypted)",
                required=False,
                description="Optional internal management host stored encrypted at rest.",
                aliases=["host", "ip_address", "management_ip"],
                example="10.20.1.50",
            ),
            ImportFieldSpec(
                key="port",
                label="Service Port",
                required=False,
                description="Recorder service port (1-65535, default 554).",
                aliases=["port", "rtsp_port", "service_port"],
                example="554",
            ),
        ],
    ),
    ImportCategory.CAMERAS: ImportCategoryMetadata(
        category=ImportCategory.CAMERAS,
        label="Camera Inventory Import",
        description="Classroom CCTV cameras linked to departments, rooms, and NVR channels.",
        fields=[
            ImportFieldSpec(
                key="camera_code",
                label="Camera ID / Code",
                required=True,
                description="Unique camera identifier within the college.",
                aliases=["camera_code", "camera_id", "cam_code", "cam_id"],
                example="CAM-A204-01",
            ),
            ImportFieldSpec(
                key="name",
                label="Camera Name",
                required=True,
                description="Descriptive camera title.",
                aliases=["name", "camera_name", "label"],
                example="A-204 Front Overhead",
            ),
            ImportFieldSpec(
                key="department_code",
                label="Department Code",
                required=True,
                description="Department owning the classroom camera.",
                aliases=["department_code", "dept_code", "dept", "department"],
                example="CSE",
            ),
            ImportFieldSpec(
                key="building",
                label="Building",
                required=True,
                description="Classroom building name.",
                aliases=["building", "block", "building_name"],
                example="Block-A",
            ),
            ImportFieldSpec(
                key="room_number",
                label="Classroom Number",
                required=True,
                description="Existing classroom number inside the building.",
                aliases=["room_number", "room_no", "classroom", "room"],
                example="A-204",
            ),
            ImportFieldSpec(
                key="manufacturer",
                label="Manufacturer",
                required=False,
                description="hikvision, dahua, uniview, generic_onvif, analog_dvr, simulated.",
                aliases=["manufacturer", "vendor", "brand"],
                example="hikvision",
            ),
            ImportFieldSpec(
                key="protocol",
                label="Protocol",
                required=False,
                description="rtsp, onvif_rtsp, http_snapshot, simulated.",
                aliases=["protocol", "stream_protocol", "transport"],
                example="onvif_rtsp",
            ),
            ImportFieldSpec(
                key="nvr_code",
                label="NVR / DVR Code",
                required=False,
                description="Optional registered NVR/DVR code.",
                aliases=["nvr_code", "recorder_id", "dvr_code", "nvr_id"],
                example="NVR-BLKA-01",
            ),
            ImportFieldSpec(
                key="nvr_channel_number",
                label="NVR Channel Number",
                required=False,
                description="Channel slot on the linked NVR (must be unique per NVR).",
                aliases=["nvr_channel_number", "channel", "channel_no", "channel_number"],
                example="1",
            ),
            ImportFieldSpec(
                key="sample_interval_sec",
                label="Sample Interval (sec)",
                required=False,
                description="Frame sampling interval in seconds (default: 8).",
                aliases=["sample_interval_sec", "sample_interval", "interval_sec"],
                example="8",
            ),
            ImportFieldSpec(
                key="onvif_profile",
                label="ONVIF Profile",
                required=False,
                description="Optional ONVIF profile name (e.g., Profile_S).",
                aliases=["onvif_profile", "profile"],
                example="Profile_S",
            ),
        ],
    ),
}


def list_category_metadata() -> list[ImportCategoryMetadata]:
    return list(CATEGORY_SPECS.values())


def get_category_metadata(category: ImportCategory) -> ImportCategoryMetadata:
    return CATEGORY_SPECS[category]


def _normalize_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def auto_map_columns(
    category: ImportCategory,
    detected_headers: list[str],
    saved_mapping: dict[str, str] | None = None,
) -> dict[str, str]:
    """Map uploaded column headers to target system fields using saved mapping + aliases."""
    spec = CATEGORY_SPECS[category]
    alias_lookup: dict[str, str] = {}
    for field in spec.fields:
        alias_lookup[_normalize_header(field.key)] = field.key
        alias_lookup[_normalize_header(field.label)] = field.key
        for alias in field.aliases:
            alias_lookup[_normalize_header(alias)] = field.key

    mapping: dict[str, str] = {}
    saved_norm = (
        {_normalize_header(k): v for k, v in saved_mapping.items() if v} if saved_mapping else {}
    )
    valid_targets = {f.key for f in spec.fields}

    for header in detected_headers:
        if saved_mapping and header in saved_mapping and saved_mapping[header] in valid_targets:
            mapping[header] = saved_mapping[header]
            continue
        norm = _normalize_header(header)
        if norm in saved_norm and saved_norm[norm] in valid_targets:
            mapping[header] = saved_norm[norm]
            continue
        if norm in alias_lookup:
            mapping[header] = alias_lookup[norm]
    return mapping


def build_template_bytes(category: ImportCategory, file_format: str) -> tuple[bytes, str, str]:
    """Generate downloadable CSV or XLSX template bytes with example row."""
    spec = CATEGORY_SPECS[category]
    columns = [field.key for field in spec.fields]
    sample_row = {field.key: field.example for field in spec.fields}
    df = pd.DataFrame([sample_row], columns=columns)

    fmt = file_format.lower().lstrip(".")
    if fmt == "csv":
        content = df.to_csv(index=False).encode("utf-8")
        return content, "text/csv; charset=utf-8", f"smartattend_{category.value}_template.csv"

    if fmt == "xlsx":
        buf = BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name=category.value[:31])
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"smartattend_{category.value}_template.xlsx",
        )

    raise ValueError("Unsupported template format. Use 'csv' or 'xlsx'.")
