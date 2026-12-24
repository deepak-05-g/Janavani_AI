"""Development-only user seeding for the fictional demo institution."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings
from .models import User
from .security import hash_password


def ensure_demo_users(db: Session, settings: Settings) -> None:
    if not settings.seed_demo_users or settings.env.lower() not in {"development", "test"}:
        return

    demo_accounts = [
        ("submitter@janavani.demo", "Field Operator (Demo)", "submitter", settings.demo_submitter_password),
        ("reviewer@janavani.demo", "Bank Reviewer (Demo)", "reviewer", settings.demo_reviewer_password),
        ("admin@janavani.demo", "Institution Admin (Demo)", "admin", settings.demo_admin_password),
    ]
    if any(len(password) < 16 for _, _, _, password in demo_accounts):
        raise RuntimeError("Set all three local demo passwords before enabling seeding.")
    changed = False
    for username, display_name, role, raw_password in demo_accounts:
        existing = db.scalar(select(User).where(User.username == username))
        if existing is None:
            db.add(
                User(
                    username=username,
                    display_name=display_name,
                    role=role,
                    password_hash=hash_password(raw_password),
                    is_active=True,
                )
            )
            changed = True
    if changed:
        db.commit()
