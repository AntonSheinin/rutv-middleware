from datetime import datetime
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import PlainTextResponse

from app.clients.auth_service import AuthServiceClient
from app.dependencies import CurrentAdminId, DBSession
from app.models import UserStatus
from app.schemas import (
    MessageResponse,
    PaginatedData,
    PaginatedResponse,
    PlaylistPreview,
    ResolvedChannel,
    AccessLogEntry,
    SessionEntry,
    SuccessResponse,
    UserCreate,
    UserListItem,
    UserResponse,
    UserSaveResponse,
    UserUpdate,
)
from app.services.account_service import AccountService
from app.services.portal_sync import PortalSyncService
from app.services.playlist_service import PlaylistService
from app.services.user_service import UserService
from app.utils.log_mapping import (
    ACCESS_LOG_SORT_FIELDS,
    SESSION_LOG_SORT_FIELDS,
    map_access_log_entry,
    map_session_log_entry,
    normalize_datetime,
    normalize_sort_dir,
    parse_datetime,
    sort_items,
)
from app.utils.pagination import PaginationParams

router = APIRouter()


@router.get("", response_model=PaginatedResponse[UserListItem])
async def list_users(
    _admin_id: CurrentAdminId,
    db: DBSession,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    search: str | None = None,
    status: UserStatus | None = None,
    tariff_id: int | None = None,
    sort_by: str = "name",
    sort_dir: str = "asc",
) -> PaginatedResponse[UserListItem]:
    """List users with pagination and filters."""
    service = UserService(db)
    pagination = PaginationParams(page=page, per_page=per_page)

    result = await service.get_paginated(
        pagination=pagination,
        search=search,
        status=status,
        tariff_id=tariff_id,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )

    return PaginatedResponse(
        data=PaginatedData(
            items=[UserListItem.model_validate(user) for user in result.items],
            total=result.total,
            page=result.page,
            per_page=result.per_page,
            pages=result.pages,
        )
    )


@router.get("/{user_id}", response_model=SuccessResponse[UserResponse])
async def get_user(
    user_id: int,
    _admin_id: CurrentAdminId,
    db: DBSession,
) -> SuccessResponse[UserResponse]:
    """Get a single user by ID."""
    service = UserService(db)
    user = await service.get_by_id(user_id)
    return SuccessResponse(data=UserResponse.model_validate(user))


@router.post("", response_model=SuccessResponse[UserSaveResponse])
async def create_user(
    data: UserCreate,
    _admin_id: CurrentAdminId,
    db: DBSession,
) -> SuccessResponse[UserSaveResponse]:
    return SuccessResponse(data=await AccountService(db).create(data))


@router.patch("/{user_id}", response_model=SuccessResponse[UserSaveResponse])
async def update_user(
    user_id: int,
    data: UserUpdate,
    _admin_id: CurrentAdminId,
    db: DBSession,
) -> SuccessResponse[UserSaveResponse]:
    return SuccessResponse(data=await AccountService(db).update(user_id, data))


@router.delete("/{user_id}", response_model=MessageResponse)
async def delete_user(
    user_id: int,
    _admin_id: CurrentAdminId,
    db: DBSession,
) -> MessageResponse:
    await AccountService(db).delete(user_id)
    return MessageResponse(message="User deleted successfully")


@router.post("/{user_id}/regenerate-token", response_model=SuccessResponse[UserSaveResponse])
async def regenerate_token(
    user_id: int,
    _admin_id: CurrentAdminId,
    db: DBSession,
) -> SuccessResponse[UserSaveResponse]:
    return SuccessResponse(data=await AccountService(db).regenerate_token(user_id))


@router.post("/{user_id}/sync-auth", response_model=SuccessResponse[UserResponse])
async def sync_auth(
    user_id: int,
    _admin_id: CurrentAdminId,
    db: DBSession,
) -> SuccessResponse[UserResponse]:
    user = await AccountService(db).retry_auth(user_id)
    return SuccessResponse(data=UserResponse.model_validate(user))


@router.post("/{user_id}/sync-portal", response_model=SuccessResponse[UserResponse])
async def sync_portal(
    user_id: int,
    _admin_id: CurrentAdminId,
    db: DBSession,
) -> SuccessResponse[UserResponse]:
    user = await PortalSyncService(db).sync(user_id)
    return SuccessResponse(data=UserResponse.model_validate(user))


@router.get("/{user_id}/resolved-channels", response_model=SuccessResponse[list[ResolvedChannel]])
async def get_resolved_channels(
    user_id: int,
    _admin_id: CurrentAdminId,
    db: DBSession,
) -> SuccessResponse[list[ResolvedChannel]]:
    """Get resolved channel list for a user."""
    service = UserService(db)
    channels = await service.resolve_channels(user_id)

    result = [
        ResolvedChannel(
            id=ch.id,
            source=ch.source,
            stream_name=ch.stream_name,
            display_name=ch.display_name,
            tvg_name=ch.tvg_name,
            group_names=[g.name for g in sorted(ch.groups, key=lambda grp: (grp.sort_order, grp.name))],
        )
        for ch in channels
    ]

    return SuccessResponse(data=result)


