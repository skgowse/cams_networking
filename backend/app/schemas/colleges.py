from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import CameraManufacturer


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OnboardingStepRead(ORMBase):
    id: str
    step_key: str
    step_order: int
    is_completed: bool
    completed_at: datetime | None


class CollegeCreate(BaseModel):
    code: str = Field(min_length=2, max_length=30)
    name: str = Field(min_length=3, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    ecap_portal_type: str = Field(default="simulated", max_length=60)


class CollegeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    ecap_portal_type: str | None = Field(default=None, max_length=60)
    is_active: bool | None = None


class CollegeRead(ORMBase):
    id: str
    code: str
    name: str
    city: str | None
    state: str | None
    ecap_portal_type: str
    onboarding_completed: bool
    is_active: bool
    created_at: datetime
    steps: list[OnboardingStepRead] = []
    progress_percent: int = 0


class OnboardingAdminStepRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)


class DepartmentSeedInput(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=150)


class ClassroomSeedInput(BaseModel):
    department_code: str = Field(min_length=2, max_length=20)
    building: str = Field(min_length=1, max_length=80)
    floor: str = Field(min_length=1, max_length=20)
    room_number: str = Field(min_length=1, max_length=30)
    capacity: int = Field(default=60, ge=5, le=500)


class OnboardingAcademicsStepRequest(BaseModel):
    academic_year_code: str = Field(min_length=4, max_length=30)
    academic_year_label: str = Field(min_length=4, max_length=100)
    start_date: date
    end_date: date
    departments: list[DepartmentSeedInput] = Field(min_length=1)
    classrooms: list[ClassroomSeedInput] = Field(default_factory=list)


class OnboardingInfrastructureStepRequest(BaseModel):
    site_code: str = Field(min_length=2, max_length=40)
    site_name: str = Field(min_length=2, max_length=150)
    building: str | None = Field(default=None, max_length=100)
    cctv_vlan_tag: int = Field(ge=1, le=4094)
    cctv_vlan_name: str = Field(min_length=2, max_length=100)
    subnet_cidr: str = Field(min_length=7, max_length=40)
    default_cctv_vendor: CameraManufacturer = CameraManufacturer.SIMULATED


class OnboardingCompleteRequest(BaseModel):
    ecap_portal_type: str = Field(default="simulated", max_length=60)
    confirm_faculty_approval_governance: bool = True


class CollegeSummaryResources(BaseModel):
    college: CollegeRead
    departments_count: int
    academic_years_count: int
    classrooms_count: int
    network_sites_count: int
    network_vlans_count: int
    users_count: int
