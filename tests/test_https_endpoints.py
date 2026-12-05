import httpx
import pytest

from app.config import Settings, get_settings
from app.main import app
from app.models import Channel, StreamSource
from app.services.admin_auth import AdminAuthService
from app.services.user_service import UserService
from test_integrations_api import _client_with_db


@pytest.mark.asyncio
async def test_https_playlist_rebases_only_local_logos_and_preserves_legacy_playlist(db_session, monkeypatch):
    settings = Settings(base_url="http://192.0.2.1:8080", https_playlist_base_url="https://playlists.rutv.co.il")
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: settings)
    monkeypatch.setattr("app.services.playlist_generator.get_settings", lambda: settings)
    user = await UserService(db_session).create("First", "Last", "1")
    user.channels = [
        Channel(source=StreamSource.FLUSSONIC, stream_name="news", tvg_logo="/media/logos/news.png"),
        Channel(source=StreamSource.FLUSSONIC, stream_name="sports", tvg_logo="https://cdn.example/sports.png"),
    ]
    await db_session.commit()
    path = f"/{user.playlist_name}.m3u8"

    async with _client_with_db(db_session) as client:
        legacy = await client.get(f"http://192.0.2.1:8080{path}")
        https = await client.get(f"https://playlists.rutv.co.il{path}")
        other_host = await client.get(f"https://middleware.rutv.co.il{path}")

    assert legacy.status_code == https.status_code == other_host.status_code == 200
    assert legacy.headers["cache-control"] == https.headers["cache-control"] == "private, no-store"
    legacy_logo = 'tvg-logo="http://192.0.2.1:8080/media/logos/news.png"'
    assert legacy_logo in legacy.text
    assert 'tvg-logo="https://cdn.example/sports.png"' in legacy.text
    assert https.text == legacy.text.replace(legacy_logo, 'tvg-logo="https://playlists.rutv.co.il/media/logos/news.png"')
    assert other_host.text == legacy.text


@pytest.mark.asyncio
async def test_admin_page_supplies_playlist_and_local_logo_origins(tmp_path, monkeypatch):
    settings = Settings(
        base_url="http://preview-user:preview-password@legacy-logos.example:8080/media?test=value",
        legacy_playlist_base_url="http://192.0.2.1:8080",
        https_playlist_base_url="https://playlists.rutv.co.il",
    )
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: settings)
    monkeypatch.setattr("app.routes.pages.FRONTEND_DIR", tmp_path)
    (tmp_path / "index.html").write_text(
        '<meta name="legacy-playlist-base-url" content="" />'
        '<meta name="https-playlist-base-url" content="" />'
        '<meta name="local-logo-base-url" content="" />',
        encoding="utf-8",
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://middleware.rutv.co.il") as client:
        response = await client.get("/users/1")

    assert response.status_code == 200
    assert 'name="legacy-playlist-base-url" content="http://192.0.2.1:8080"' in response.text
    assert 'name="https-playlist-base-url" content="https://playlists.rutv.co.il"' in response.text
    assert 'name="local-logo-base-url" content="http://legacy-logos.example:8080"' in response.text
    assert "preview-password" not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("secure_cookie", [True, False])
async def test_login_and_logout_share_session_cookie_security(db_session, monkeypatch, secure_cookie):
    settings = Settings(session_cookie_secure=secure_cookie)
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: settings)
    await AdminAuthService(db_session).create_admin("admin", "test-password")

    async with _client_with_db(db_session) as client:
        login = await client.post(
            "https://testserver/api/v1/auth/login", json={"username": "admin", "password": "test-password"}
        )
        logout = await client.post("https://testserver/api/v1/auth/logout")

    assert login.status_code == logout.status_code == 200
    for response in (login, logout):
        cookie = response.headers["set-cookie"]
        assert cookie.startswith("session_id=")
        assert ("; Secure" in cookie) is secure_cookie
        assert "HttpOnly" in cookie
    assert "Max-Age=0" in logout.headers["set-cookie"]
