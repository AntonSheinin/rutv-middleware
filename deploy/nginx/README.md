# HTTPS deployment with existing HTTP playlists

Use the existing DNS records for `middleware.rutv.co.il` and `playlists.rutv.co.il`.
Keep serving customer devices at their saved HTTP IP or hostname, port, and path.
Both HTTPS hosts use the existing middleware container. Remote MCP keeps its
existing endpoint and probe.

## Preflight

1. Confirm the DNS targets, published IPv4 and IPv6 addresses, listener ownership,
   proxy defaults, and firewall or NAT mappings. Inventory the exact saved HTTP
   playlist URLs and the paths devices request for playlists and local logos.
   Test fresh downloads and playback on representative devices. Record any
   existing admin and Integration API callers on the legacy listener.
2. Confirm the public playlist and logo paths. The supplied allowlist serves a
   single root-level `.m3u8` filename and `/media/logos/`. Add any other confirmed
   customer paths explicitly before restricting the legacy listener. Test Unicode
   filenames with their normal URL encoding. Compare playlist content and inspect
   absolute logo and provider URLs. Provider stream transport is configured on the
   providers. Legacy playlist delivery remains cleartext HTTP and continues to
   use the existing filename-based access model.
3. Save the active image digest, Compose and proxy configuration, access rules,
   and environment settings. Rehearse the handoff and rollback before changing
   the production port. A direct bind handoff can briefly interrupt requests.
   Use a rehearsed upstream or network switch that keeps the external listener in
   place if uninterrupted refresh is required.

## Stage HTTPS

- The supplied configuration assumes a host-based Nginx with `proxy_cookie_flags`
  support (1.19.3 or later). Copy `proxy.inc` and `playlists.inc` to
  `/etc/nginx/rutv/`. Create `admin-allow.inc` and
  `integration-allow.inc` there, using `allow` entries for the verified staff/VPN
  and service caller source networks respectively. Keep `deny all` in the server
  configuration. If another proxy is in front, make the ACLs use a verified
  client source address. Never trust arbitrary client forwarding headers.
- Load `00-rutv-upstream.conf` before `https.conf` in the Nginx HTTP configuration and
  adjust them for the actual topology. During staging, point the upstream at the
  existing application binding. Enable IPv6 listeners if an IPv6 address is
  published. Match the certificate paths to the host's certificate manager. Issue
  certificates for both names and configure automatic renewal and a proxy reload.
  DNS validation can be used without changing legacy HTTP routing.
- Keep `BASE_URL` at its existing value for legacy logo generation. Set
  `LEGACY_PLAYLIST_BASE_URL` to the exact HTTP origin to be shown by default in
  the admin UI, including its port when needed. If unset, the UI uses the browser
  origin as before. When testing the new endpoint, set `HTTPS_PLAYLIST_BASE_URL`
  to `https://playlists.rutv.co.il`. This makes the second URL available to staff
  and rebases local `/media/logos/` links on that HTTPS host only when the links
  resolve under `BASE_URL`. Inventory any other stored legacy absolute logo URLs
  and verify them separately. Hold distribution of HTTPS links until acceptance
  checks pass.
- Set `FORWARDED_ALLOW_IPS` to the verified proxy peer address as seen by Uvicorn.
  With host Nginx and Docker this can be the bridge gateway, so verify it before
  use. The proxy must set the public host and scheme itself. Test HTTPS admin
  login with `SESSION_COOKIE_SECURE=true` before asking staff to switch. Schedule
  activation of that flag with the staff move because HTTP admin login requires
  an insecure cookie. The HTTPS middleware proxy also enforces `Secure`,
  `HttpOnly`, and `SameSite=Lax` on `session_id`, including during rollback.
- Run `nginx -t` before reloading. Verify both certificates and renewal. Check
  that any outer proxy also omits full playlist paths from logs and bypasses
  shared caching. The supplied Nginx format logs status, size, and time only.

## Restrict the legacy listener

Move staff and Integration API callers to `https://middleware.rutv.co.il` first.
If a proxy already owns the legacy listener, apply the public playlist allowlist
on that listener and preserve its bindings. If Docker owns it, use
`legacy-http.conf` for the proxy handoff. Match its address, port, and default
host behavior to the verified legacy listener. Set `MIDDLEWARE_HTTP_BIND` on the
server to a distinct loopback binding such as `127.0.0.1:18080` and use the same
upstream in Nginx. Ensure only the intended endpoint is reachable externally.

The deploy workflow waits for the middleware container's own `/health` check on
port `8080`. It does not depend on the public listener or its allowlist. Keep the
MCP readiness probe unchanged. Use the normal workflow for application deployment
and keep the tested Nginx configuration under the host's configuration management.

## Acceptance and rollback

- From an external network, force a fresh download using the exact URL already
  saved on an existing device. Confirm the playlist body, logo loading, and
  playback. Repeat from the new HTTPS hostname, including an encoded filename.
  Repeat these checks after a normal deployment and after restricting the legacy
  routes. Keep the old public IP and port available for existing devices.
- Verify both public playlist endpoints reject the UI, API, docs, and MCP.
  Confirm HTTPS admin login, logout, the `Secure` session cookie, the default
  legacy link, and Integration API access from their intended networks. Confirm
  the restricted hostname also rejects clients outside the permitted networks.
- Use **Download Playlist** in the HTTPS admin UI and confirm the attachment
  comes from the authenticated endpoint. Confirm the customer link still shows
  the legacy HTTP URL. Upload a valid logo near the app's 2 MiB limit. Verify the
  channel list and edit previews load a stored local HTTP logo from the admin
  origin while the stored URL and legacy playlist stay intact. Verify a slow,
  multi-page provider sync and a catalog write affecting multiple accounts can
  finish through the admin proxy. The example allows five minutes for the admin
  upstream response. Check that this covers production workloads before cutover.
- Rehearse restoring a known-good listener configuration that keeps the same
  public IP, port, and both HTTPS hosts, with the access rules and playlist
  `no-store` header intact. Check the edge cache header and TLS response headers
  on the playlist route.
- For an application rollback, retain the current proxy and Compose configuration
  and apply [the rollback Compose override](../compose.rollback.yml) from the
  deployment directory. Copy the override to `deploy/compose.rollback.yml`
  relative to that directory during preflight. Replace the
  placeholder below with the recorded image reference and keep the override
  active for any subsequent service recreation until resuming normal deployment.

  ```sh
  sudo env RUTV_ROLLBACK_IMAGE='<registry>/<image>@sha256:<digest>' \
    docker compose -f docker-compose.yml -f deploy/compose.rollback.yml \
    up -d --wait --no-deps --no-build --force-recreate rutv-middleware
  ```

  The override imports the app before Uvicorn disables request logging, including
  for older images that configure the access logger at import time. Nginx sets
  `Cache-Control: private, no-store` on both public playlist routes, including
  when an older app image omits it. After rollback, verify both playlist URLs,
  their cache headers, the access rules, and the admin login and logout cookie
  flags. Verify that a synthetic playlist request leaves no full path in
  application logs. If the previous UI copies links from
  its own hostname, issue links from the recorded legacy origin until the UI
  change is restored.
