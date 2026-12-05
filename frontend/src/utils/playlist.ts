export function buildPlaylistUrls(playlistName: string) {
  const filename = `${encodeURIComponent(playlistName)}.m3u8`;
  const legacyOrigin = document.querySelector<HTMLMetaElement>('meta[name="legacy-playlist-base-url"]')?.content;
  const httpsOrigin = document.querySelector<HTMLMetaElement>('meta[name="https-playlist-base-url"]')?.content;

  return {
    legacyUrl: `${legacyOrigin || window.location.origin}/${filename}`,
    httpsUrl: httpsOrigin ? `${httpsOrigin}/${filename}` : undefined,
  };
}
