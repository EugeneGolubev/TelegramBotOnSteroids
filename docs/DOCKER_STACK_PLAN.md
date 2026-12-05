# Docker Stack Plan

## Recommendation

Use one Docker Compose project with several containers.

This gives the user one operational unit while preserving clean boundaries between services. Each service can be updated, restarted, logged, and replaced independently.

## Services

### telegram-bot

Purpose:

- Run the custom Python Telegram bot.
- Talk to qBittorrent API.
- Talk to Prowlarr's search API.

Networking:

- Normal Compose network.
- Does not need to run behind VPN by default.

Persistence:

- Optional bot data under `data/bot/`.
- Reads settings from root `.env`.
- Uses the downloads bind mount as read/write so `/mediafiles` can browse and remove entries under the configured category paths.

### vpn

Purpose:

- Provide VPN network namespace for torrent traffic.

Networking:

- Owns the qBittorrent network path.
- Exposes qBittorrent Web UI ports if qBittorrent uses `network_mode: service:vpn`.

Persistence:

- VPN config under `data/vpn/` if required by the selected image/provider.

Selected initial image:

- `qmcgaw/gluetun:latest`
- This keeps the stack provider/protocol-flexible while the real VPN provider is still an environment-specific choice.
- Fill Gluetun-compatible values in `.env`, such as `VPN_PROVIDER`, `VPN_TYPE`, `VPN_USERNAME`, `VPN_PASSWORD`, or WireGuard keys.
- For Proton VPN, prefer WireGuard for speed. `VPN_USERNAME` and `VPN_PASSWORD` are OpenVPN credentials; WireGuard uses the `PrivateKey` and `Address` values from a Proton manual WireGuard config.
- If Proton NAT-PMP port forwarding is enabled in the WireGuard config, set `VPN_PORT_FORWARDING=on` and `VPN_PORT_FORWARDING_PROVIDER=protonvpn`. Gluetun writes the assigned port to `VPN_PORT_FORWARDING_STATUS_FILE`; UP and DOWN commands synchronize qBittorrent's listening port and tunnel binding across reconnects.

### qbittorrent

Purpose:

- Download torrents.
- Provide API used by the bot.

Networking:

- Route through VPN with `network_mode: service:vpn`.
- Publish qBittorrent Web UI through the VPN service.
- Do not publish a fixed peer port on the Docker host when Proton assigns the incoming port dynamically.

Persistence:

- Config under `data/qbittorrent/`.
- Downloads mounted from `DOWNLOADS_HOST_PATH` to `/downloads`.
- Category save paths keep media separated, for example `/downloads/Movie`, `/downloads/TV`, and `/downloads/Others`.

Operations:

- In qBittorrent Web UI, set `Options > Downloads > Saving Management > Default Torrent Management Mode` to `Automatic`.
- Set `When Torrent Category changed` to `Relocate torrent`.
- Set `When Category Save Path changed` to `Relocate torrent`.
- Keep `Default Save Path` as `/downloads`.
- If using manual torrent management, enable `Use Category paths in Manual Mode`.
- If using automatic VPN port forwarding sync, allow qBittorrent Web UI access from localhost so Gluetun can call the qBittorrent API from the shared network namespace.
- Bind both the `tun0` interface and its WireGuard address (normally `10.2.0.2`) when synchronizing the port, then verify that TCP and UDP sockets are actually open on the forwarded port.
- qBittorrent completion hooks can run `bash /scripts/run_post_download.sh "%N" "%I"`.
- The hook deletes completed torrent entries with `deleteFiles=false`, so downloaded files remain in their category folders.

Selected initial image:

- `lscr.io/linuxserver/qbittorrent:latest`

### prowlarr

Purpose:

- Preferred long-term indexer manager.
- Provides the JSON search API used by the bot with `PROWLARR_API_KEY`.

Networking:

- Normal Compose network.
- Can be routed through VPN later if a real indexer need appears.

Persistence:

- Config under `data/prowlarr/`.

Selected initial image:

- `lscr.io/linuxserver/prowlarr:latest`

### flaresolverr

Purpose:

- Optional browser-based proxy for Prowlarr indexers that return a Cloudflare challenge, such as RuTracker.

Networking:

- Normal Compose network, reachable only as `http://flaresolverr:8191` from other services.
- No host port mapping. Do not expose this service to the internet.
- Prowlarr uses it only for indexers that share the proxy's tag.

Operations:

- Start it only when needed with the `cloudflare` Compose profile.
- In Prowlarr, create a FlareSolverr indexer proxy pointing to `http://flaresolverr:8191`, assign it a tag, and assign the same tag to the affected indexer.
- Browser-based challenge solving can require substantial memory and cannot handle interactive CAPTCHAs.

Selected initial image:

- `ghcr.io/flaresolverr/flaresolverr:latest`

### watchtower

Purpose:

- Container update automation or notifications.

Networking:

- Normal Docker access.

Security note:

- Requires Docker socket access, so it should be configured deliberately.
- Consider notification-only mode before enabling automatic updates.

Selected initial image:

- `nickfedor/watchtower:latest` (label-filtered automatic updates)

## Compose Profiles

Recommended profiles:

- default: `telegram-bot`, `vpn`, `qbittorrent`, `prowlarr`
- `cloudflare`: adds `flaresolverr`
- `updates`: adds `watchtower`

Current Compose state:

- `docker-compose.yml` implements these profiles.
- qBittorrent uses `network_mode: service:vpn`.
- qBittorrent Web UI is published on the `vpn` service because qBittorrent shares that network namespace. Proton's dynamic torrent port is handled inside the tunnel and is not published as a fixed Docker host port.
- VPN `.env` changes require container recreation, not image rebuilds. Use `docker compose up -d --force-recreate vpn qbittorrent`, then inspect VPN logs for `[wireguard]` or `[openvpn]`.

## Network Model

Preferred model:

```text
telegram-bot -> qbittorrent API through vpn service published port
telegram-bot -> prowlarr API on Compose network
qbittorrent -> internet through vpn
prowlarr -> internet directly unless routed later
prowlarr -> flaresolverr on Compose network for tagged Cloudflare-protected indexers
flaresolverr -> internet directly
```

This avoids forcing all services through VPN and keeps the torrent traffic protected.

## Data Model

Suggested local folders:

```text
data/
  bot/
  vpn/
  qbittorrent/
  prowlarr/
downloads/
  Movie/
  TV/
  Others/
```

These folders should be ignored by git. A host migration should preserve `.env`, `data/`, and the host directory named by `DOWNLOADS_HOST_PATH`.

Examples:

```env
# Windows
DOWNLOADS_HOST_PATH=D:/Downloads
QB_CATEGORY_MOVIE_PATH=/downloads/Movies

# Raspberry Pi with host-installed Plex
DOWNLOADS_HOST_PATH=/var/lib/plexmediaserver/Library/plex_media
QB_CATEGORY_MOVIE_PATH=/downloads/Movie
QB_CATEGORY_TV_PATH=/downloads/TV
QB_CATEGORY_OTHERS_PATH=/downloads/Others
```

## Open Decisions

- VPN provider and protocol values for Gluetun.
- Whether Watchtower should auto-update or only notify.
- Whether Plex remains host-installed or becomes part of the Compose stack later.
