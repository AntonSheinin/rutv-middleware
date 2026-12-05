import type { ChannelLookup, ChannelResponse, ResolvedChannel, StreamSource } from "../api/types";

type ChannelIdentity = Pick<ChannelLookup, "source" | "stream_name" | "display_name" | "tvg_name">;
type ChannelLike = ChannelIdentity | Pick<ChannelResponse, "source" | "stream_name" | "display_name" | "tvg_name"> | Pick<ResolvedChannel, "source" | "stream_name" | "display_name" | "tvg_name">;

export function formatStreamSource(source: StreamSource): string {
  return source === "flussonic" ? "Flussonic" : "Nimble";
}

export function formatChannelPrimary(channel: ChannelLike): string {
  return channel.display_name || channel.tvg_name || channel.stream_name;
}

export function formatChannelSecondary(channel: ChannelLike): string {
  return `${formatStreamSource(channel.source)} • ${channel.stream_name}`;
}

export function formatChannelOptionLabel(channel: ChannelLike): string {
  return `${formatChannelPrimary(channel)} [${formatStreamSource(channel.source)}]`;
}

export function channelLogoSrc(value: string): string {
  if (!/^http:\/\//i.test(value.trim())) return value;

  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return value;
  }

  if (!url.pathname.startsWith("/media/logos/") || url.username || url.password) return value;

  const localBases = document.querySelectorAll<HTMLMetaElement>(
    'meta[name="local-logo-base-url"], meta[name="legacy-playlist-base-url"]',
  );
  for (const { content } of localBases) {
    try {
      if (new URL(content).origin === url.origin) {
        return `${url.pathname}${url.search}${url.hash}`;
      }
    } catch {
      continue;
    }
  }
  return value;
}
