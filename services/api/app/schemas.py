"""Pydantic request and response models for the FastAPI service."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)


class UserSummary(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    role: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary


class SubmissionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    submission_id: uuid.UUID
    template_id: str = Field(min_length=1, max_length=80)
    template_version: int = Field(ge=1, strict=True)
    fields: dict[str, Any]
    confirmed_fields: list[str]
    review_flags: list[str] = Field(default_factory=list)
    final_confirmed: bool = Field(strict=True)


class SubmissionReceiptResponse(BaseModel):
    submission_id: uuid.UUID
    received_at: datetime
    template_id: str
    template_version: int
    status: Literal["accepted"] = "accepted"
    idempotent_replay: bool = False


class ReviewUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "needs_correction", "rejected"]
    notes: str | None = Field(default=None, max_length=1000)


class AuditEventOut(BaseModel):
    id: int
    event_type: str
    actor_username: str | None = None
    submission_uuid: uuid.UUID | None = None
    template_id: str | None = None
    detail: str
    created_at: datetime


class SubmissionSummaryOut(BaseModel):
    record_id: uuid.UUID
    submission_id: uuid.UUID
    template_id: str
    template_version: int
    applicant_name: str | None = None
    village: str | None = None
    district: str | None = None
    masked_fields: list[str]
    fields: dict[str, Any]
    review_flags: list[str]
    review_status: str
    reviewer_notes: str | None = None
    reviewed_at: datetime | None = None
    received_at: datetime
    submitter_username: str


class SubmissionDetailOut(SubmissionSummaryOut):
    confirmed_fields: list[str]
    final_confirmed: bool
    reviewer_username: str | None = None
    audit_events: list[AuditEventOut]


class SubmissionStatsOut(BaseModel):
    total: int
    pending: int
    approved: int
    needs_correction: int
    rejected: int
    flagged: int


class SubmissionListResponse(BaseModel):
    items: list[SubmissionSummaryOut]
    total: int
    page: int
    page_size: int
    stats: SubmissionStatsOut


class AuditListResponse(BaseModel):
    items: list[AuditEventOut]
    total: int
    page: int
    page_size: int