@router.get("/{user_id}/playlist")
async def download_playlist(
    user_id: int,
    _admin_id: CurrentAdminId,
    db: DBSession,
) -> PlainTextResponse:
    """Download M3U playlist file for a user."""
    playlist = await PlaylistService(db).generate(user_id=user_id)
    return PlainTextResponse(
        content=playlist.content,
        media_type="audio/x-mpegurl",
        headers={"Content-Disposition": playlist.content_disposition, "Cache-Control": "private, no-store"},
    )


@router.get("/{user_id}/playlist/preview", response_model=SuccessResponse[PlaylistPreview])
async def preview_playlist(
    user_id: int,
    _admin_id: CurrentAdminId,
    db: DBSession,
) -> SuccessResponse[PlaylistPreview]:
    """Preview playlist content for a user."""
    playlist = await PlaylistService(db).generate(user_id=user_id)
    return SuccessResponse(
        data=PlaylistPreview(
            filename=playlist.filename,
            content=playlist.content,
            channel_count=playlist.channel_count,
        )
    )


@router.get("/{user_id}/sessions", response_model=SuccessResponse[PaginatedData[SessionEntry]])
async def get_user_sessions(
    user_id: int,
    _admin_id: CurrentAdminId,
    db: DBSession,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=1000),
    sort_by: str = "started_at",
    sort_dir: str = "desc",
    from_date: datetime | None = Query(None),
    to_date: datetime | None = Query(None),
) -> SuccessResponse[PaginatedData[SessionEntry]]:
    """Get active sessions (live state) for a user from Auth Service."""
    user_service = UserService(db)
    user = await user_service.get_by_id(user_id)

    sort_dir = normalize_sort_dir(sort_dir)
    if sort_by not in SESSION_LOG_SORT_FIELDS:
        sort_by = "started_at"

    async with AuthServiceClient() as auth_client:
        sessions = await auth_client.get_user_sessions(
            user_id=str(user.id),
            skip=0,
            limit=1000,
        )

    from_dt = normalize_datetime(from_date)
    to_dt = normalize_datetime(to_date)
    filtered_sessions: list[dict[str, Any]] = []
    for session in sessions:
        started_at = session.get("started_at")
        if isinstance(started_at, str):
            started_dt = normalize_datetime(parse_datetime(started_at))
        elif isinstance(started_at, datetime):
            started_dt = normalize_datetime(started_at)
        else:
            started_dt = None

        if from_dt and started_dt and started_dt < from_dt:
            continue
        if to_dt and started_dt and started_dt > to_dt:
            continue
        filtered_sessions.append(session)

    items = [map_session_log_entry(session) for session in filtered_sessions]
    if sort_by != "started_at" or sort_dir != "desc":
        items = sort_items(items, sort_by, sort_dir, {"started_at", "ended_at"})

    total = len(items)
    pages = 0 if total == 0 else (total + per_page - 1) // per_page
    start = (page - 1) * per_page
    end = start + per_page
    items = items[start:end]

    return SuccessResponse(
        data=PaginatedData(
            items=[SessionEntry(**item) for item in items],
            total=total,
            page=page,
            per_page=per_page,
            pages=pages,
        )
    )


@router.get("/{user_id}/access-logs", response_model=SuccessResponse[PaginatedData[AccessLogEntry]])
async def get_user_access_logs(
    user_id: int,
    _admin_id: CurrentAdminId,
    db: DBSession,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=1000),
    sort_by: str = "accessed_at",
    sort_dir: str = "desc",
    from_date: datetime | None = Query(None),
    to_date: datetime | None = Query(None),
) -> SuccessResponse[PaginatedData[AccessLogEntry]]:
    """Get access log entries (immutable audit trail) for a user from Auth Service."""
    user_service = UserService(db)
    user = await user_service.get_by_id(user_id)

    sort_dir = normalize_sort_dir(sort_dir)
    if sort_by not in ACCESS_LOG_SORT_FIELDS:
        sort_by = "accessed_at"

    skip = (page - 1) * per_page
    async with AuthServiceClient() as auth_client:
        logs = await auth_client.get_access_logs(
            user_id=str(user.id),
            start_time=from_date,
            end_time=to_date,
            skip=skip,
            limit=per_page + 1,
        )

    has_more = len(logs) > per_page
    logs = logs[:per_page]

    items = [map_access_log_entry(log) for log in logs]
    if sort_by != "accessed_at" or sort_dir != "desc":
        items = sort_items(items, sort_by, sort_dir, {"accessed_at"})

    total = skip + len(items) + (1 if has_more else 0)
    pages = 0 if total == 0 else (page + 1 if has_more else page)

    return SuccessResponse(
        data=PaginatedData(
            items=[AccessLogEntry(**item) for item in items],
            total=total,
            page=page,
            per_page=per_page,
            pages=pages,
        )
    )
