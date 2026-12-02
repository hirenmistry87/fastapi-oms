from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import UnauthorizedError
from app.core.security import create_token, decode_token
from app.models import User
from app.schemas.user import RefreshRequest, Token, UserCreate, UserRead
from app.services import user_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_tokens(user: User) -> Token:
    return Token(
        access_token=create_token(user.id, "access"),
        refresh_token=create_token(user.id, "refresh"),
    )


@router.post("/register", response_model=UserRead, status_code=201, summary="Create a customer account")
def register_user(payload: UserCreate, db: DbSession):
    return user_service.create_user(db, payload)


@router.post("/login", response_model=Token, summary="Exchange email + password for tokens")
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession):
    # OAuth2 form field is called "username"; we use it for the email address.
    user = user_service.authenticate(db, form.username, form.password)
    if user is None:
        raise UnauthorizedError("Incorrect email or password")
    return _issue_tokens(user)


@router.post("/refresh", response_model=Token, summary="Get a new token pair from a refresh token")
def refresh_access_token(body: RefreshRequest, db: DbSession):
    payload = decode_token(body.refresh_token, "refresh")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")
    return _issue_tokens(user)


@router.get("/me", response_model=UserRead, summary="Current user profile")
def read_me(user: CurrentUser):
    return user
