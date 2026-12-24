"""Submission synchronization, reviewer listing, detail, review, and audit endpoints."""

import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import desc, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..contracts import (
    ContractValidationError,
    canonical_payload_sha256,
    get_schema,
    validate_submission_contract,
)
from ..db import get_db
from ..masking import mask_submission_fields
from ..models import AuditEvent, Submission, User
from ..schemas import (
    AuditEventOut,
    AuditListResponse,
    ReviewUpdateRequest,
    SubmissionCreateRequest,
    SubmissionDetailOut,
    SubmissionListResponse,
    SubmissionReceiptResponse,
    SubmissionStatsOut,
    SubmissionSummaryOut,
)
from ..security import require_roles

router = APIRouter(prefix="/v1", tags=["submissions"])


def _to_audit_out(event: AuditEvent) -> AuditEventOut:
    return AuditEventOut(
        id=event.id,
        event_type=event.event_type,
        actor_username=event.actor.username if event.actor else None,
        submission_uuid=event.submission_uuid,
        template_id=event.template_id,
        detail=event.detail,
        created_at=event.created_at,
    )


def _to_summary(row: Submission) -> SubmissionSummaryOut:
    schema = get_schema(row.template_id, row.template_version)
    masked_fields_dict, masked_keys = mask_submission_fields(row.fields, schema)
    return SubmissionSummaryOut(
        record_id=row.id,
        submission_id=row.submission_id,
        template_id=row.template_id,
        template_version=row.template_version,
        applicant_name=row.fields.get("applicant_name"),
        village=row.fields.get("village"),
        district=row.fields.get("district"),
        masked_fields=masked_keys,
        fields=masked_fields_dict,
        review_flags=list(row.review_flags),
        review_status=row.review_status,
        reviewer_notes=row.reviewer_notes,
        reviewed_at=row.reviewed_at,
        received_at=row.received_at,
        submitter_username=row.submitter.username if row.submitter else "unknown",
    )


@router.post("/submissions", response_model=SubmissionReceiptResponse)
def submit_form(
    payload: SubmissionCreateRequest,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    user: User = Depends(require_roles("submitter", "admin")),
    db: Session = Depends(get_db),
) -> SubmissionReceiptResponse:
    if not idempotency_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header is required.",
        )
    try:
        key_uuid = uuid.UUID(idempotency_key.strip())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header must be a valid UUID.",
        ) from exc
    if key_uuid != payload.submission_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header must match submission_id.",
        )

    try:
        validate_submission_contract(
            template_id=payload.template_id,
            template_version=payload.template_version,
            fields=payload.fields,
            confirmed_fields=payload.confirmed_fields,
            review_flags=payload.review_flags,
            final_confirmed=payload.final_confirmed,
        )
    except ContractValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    digest = canonical_payload_sha256(
        submission_id=str(payload.submission_id),
        template_id=payload.template_id,
        template_version=payload.template_version,
        fields=payload.fields,
        confirmed_fields=payload.confirmed_fields,
        review_flags=payload.review_flags,
        final_confirmed=payload.final_confirmed,
    )
    now = datetime.now(timezone.utc)
    record_id = uuid.uuid4()

    inserted_row = None
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        stmt = (
            pg_insert(Submission)
            .values(
                id=record_id,
                submission_id=payload.submission_id,
                submitter_id=user.id,
                template_id=payload.template_id,
                template_version=payload.template_version,
                fields=payload.fields,
                confirmed_fields=payload.confirmed_fields,
                review_flags=payload.review_flags,
                final_confirmed=payload.final_confirmed,
                payload_sha256=digest,
                review_status="pending",
                received_at=now,
            )
            .on_conflict_do_nothing(index_elements=[Submission.submitter_id, Submission.submission_id])
            .returning(Submission.id, Submission.received_at)
        )
        inserted_row = db.execute(stmt).first()
    else:
        try:
            with db.begin_nested():
                candidate = Submission(
                    id=record_id,
                    submission_id=payload.submission_id,
                    submitter_id=user.id,
                    template_id=payload.template_id,
                    template_version=payload.template_version,
                    fields=payload.fields,
                    confirmed_fields=payload.confirmed_fields,
                    review_flags=payload.review_flags,
                    final_confirmed=payload.final_confirmed,
                    payload_sha256=digest,
                    review_status="pending",
                    received_at=now,
                )
                db.add(candidate)
                db.flush()
                inserted_row = (candidate.id, candidate.received_at)
        except IntegrityError:
            inserted_row = None

    if inserted_row is not None:
        db.add(
            AuditEvent(
                event_type="submission.created",
                actor_id=user.id,
                submission_record_id=inserted_row[0],
                submission_uuid=payload.submission_id,
                template_id=payload.template_id,
                detail=(
                    f"Accepted {payload.template_id} v{payload.template_version} "
                    f"({len(payload.review_flags)} flagged fields)."
                ),
            )
        )
        db.commit()
        response.status_code = status.HTTP_201_CREATED
        return SubmissionReceiptResponse(
            submission_id=payload.submission_id,
            received_at=inserted_row[1],
            template_id=payload.template_id,
            template_version=payload.template_version,
            idempotent_replay=False,
        )

    existing = db.scalar(
        select(Submission).where(
            Submission.submitter_id == user.id,
            Submission.submission_id == payload.submission_id,
        )
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent submission conflict.")

    if existing.payload_sha256 == digest:
        db.add(
            AuditEvent(
                event_type="submission.replayed",
                actor_id=user.id,
                submission_record_id=existing.id,
                submission_uuid=existing.submission_id,
                template_id=existing.template_id,
                detail="Idempotent replay returned existing receipt.",
            )
        )
        db.commit()
        response.status_code = status.HTTP_200_OK
        return SubmissionReceiptResponse(
            submission_id=existing.submission_id,
            received_at=existing.received_at,
            template_id=existing.template_id,
            template_version=existing.template_version,
            idempotent_replay=True,
        )

    db.add(
        AuditEvent(
            event_type="submission.conflict",
            actor_id=user.id,
            submission_record_id=existing.id,
            submission_uuid=existing.submission_id,
            template_id=existing.template_id,
            detail="Rejected conflicting payload under previously acknowledged submission_id.",
        )
    )
    db.commit()
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Submission ID already acknowledged with a different payload.",
    )


