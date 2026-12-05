from html import escape
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, PlainTextResponse

from app.dependencies import AppSettings, DBSession
from app.services.playlist_service import PlaylistService

router = APIRouter()

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
SPA_HTML_HEADERS = {"Cache-Control": "no-store"}


@router.get("/{playlist_name}.m3u8", response_class=PlainTextResponse)
async def public_playlist(
    playlist_name: str, request: Request, db: DBSession, settings: AppSettings
) -> PlainTextResponse:
    """Serve a public playlist by filename."""
    https_origin = settings.https_playlist_base_url
    logo_base_url = None
    if https_origin and request.url.scheme == "https" and request.url.hostname == https_origin.host:
        logo_base_url = str(https_origin).rstrip("/")
    playlist = await PlaylistService(db).generate(playlist_name=playlist_name, logo_base_url=logo_base_url)
    return PlainTextResponse(
        content=playlist.content,
        media_type="audio/x-mpegurl",
        headers={"Content-Disposition": playlist.content_disposition, "Cache-Control": "private, no-store"},
    )


@router.get("/{full_path:path}", response_class=HTMLResponse)
async def spa_fallback(full_path: str, settings: AppSettings) -> HTMLResponse:
    """Serve React SPA for all non-API, non-static routes."""
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        return HTMLResponse(
            content="<h1>Frontend not built</h1><p>Run <code>npm run build</code> in the frontend/ directory.</p>",
            status_code=503,
            headers=SPA_HTML_HEADERS,
        )
    html = index_path.read_text(encoding="utf-8")
    for name, origin in (
        ("legacy-playlist-base-url", settings.legacy_playlist_base_url),
        ("https-playlist-base-url", settings.https_playlist_base_url),
        ("local-logo-base-url", settings.local_logo_origin),
    ):
        if origin:
            base_url = escape(str(origin).rstrip("/"), quote=True)
            html = html.replace(f'<meta name="{name}" content=""', f'<meta name="{name}" content="{base_url}"', 1)
    return HTMLResponse(content=html, headers=SPA_HTML_HEADERS)
