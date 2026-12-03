"""Authentication API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.dependencies import (
    AuthServiceDep,
    CurrentActiveUserDep,
    DbSession,
    RateLimiter,
)
from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.user import (
    RefreshTokenRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.infrastructure.database.models.watchlist import UserWatchlist

router = APIRouter(prefix="/auth", tags=["Authentication"])

login_rate_limiter = RateLimiter(requests_per_window=5, window_seconds=60)
standard_rate_limiter = RateLimiter(requests_per_window=100, window_seconds=60)


@router.post(
    "/register",
    response_model=SuccessResponse[UserResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
    dependencies=[Depends(standard_rate_limiter)],
)
async def register(
    request: UserRegisterRequest,
    auth_service: AuthServiceDep,
) -> SuccessResponse[UserResponse]:
    """Register a new user account with normalized
    email and password strength validation."""
    user = await auth_service.register(request)
    return success_response(user)


@router.post(
    "/login",
    response_model=SuccessResponse[TokenResponse],
    status_code=status.HTTP_200_OK,
    summary="Authenticate credentials and return JWT token pair",
    dependencies=[Depends(login_rate_limiter)],
)
async def login(
    request: UserLoginRequest,
    auth_service: AuthServiceDep,
) -> SuccessResponse[TokenResponse]:
    """
    Authenticate user with email and password,
    returning Access + Refresh JWT tokens.
    """
    tokens = await auth_service.login(request.email, request.password)
    return success_response(tokens)


@router.post(
    "/logout",
    response_model=SuccessResponse[dict[str, str]],
    status_code=status.HTTP_200_OK,
    summary="Revoke refresh token and log out user",
    dependencies=[Depends(standard_rate_limiter)],
)
async def logout(
    request: RefreshTokenRequest,
    auth_service: AuthServiceDep,
) -> SuccessResponse[dict[str, str]]:
    """Revoke the provided Refresh Token JTI in Redis."""
    await auth_service.logout(request.refresh_token)
    return success_response({"message": "Successfully logged out."})


@router.post(
    "/refresh",
    response_model=SuccessResponse[TokenResponse],
    status_code=status.HTTP_200_OK,
    summary="Exchange refresh token for new access and refresh token pair",
    dependencies=[Depends(standard_rate_limiter)],
)
async def refresh(
    request: RefreshTokenRequest,
    auth_service: AuthServiceDep,
) -> SuccessResponse[TokenResponse]:
    """Perform token rotation by validating refresh token,
    revoking old JTI, and issuing new pair."""
    tokens = await auth_service.refresh(request.refresh_token)
    return success_response(tokens)


@router.get(
    "/profile",
    response_model=SuccessResponse[UserResponse],
    status_code=status.HTTP_200_OK,
    summary="Fetch current authenticated user profile",
    dependencies=[Depends(standard_rate_limiter)],
)
async def get_profile(
    current_user: CurrentActiveUserDep,
) -> SuccessResponse[UserResponse]:
    """Fetch user profile details for the
    currently authenticated Bearer token user."""
    return success_response(UserResponse.model_validate(current_user))


class WatchlistGroupPayload(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=128)
    symbols: list[str] = Field(default_factory=list)


class UserWatchlistsPayload(BaseModel):
    active_id: str = Field(min_length=1, max_length=128)
    groups: list[WatchlistGroupPayload] = Field(default_factory=list)


@router.get(
    "/watchlists",
    response_model=SuccessResponse[UserWatchlistsPayload | None],
    status_code=status.HTTP_200_OK,
    summary="Fetch user watchlists persisted in PostgreSQL",
)
async def get_watchlists(
    current_user: CurrentActiveUserDep,
    db: DbSession,
) -> SuccessResponse[UserWatchlistsPayload | None]:
    row = (
        await db.execute(
            select(UserWatchlist).where(UserWatchlist.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if row is None or not row.groups:
        return success_response(None)
    return success_response(
        UserWatchlistsPayload(
            active_id=row.active_id,
            groups=[WatchlistGroupPayload(**g) for g in row.groups],
        )
    )


@router.put(
    "/watchlists",
    response_model=SuccessResponse[UserWatchlistsPayload],
    status_code=status.HTTP_200_OK,
    summary="Persist user watchlists to PostgreSQL",
)
async def put_watchlists(
    payload: UserWatchlistsPayload,
    current_user: CurrentActiveUserDep,
    db: DbSession,
) -> SuccessResponse[UserWatchlistsPayload]:
    cleaned_groups = [
        {
            "id": g.id.strip(),
            "name": g.name.strip(),
            "symbols": list(dict.fromkeys(s.strip().upper() for s in g.symbols if s.strip())),
        }
        for g in payload.groups
        if g.id.strip() and g.name.strip()
    ]
    row = (
        await db.execute(
            select(UserWatchlist).where(UserWatchlist.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if row is None:
        row = UserWatchlist(
            user_id=current_user.id,
            active_id=payload.active_id,
            groups=cleaned_groups,
        )
        db.add(row)
    else:
        row.active_id = payload.active_id
        row.groups = cleaned_groups
    await db.commit()
    return success_response(
        UserWatchlistsPayload(
            active_id=row.active_id,
            groups=[WatchlistGroupPayload(**g) for g in row.groups],
        )
    )
