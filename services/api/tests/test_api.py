"""Integration tests for FastAPI + PostgreSQL idempotency, masking, RBAC, and review."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select, text

from app.config import get_settings
from app.db import get_engine, reset_db_cache
from app.main import create_app
from app.models import AuditEvent, Submission, User
from app.seed import ensure_demo_users

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = json.loads((ROOT / "fixtures" / "submissions.json").read_text(encoding="utf-8"))
API_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def api_env():
    if not os.environ.get("JANAVANI_DATABASE_URL"):
        pytest.skip("Set JANAVANI_DATABASE_URL to run PostgreSQL API integration tests.")
    get_settings.cache_clear()
    reset_db_cache()

    alembic_cfg = Config(str(API_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    command.upgrade(alembic_cfg, "head")

    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE audit_events, submissions, users RESTART IDENTITY CASCADE"))

    from sqlalchemy.orm import Session

    settings = get_settings()
    with Session(engine) as db:
        ensure_demo_users(db, settings)

    app = create_app()
    with TestClient(app) as client:
        yield client

    reset_db_cache()


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post("/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_health_and_forms_contracts(api_env: TestClient):
    health = api_env.get("/v1/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "database": "connected"}

    forms = api_env.get("/v1/forms")
    assert forms.status_code == 200
    ids = {item["template_id"] for item in forms.json()["items"]}
    assert ids == {"agricultural_loan", "bank_account", "agricultural_insurance"}


def test_role_enforcement_and_validation(api_env: TestClient):
    settings = get_settings()
    submitter_token = _login(api_env, "submitter@janavani.demo", settings.demo_submitter_password)
    reviewer_token = _login(api_env, "reviewer@janavani.demo", settings.demo_reviewer_password)

    # Unauthenticated access is denied
    assert api_env.get("/v1/submissions").status_code == 401
    assert api_env.post("/v1/submissions", json=FIXTURES[0]).status_code == 401

    # Submitter cannot read reviewer listing
    denied = api_env.get("/v1/submissions", headers={"Authorization": f"Bearer {submitter_token}"})
    assert denied.status_code == 403

    # Reviewer cannot submit forms
    denied_submit = api_env.post(
        "/v1/submissions",
        json=FIXTURES[0],
        headers={
            "Authorization": f"Bearer {reviewer_token}",
            "Idempotency-Key": FIXTURES[0]["submission_id"],
        },
    )
    assert denied_submit.status_code == 403

    # Missing Idempotency-Key or unconfirmed form is rejected
    missing_header = api_env.post(
        "/v1/submissions",
        json=FIXTURES[0],
        headers={"Authorization": f"Bearer {submitter_token}"},
    )
    assert missing_header.status_code == 400

    bad_payload = dict(FIXTURES[1])
    bad_payload["fields"] = dict(FIXTURES[1]["fields"], date_of_birth="2999-01-01")
    invalid_date = api_env.post(
        "/v1/submissions",
        json=bad_payload,
        headers={
            "Authorization": f"Bearer {submitter_token}",
            "Idempotency-Key": bad_payload["submission_id"],
        },
    )
    assert invalid_date.status_code == 422


def test_ten_concurrent_identical_submissions_and_conflict_replay(api_env: TestClient):
    settings = get_settings()
    submitter_token = _login(api_env, "submitter@janavani.demo", settings.demo_submitter_password)
    reviewer_token = _login(api_env, "reviewer@janavani.demo", settings.demo_reviewer_password)

    concurrent_id = str(uuid.uuid4())
    payload = dict(FIXTURES[0], submission_id=concurrent_id)
    headers = {
        "Authorization": f"Bearer {submitter_token}",
        "Idempotency-Key": concurrent_id,
    }

    def send_once():
        with TestClient(api_env.app) as thread_client:
            return thread_client.post("/v1/submissions", json=payload, headers=headers)

    with ThreadPoolExecutor(max_workers=10) as pool:
        responses = list(pool.map(lambda _: send_once(), range(10)))

    assert all(res.status_code in {200, 201} for res in responses), [r.text for r in responses]
    receipts = {(r.json()["submission_id"], r.json()["received_at"]) for r in responses}
    assert len(receipts) == 1

    # Verify PostgreSQL contains exactly 1 row for this submission_id
    from sqlalchemy.orm import Session

    with Session(get_engine()) as db:
        count = db.scalar(
            select(func.count()).select_from(Submission).where(Submission.submission_id == uuid.UUID(concurrent_id))
        )
        assert count == 1

    # Changed payload under the same key returns 409 Conflict and preserves original record
    conflicting = dict(payload)
    conflicting["fields"] = dict(payload["fields"], requested_loan_amount=99999)
    conflict_res = api_env.post("/v1/submissions", json=conflicting, headers=headers)
    assert conflict_res.status_code == 409

    detail = api_env.get(
        f"/v1/submissions/{concurrent_id}",
        headers={"Authorization": f"Bearer {reviewer_token}"},
    )
    assert detail.status_code == 200
    body = detail.json()
    assert body["fields"]["requested_loan_amount"] == 25000
    # Survey number is masked for reviewers
    assert body["fields"]["survey_number"] == "••••2A"
    assert "survey_number" in body["masked_fields"]


def test_all_three_categories_listing_masking_review_and_audit(api_env: TestClient):
    settings = get_settings()
    submitter_token = _login(api_env, "submitter@janavani.demo", settings.demo_submitter_password)
    reviewer_token = _login(api_env, "reviewer@janavani.demo", settings.demo_reviewer_password)

    for sample in FIXTURES:
        res = api_env.post(
            "/v1/submissions",
            json=sample,
            headers={
                "Authorization": f"Bearer {submitter_token}",
                "Idempotency-Key": sample["submission_id"],
            },
        )
        assert res.status_code in {200, 201}, res.text

    listed = api_env.get(
        "/v1/submissions?template_id=agricultural_insurance",
        headers={"Authorization": f"Bearer {reviewer_token}"},
    )
    assert listed.status_code == 200
    data = listed.json()
    assert data["total"] == 1
    assert data["items"][0]["fields"]["survey_number"] == "••••2A"

    target = FIXTURES[2]["submission_id"]
    reviewed = api_env.post(
        f"/v1/submissions/{target}/review",
        json={"decision": "approved", "notes": "Verified fictional parcel and sowing date."},
        headers={"Authorization": f"Bearer {reviewer_token}"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["review_status"] == "approved"
    assert any(ev["event_type"] == "submission.reviewed" for ev in reviewed.json()["audit_events"])

    # Verify audit events never record sensitive survey_number raw digits
    from sqlalchemy.orm import Session

    with Session(get_engine()) as db:
        details = list(db.scalars(select(AuditEvent.detail)))
        assert all("007/02A" not in d for d in details)

    # Search, pagination, audit listing, and tampered token rejection
    searched = api_env.get(
        "/v1/submissions?search=Samplepura&page=1&page_size=2",
        headers={"Authorization": f"Bearer {reviewer_token}"},
    )
    assert searched.status_code == 200
    assert searched.json()["total"] >= 3
    assert len(searched.json()["items"]) == 2

    audit_feed = api_env.get(
        "/v1/audit-events?page=1&page_size=10",
        headers={"Authorization": f"Bearer {reviewer_token}"},
    )
    assert audit_feed.status_code == 200
    assert audit_feed.json()["total"] >= 3

    tampered = api_env.get(
        "/v1/submissions",
        headers={"Authorization": f"Bearer {reviewer_token}tampered"},
    )
    assert tampered.status_code == 401
