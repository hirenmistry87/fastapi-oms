from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.core.security import DUMMY_HASH, hash_password, verify_password
from app.models import Role, User
from app.schemas.user import UserCreate


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower()))


def create_user(db: Session, payload: UserCreate, role: Role = Role.CUSTOMER) -> User:
    if get_by_email(db, payload.email):
        raise ConflictError("Email already registered", code="email_taken")
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role=role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # race: two registrations at once
        db.rollback()
        raise ConflictError("Email already registered", code="email_taken")
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = get_by_email(db, email)
    if user is None:
        verify_password(password, DUMMY_HASH)  # equalise timing
        return None
    if not verify_password(password, user.hashed_password) or not user.is_active:
        return None
    return user