@router.get("/submissions", response_model=SubmissionListResponse)
def list_submissions(
    search: str | None = Query(default=None, max_length=120),
    template_id: str | None = Query(default=None, max_length=80),
    review_status: str | None = Query(default=None, max_length=32),
    flagged_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _user: User = Depends(require_roles("reviewer", "admin")),
    db: Session = Depends(get_db),
) -> SubmissionListResponse:
    rows = list(
        db.scalars(
            select(Submission)
            .options(joinedload(Submission.submitter))
            .order_by(desc(Submission.received_at))
        ).unique()
    )

    stats = SubmissionStatsOut(
        total=len(rows),
        pending=sum(1 for r in rows if r.review_status == "pending"),
        approved=sum(1 for r in rows if r.review_status == "approved"),
        needs_correction=sum(1 for r in rows if r.review_status == "needs_correction"),
        rejected=sum(1 for r in rows if r.review_status == "rejected"),
        flagged=sum(1 for r in rows if len(r.review_flags) > 0),
    )

    filtered = rows
    if template_id:
        filtered = [r for r in filtered if r.template_id == template_id]
    if review_status:
        filtered = [r for r in filtered if r.review_status == review_status]
    if flagged_only:
        filtered = [r for r in filtered if len(r.review_flags) > 0]
    if search and search.strip():
        needle = search.strip().lower()
        filtered = [
            r
            for r in filtered
            if needle in str(r.submission_id).lower()
            or needle in r.template_id.lower()
            or needle in str(r.fields.get("applicant_name", "")).lower()
            or needle in str(r.fields.get("village", "")).lower()
            or needle in str(r.fields.get("district", "")).lower()
        ]

    total = len(filtered)
    start = (page - 1) * page_size
    page_items = [_to_summary(row) for row in filtered[start : start + page_size]]
    return SubmissionListResponse(
        items=page_items,
        total=total,
        page=page,
        page_size=page_size,
        stats=stats,
    )


@router.get("/submissions/{target_id}", response_model=SubmissionDetailOut)
def get_submission_detail(
    target_id: uuid.UUID,
    _user: User = Depends(require_roles("reviewer", "admin")),
    db: Session = Depends(get_db),
) -> SubmissionDetailOut:
    row = db.scalar(
        select(Submission)
        .options(joinedload(Submission.submitter), joinedload(Submission.reviewer))
        .where(or_(Submission.id == target_id, Submission.submission_id == target_id))
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found.")

    events = list(
        db.scalars(
            select(AuditEvent)
            .options(joinedload(AuditEvent.actor))
            .where(
                or_(
                    AuditEvent.submission_record_id == row.id,
                    AuditEvent.submission_uuid == row.submission_id,
                )
            )
            .order_by(desc(AuditEvent.created_at))
        ).unique()
    )
    summary = _to_summary(row)
    return SubmissionDetailOut(
        **summary.model_dump(),
        confirmed_fields=list(row.confirmed_fields),
        final_confirmed=row.final_confirmed,
        reviewer_username=row.reviewer.username if row.reviewer else None,
        audit_events=[_to_audit_out(ev) for ev in events],
    )


@router.post("/submissions/{target_id}/review", response_model=SubmissionDetailOut)
def review_submission(
    target_id: uuid.UUID,
    payload: ReviewUpdateRequest,
    user: User = Depends(require_roles("reviewer", "admin")),
    db: Session = Depends(get_db),
) -> SubmissionDetailOut:
    row = db.scalar(
        select(Submission)
        .options(joinedload(Submission.submitter), joinedload(Submission.reviewer))
        .where(or_(Submission.id == target_id, Submission.submission_id == target_id))
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found.")

    notes = payload.notes.strip() if payload.notes and payload.notes.strip() else None
    row.review_status = payload.decision
    row.reviewer_id = user.id
    row.reviewer_notes = notes
    row.reviewed_at = datetime.now(timezone.utc)
    db.add(
        AuditEvent(
            event_type="submission.reviewed",
            actor_id=user.id,
            submission_record_id=row.id,
            submission_uuid=row.submission_id,
            template_id=row.template_id,
            detail=f"Reviewer set status to '{payload.decision}'.",
        )
    )
    db.commit()
    db.refresh(row)
    return get_submission_detail(row.id, user, db)


@router.get("/audit-events", response_model=AuditListResponse)
def list_audit_events(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _user: User = Depends(require_roles("reviewer", "admin")),
    db: Session = Depends(get_db),
) -> AuditListResponse:
    events = list(
        db.scalars(
            select(AuditEvent)
            .options(joinedload(AuditEvent.actor))
            .order_by(desc(AuditEvent.created_at), desc(AuditEvent.id))
        ).unique()
    )
    total = len(events)
    start = (page - 1) * page_size
    return AuditListResponse(
        items=[_to_audit_out(ev) for ev in events[start : start + page_size]],
        total=total,
        page=page,
        page_size=page_size,
    )
