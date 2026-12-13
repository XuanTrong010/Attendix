from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator


Code = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True,
                                        min_length=1, max_length=30)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
FaceStatus = Literal["no_images", "incomplete", "pending_ai", "registered", "failed", "pending_review", "rejected"]
EntityId = Annotated[int, Field(gt=0, le=2**63 - 1)]


class StudentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_code: Code
    full_name: Name
    email: EmailStr | None = None
    class_id: EntityId

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("email")
    @classmethod
    def check_email_length(cls, value):
        if value and len(value) > 254:
            raise ValueError("Email exceeds 254 characters")
        return value


class StudentUpdate(StudentInput):
    class_id: EntityId | None = None


class StudentTransfer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_class_id: EntityId | None
    to_class_id: EntityId


class ClassInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    class_code: Code
    name: Name
    major_id: EntityId
    cohort_id: EntityId


class CatalogInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Code
    name: Name


class CatalogView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


class ClassRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    class_code: str
    name: str


class ClassView(ClassRef):
    student_count: int
    subject_count: int
    major: CatalogView
    cohort: CatalogView


class StudentView(BaseModel):
    id: int
    student_code: str
    full_name: str
    email: str | None
    classroom: ClassRef | None
    legacy_classes: list[ClassRef]
    image_count: int | None
    face_status: FaceStatus | None


class DeletedStudentView(BaseModel):
    id: int
    student_code: str
    full_name: str
    classroom: ClassRef | None
    deleted_at: datetime | None
    deleted_by_name: str | None
    deleted_scope: str | None
    face_status: FaceStatus | None


class StudentDeleteResult(BaseModel):
    student_id: int
    mode: Literal["soft_deleted", "removed_from_class"]
    removed_class_id: int | None = None
    message: str


class BulkDeleteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_ids: list[EntityId] = Field(min_length=1, max_length=100)
    class_id: EntityId | None = None


class BulkDeleteResult(BaseModel):
    deleted_ids: list[int]
    removed_from_class_ids: list[int]
    denied_ids: list[int]
    not_found_ids: list[int]
    total_requested: int
    total_succeeded: int
    message: str


class StudentDeletionAuditView(BaseModel):
    id: int
    student_id: int
    actor_id: int | None
    actor_username: str | None
    actor_role: str | None
    action: str
    scope: str
    result: str
    detail: str | None
    created_at: datetime


class Collection[T](BaseModel):
    items: list[T]
    total: int


class Page[T](Collection[T]):
    page: int
    page_size: int


class FaceImageView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mime_type: str
    size_bytes: int
    width: int
    height: int
    consent_at: datetime
    created_at: datetime
    status: Literal["pending_ai"]


class SessionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: EntityId
    starts_at: AwareDatetime
    status: Literal["open", "closed"] = "open"


class SessionView(BaseModel):
    id: int
    class_id: int
    subject_id: int
    starts_at: AwareDatetime
    status: Literal["open", "closed"]
    result_count: int
