"""Integration tests for FastAPI + PostgreSQL idempotency, masking, RBAC, and review."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import secrets
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app.config import get_settings
from app.db import get_engine, reset_db_cache
from app.main import create_app
from app.models import AuditEvent, Submission, User
from app.seed import ensure_demo_users

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = json.loads((ROOT / "fixtures" / "submissions.json").read_text(encoding="utf-8"))
API_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def isolated_database():
    if not os.environ.get("JANAVANI_DATABASE_URL"):
        pytest.skip("Set JANAVANI_DATABASE_URL to run PostgreSQL API integration tests.")
    url = make_url(os.environ["JANAVANI_DATABASE_URL"])
    assert url.get_backend_name() == "postgresql"
    schema = "janavani_test_" + uuid.uuid4().hex
    admin = create_engine(url)
    with admin.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        with pytest.MonkeyPatch.context() as env:
            isolated = url.update_query_dict({"options": "-csearch_path=" + schema})
            env.setenv("JANAVANI_DATABASE_URL", isolated.render_as_string(hide_password=False))
            env.setenv("JANAVANI_ENV", "test")
            env.setenv("JANAVANI_SEED_DEMO_USERS", "true")
            env.setenv("JANAVANI_AUTH_SECRET", secrets.token_hex(32))
            for role in ("REVIEWER", "SUBMITTER", "ADMIN"):
                env.setenv(f"JANAVANI_DEMO_{role}_PASSWORD", secrets.token_hex(24))
            yield
    finally:
        reset_db_cache()
        get_settings.cache_clear()
        with admin.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        admin.dispose()


@pytest.fixture(scope="module")
def api_env(isolated_database):
    get_settings.cache_clear()
    reset_db_cache()

    alembic_cfg = Config(str(API_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    command.upgrade(alembic_cfg, "head")

    engine = get_engine()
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


def test_validation_does_not_echo_secrets_or_accept_implicit_confirmation(api_env):
    secret = secrets.token_hex(16)
    invalid = api_env.post("/v1/auth/login", json={"password": secret})
    assert invalid.status_code == 422 and secret not in invalid.text
    settings = get_settings()
    token = _login(api_env, "submitter@janavani.demo", settings.demo_submitter_password)
    sample = dict(FIXTURES[0], submission_id=str(uuid.uuid4()))
    headers = {"Idempotency-Key": sample["submission_id"], "Authorization": f"Bearer {token}"}
    for change in ({"final_confirmed": False}, {"final_confirmed": "yes"},
                   {"confirmed_fields": []}, {"review_flags": ["unknown"]},
                   {"fields": dict(sample["fields"], survey_number=secret)},
                   {"fields": dict(sample["fields"], land_area=0.00001)}):
        result = api_env.post("/v1/submissions", headers=headers, json=sample | change)
        assert result.status_code == 422 and secret not in result.text
    sample["fields"] = dict(sample["fields"], land_area=0.3)
    assert api_env.post("/v1/submissions", headers=headers, json=sample).status_code == 201


def test_lost_ack_and_two_submitters_sharing_client_uuid(api_env):
    settings = get_settings()
    sample = dict(FIXTURES[1], submission_id=str(uuid.uuid4()))
    key = sample["submission_id"]
    for name, password in [("submitter", settings.demo_submitter_password),
                           ("admin", settings.demo_admin_password)]:
        token = _login(api_env, name + "@janavani.demo", password)
        headers = {"Authorization": "Bearer " + token, "Idempotency-Key": key}
        # The client discards the first acknowledgement and sends exactly the original request.
        assert api_env.post("/v1/submissions", headers=headers, json=sample).status_code == 201
        retry = api_env.post("/v1/submissions", headers=headers, json=sample)
        assert retry.status_code == 200 and retry.json()["idempotent_replay"]
    reviewer = _login(api_env, "reviewer@janavani.demo", settings.demo_reviewer_password)
    headers = {"Authorization": "Bearer " + reviewer}
    assert api_env.get("/v1/submissions/" + key, headers=headers).status_code == 409
    rows = api_env.get("/v1/submissions", params={"search": key}, headers=headers).json()["items"]
    assert len(rows) == 2
    for row in rows:
        detail = api_env.get("/v1/submissions/" + row["record_id"], headers=headers).json()
        assert detail["submitter_username"] == row["submitter_username"]
        assert {event["actor_username"] for event in detail["audit_events"]} == {row["submitter_username"]}
