from urllib.parse import urljoin, urlsplit

from app.clients.stream_provider import get_stream_provider
from app.config import get_settings
from app.models import Channel, User


class PlaylistGenerator:
    """Service for generating M3U8 playlists."""

    def generate(
        self,
        user: User,
        channels: list[Channel],
        *,
        require_absolute_urls: bool = False,
        logo_base_url: str | None = None,
    ) -> str:
        """
        Generate M3U8 playlist content for a user.

        Format:
        #EXTM3U
        #EXTINF:-1 tvg-name="NAME" tvg-id="ID" catchup-days="N" group-title="GROUP" tvg-logo="LOGO",DISPLAY_NAME
        http://BASE_URL/STREAM_NAME/video.m3u8?token=USER_TOKEN
        """
        lines = ["#EXTM3U"]

        settings = get_settings()
        legacy_logo_base_url = settings.base_url.rstrip("/")

        for channel in channels:
            # Build EXTINF attributes
            attrs = []

            # tvg-name (EPG name)
            tvg_name = channel.tvg_name or channel.display_name or channel.stream_name
            attrs.append(f'tvg-name="{self._escape(tvg_name)}"')

            # tvg-id (EPG ID)
            if channel.tvg_id:
                attrs.append(f'tvg-id="{self._escape(channel.tvg_id)}"')

            # catchup-days (DVR)
            if channel.catchup_days:
                attrs.append(f'catchup-days="{channel.catchup_days}"')

            # group-title (comma-delimited groups by sort_order/name)
            if channel.groups:
                ordered_groups = sorted(
                    (grp for grp in channel.groups if grp.name),
                    key=lambda grp: (grp.sort_order, grp.name.lower()),
                )
                if ordered_groups:
                    group_title = ",".join(self._escape(grp.name) for grp in ordered_groups)
                    attrs.append(f'group-title="{group_title}"')

            # tvg-logo (base64 or URL)
            if channel.tvg_logo:
                logo_url = self._build_logo_url(channel.tvg_logo, legacy_logo_base_url)
                if logo_base_url and logo_url.startswith(f"{legacy_logo_base_url}/media/logos/"):
                    logo_url = f"{logo_base_url}{logo_url[len(legacy_logo_base_url):]}"
                if logo_url:
                    if require_absolute_urls and not logo_url.lower().startswith("data:"):
                        self._validate_http_url(logo_url)
                    attrs.append(f'tvg-logo="{logo_url}"')

            # Display name for the channel
            display_name = channel.display_name or channel.tvg_name or channel.stream_name

            # Build EXTINF line
            extinf = f'#EXTINF:-1 {" ".join(attrs)},{display_name}'
            if require_absolute_urls and ("\n" in extinf or "\r" in extinf):
                raise ValueError("Invalid line break in playlist metadata")
            lines.append(extinf)

            provider = get_stream_provider(channel.source)
            stream_url = provider.build_stream_url(channel.stream_name, user.token)
            if require_absolute_urls:
                self._validate_http_url(stream_url)
            lines.append(stream_url)

        return "\n".join(lines) + "\n"

    @staticmethod
    def _validate_http_url(url: str) -> None:
        parsed = urlsplit(url)
        port = parsed.port
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or port == 0
            or "\n" in url
            or "\r" in url
        ):
            raise ValueError("Invalid HTTP(S) playlist URL")

    def _escape(self, value: str) -> str:
        """Escape special characters in attribute values."""
        return value.replace('"', '\\"')

    def _build_logo_url(self, logo: str, base_url: str) -> str:
        """Ensure tvg-logo is a fully-qualified URL when possible."""
        cleaned = logo.strip()
        if not cleaned:
            return ""
        lowered = cleaned.lower()
        if lowered.startswith(("http://", "https://", "data:")):
            return cleaned
        if not base_url:
            return cleaned
        if cleaned.startswith("//"):
            return urljoin(base_url, cleaned)
        if cleaned.startswith("/"):
            return f"{base_url}{cleaned}"
        return f"{base_url}/{cleaned}"
