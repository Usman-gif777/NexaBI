import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.user import AuthSession, MfaRecoveryCode, PasswordResetToken, User


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def count(self) -> int:
        return self.db.scalar(select(func.count()).select_from(User)) or 0

    def all_users(self) -> Sequence[User]:
        return self.db.scalars(select(User).order_by(User.created_at, User.id)).all()

    def get(self, user_id: uuid.UUID) -> User | None:
        return self.db.get(User, user_id)

    def by_email(self, email: str) -> User | None:
        return self.db.scalars(select(User).where(User.email == email)).first()

    def by_oidc(self, issuer: str, subject: str) -> User | None:
        return self.db.scalar(select(User).where(User.oidc_issuer == issuer, User.oidc_subject == subject))

    def lock_registration(self) -> None:
        """Serialise sign-ups until this transaction ends. SQLite already does (one writer); on PostgreSQL two simultaneous
        first sign-ups would each see only their own new row, so take a transaction-scoped advisory lock."""
        if self.db.get_bind().dialect.name == "postgresql":
            self.db.execute(text("SELECT pg_advisory_xact_lock(727001)"))

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user

    def candidates(self, q: str, exclude: uuid.UUID, limit: int) -> Sequence[User]:
        """Active accounts whose e-mail starts with `q`, or whose name has a word starting with `q`. Never a substring
        match, so a short fragment cannot be used to list the user base."""
        term = q.lower().replace("\\", "").replace("%", "").replace("_", "")
        stmt = (
            select(User)
            .where(
                User.is_active.is_(True),
                User.id != exclude,
                or_(
                    User.email.like(f"{term}%"),
                    func.lower(User.display_name).like(f"{term}%"),
                    func.lower(User.display_name).like(f"% {term}%"),
                ),
            )
            .order_by(User.display_name)
            .limit(limit)
        )
        return self.db.scalars(stmt).all()

    def flush(self) -> None:
        self.db.flush()

    def claim_unowned_projects(self, user_id: uuid.UUID) -> int:
        res = self.db.execute(update(Project).where(Project.owner_id.is_(None)).values(owner_id=user_id))
        return res.rowcount or 0

    # sessions
    def add_session(self, s: AuthSession) -> None:
        self.db.add(s)

    def session_by_hash(self, token_hash: str) -> AuthSession | None:
        return self.db.scalars(select(AuthSession).where(AuthSession.token_hash == token_hash)).first()

    def revoke_session(self, s: AuthSession, when: datetime) -> None:
        s.revoked_at = when

    def revoke_all_sessions(self, user_id: uuid.UUID, when: datetime, except_id: uuid.UUID | None = None) -> None:
        stmt = update(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        if except_id is not None:
            stmt = stmt.where(AuthSession.id != except_id)
        self.db.execute(stmt.values(revoked_at=when))

    def admin_count(self) -> int:
        return self.db.scalar(
            select(func.count()).select_from(User).where(User.is_admin.is_(True), User.is_active.is_(True))
        ) or 0

    def active_session_count(self, now: datetime) -> int:
        return self.db.scalar(
            select(func.count()).select_from(AuthSession).where(
                AuthSession.revoked_at.is_(None), AuthSession.expires_at > now
            )
        ) or 0

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    # ------------------------------------------------------------------ two-factor recovery codes
    def recovery_codes(self, user_id: uuid.UUID) -> list[MfaRecoveryCode]:
        return list(self.db.scalars(select(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id)).all())

    def replace_recovery_codes(self, user_id: uuid.UUID, hashes: list[str]) -> None:
        self.db.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id))
        for h in hashes:
            self.db.add(MfaRecoveryCode(user_id=user_id, code_hash=h))

    # ------------------------------------------------------------------ password reset tokens
    def add_reset_token(self, row: PasswordResetToken) -> None:
        self.db.add(row)

    def reset_token_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        return self.db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash))
