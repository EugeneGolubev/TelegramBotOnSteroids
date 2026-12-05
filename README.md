# TelegramBotOnSteroids

TelegramBotOnSteroids is being migrated from a Raspberry Pi hosted Telegram torrent bot into a portable Docker Compose stack.

The old bot has been migrated toward a Prowlarr-backed Docker Compose stack so the whole setup can move between a Raspberry Pi 5, other Linux hosts, and Windows with Docker Desktop.

## Target Stack

- `telegram-bot`: custom Python Telegram bot.
- `vpn`: VPN network gateway.
- `qbittorrent`: torrent client routed through the VPN service.
- `prowlarr`: indexer manager used by the bot.
- `flaresolverr`: optional internal proxy for selected Cloudflare-protected Prowlarr indexers.
- `watchtower`: optional container update helper.

## Current State

This repository contains the bot, its Docker Compose stack, configuration template, and operational documentation.

Start here:

- `docs/PROJECT_OVERVIEW.md`
- `docs/PROJECT_PLAN.md`
- `docs/DOCKER_STACK_PLAN.md`
- `docs/CONFIGURATION_PLAN.md`
- `.env.example`

## Configuration Direction

The bot now loads one root `.env` file for secrets and host-specific settings. Runtime environment variables take precedence over values in `.env`, which keeps Docker Compose and local development using the same configuration model.

Use `.env.example` as the template:

```bash
cp .env.example .env
```

Do not commit real `.env` files.

At startup, the bot validates required Telegram, qBittorrent, and Prowlarr settings by key name only. It does not print secret values.

## Legacy Local Development

Until the Docker migration is implemented, the old bot can still be run in Python:

```bash
python3 -m venv mybotenv
source mybotenv/bin/activate
pip install -r requirements.txt
python -m bot.main
```

On Windows PowerShell:

```powershell
py -m venv mybotenv
.\mybotenv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m bot.main
```

## Tests

```bash
./run_all_tests.sh
# or
PYTHONPATH=. pytest --cov=bot --cov-report=term --cov-report=html tests/
```

On Windows, run tests through the local virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pytest tests
```

If that interpreter fails before pytest starts with `ModuleNotFoundError: No module named 'encodings'`, recreate the virtual environment from a working Python installation:

```powershell
Remove-Item -Recurse -Force .venv
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest tests
```

If the `py` launcher is unavailable, use the full path to a working `python.exe` instead. If that base interpreter also cannot import `encodings`, repair or reinstall Python before recreating `.venv`.

Shell hook execution tests are skipped on Windows because `.sh` files are not directly executable there; static hook checks still run.

## Current Migration Status

Phase 1 configuration cleanup is complete for the current bot and helper scripts: Python config loading and post-download scripts now prefer the root `.env` file, with narrow compatibility fallbacks for old environment-file locations.

Phase 2 and Phase 3 Docker scaffolding now exists:

- `Dockerfile` builds the Telegram bot image.
- `docker-compose.yml` defines `telegram-bot`, `vpn`, `qbittorrent`, and `prowlarr` as the default stack.
- qBittorrent uses `network_mode: service:vpn`, so its Web UI is published through the `vpn` service.
- FlareSolverr is available through the `cloudflare` profile and is not exposed on the host.
- `watchtower` is available through the `updates` profile.

## Docker Compose Usage

Create a real `.env` from the template and fill in Telegram, qBittorrent, indexer, and VPN values:

```bash
cp .env.example .env
```

Start the default stack:

```bash
docker compose up -d
```

Start with Watchtower:

```bash
docker compose --profile updates up -d
```

Watchtower automatically updates only containers bearing the
`com.centurylinklabs.watchtower.enable=true` label: Prowlarr, optional
FlareSolverr and Jackett, and Watchtower itself. Other containers, including
future services without that label, are excluded. Updates can restart the
selected services without prior testing. The locally built bot is not
automatically updated; update VPN and qBittorrent together through Compose
because qBittorrent shares the VPN container's network namespace.

After adding labels to existing services, recreate those services with Compose
for the labels to take effect. Recreating only Watchtower leaves existing
containers unlabelled until their next recreation. For example, to apply the
Prowlarr label, run `docker compose up -d --no-deps prowlarr` (this restarts
Prowlarr). Apply the same approach to optional services when enabled.

To check the running image, state, and recent logs:

```bash
docker inspect watchtower --format 'Image: {{.Config.Image}}; state: {{.State.Status}}'
docker logs --tail 20 watchtower
```

The image should be `nickfedor/watchtower:latest` and the state `running`.
On 2026-12-05, the Raspberry Pi deployment was verified running Watchtower
1.24.3 with Docker API v1.54 after the old image failed with an API version
error. Prowlarr was recreated to apply its update label. The first scheduled
update check had not yet run at the time of verification.

Start the optional Cloudflare helper for Prowlarr:

```bash
docker compose --profile cloudflare up -d
```

Then open Prowlarr and create an **Indexer Proxy** under **Settings > Indexers > Indexer Proxies**. Choose **FlareSolverr**, set its URL to `http://flaresolverr:8191`, and give it a tag such as `cloudflare`. Add that same tag to only the indexers that need it, such as RuTracker. The helper has no host port mapping and must not be exposed to the internet. It is a browser-based proxy, so it can use significant memory while solving a challenge and may not work when an indexer requires an interactive CAPTCHA.

The qBittorrent Web UI is exposed on `QB_WEBUI_PORT` through the `vpn` service. Persistent service data is stored under `data/`. Downloads are mounted from `DOWNLOADS_HOST_PATH` on the host into `DOWNLOADS_PATH` inside the containers; by default this is `./downloads` on the host and `/downloads` in containers. The downloads mount is intentionally read/write for both qBittorrent and the Telegram bot's media-management command. Both `data/` and the default `downloads/` folder are ignored by git.

When changing VPN settings in `.env`, recreate the affected containers so Docker Compose injects the new environment:

```bash
docker compose up -d --force-recreate vpn qbittorrent
docker compose logs --tail=120 vpn | grep -Ei 'wireguard|openvpn|proton|port forwarding'
```

Rebuilding is not needed for `.env` changes. Use `docker compose up -d --build` only after changing the `Dockerfile`, Python dependencies, or bot code that should be baked into the image.

## Proton VPN Notes

For Proton VPN, OpenVPN works but WireGuard is usually the faster option, especially on Raspberry Pi hardware. Generate a Proton manual WireGuard config with **NAT-PMP (Port Forwarding)** enabled if you want better torrent peer connectivity. Map the generated config into `.env` like this:

```env
VPN_PROVIDER=protonvpn
VPN_TYPE=wireguard
VPN_WIREGUARD_PRIVATE_KEY=<Interface PrivateKey>
VPN_WIREGUARD_ADDRESSES=<Interface Address, for example 10.2.0.2/32>
VPN_PORT_FORWARDING=on
VPN_PORT_FORWARDING_PROVIDER=protonvpn
VPN_PORT_FORWARDING_STATUS_FILE=/tmp/gluetun/forwarded_port
VPN_PORT_FORWARDING_UP_COMMAND=/bin/sh -c 'wget -qO- --retry-connrefused --post-data "json={\"listen_port\":{{PORT}},\"current_network_interface\":\"{{VPN_INTERFACE}}\",\"current_interface_address\":\"10.2.0.2\",\"random_port\":false,\"upnp\":false}" http://127.0.0.1:8080/api/v2/app/setPreferences'
VPN_PORT_FORWARDING_DOWN_COMMAND=/bin/sh -c 'wget -qO- --retry-connrefused --post-data "json={\"listen_port\":0,\"current_network_interface\":\"lo\"}" http://127.0.0.1:8080/api/v2/app/setPreferences'
```

`VPN_USERNAME` and `VPN_PASSWORD` are for OpenVPN credentials; they are not the WireGuard private key or address. Treat `VPN_WIREGUARD_PRIVATE_KEY` like a password and never commit the real value.

If Gluetun starts correctly with WireGuard, the VPN logs should mention `[wireguard]`, not `[openvpn]`. If the logs still show OpenVPN after editing `.env`, force-recreate the services as shown above and verify you are running the command from the Linux host's project folder.

Gluetun writes Proton's forwarded port to `VPN_PORT_FORWARDING_STATUS_FILE`, which defaults to `/tmp/gluetun/forwarded_port`. The UP command copies the dynamic port into qBittorrent and binds its TCP and UDP sockets to the WireGuard address. The DOWN command moves qBittorrent to loopback while the tunnel is unavailable. In qBittorrent, enable **Web UI > Bypass authentication for clients on localhost** so Gluetun can call the API through their shared network namespace.

The example assumes Proton assigned `Address = 10.2.0.2/32`. If the generated WireGuard config uses another address, use that address in both `VPN_WIREGUARD_ADDRESSES` and `current_interface_address`. Binding only to the `tun0` interface can update qBittorrent's saved port without opening a listening socket; the explicit address avoids that failure.

Do not publish a fixed qBittorrent peer port such as `6881` on the Docker host when using Proton's dynamic port forwarding. Tunnel traffic enters through Gluetun on the provider-assigned port, not through a Docker host mapping. The qBittorrent Web UI remains published through the `vpn` service on port `8080`.

Verify that Proton's forwarded port, qBittorrent's preference, and its active socket all match:

```bash
docker exec vpn cat /tmp/gluetun/forwarded_port
docker exec vpn sh -c \
  'wget -qO- http://127.0.0.1:8080/api/v2/app/preferences | grep -o "\"listen_port\":[0-9]*"'
docker exec qbittorrent sh -c \
  'netstat -lntup 2>/dev/null | grep "10.2.0.2"'
```

The qBittorrent application log is under `/config/qBittorrent/logs/qbittorrent.log`. Torrent download URLs in that log may include Prowlarr API keys, so redact URLs before sharing logs and rotate any exposed key.

qBittorrent categories control the final media subfolders:

```env
QB_CATEGORY_MOVIE_PATH=/downloads/Movie
QB_CATEGORY_TV_PATH=/downloads/TV
QB_CATEGORY_OTHERS_PATH=/downloads/Others
```

For example, with `DOWNLOADS_HOST_PATH=D:/Downloads` and `QB_CATEGORY_MOVIE_PATH=/downloads/Movies`, movies are saved under `D:\Downloads\Movies`. On the Raspberry Pi, `DOWNLOADS_HOST_PATH=/var/lib/plexmediaserver/Library/plex_media` maps `/downloads/TV` to `/var/lib/plexmediaserver/Library/plex_media/TV`.

In qBittorrent Web UI, configure **Options > Downloads > Saving Management** so category paths are actually used:

```text
Default Torrent Management Mode: Automatic
When Torrent Category changed: Relocate torrent
When Category Save Path changed: Relocate torrent
Default Save Path: /downloads
```

If using manual torrent management instead, enable **Use Category paths in Manual Mode**.

qBittorrent's completion hook should run `bash /scripts/run_post_download.sh "%N" "%I"`. The hook sends the optional Telegram notification and deletes the completed torrent entry while keeping downloaded files.

## Indexers

The bot uses Prowlarr's JSON search API at `${PROWLARR_URL}/api/v1/search`, authenticated with `PROWLARR_API_KEY`. The query is converted to lowercase immediately before it is sent to Prowlarr, so Telegram keyboard capitalization does not affect indexer matching. Results may provide magnet links or Prowlarr download URLs; both are accepted by qBittorrent. Each search retains up to 30 usable results and shows them in Telegram pages of 10 results.

## Bot Commands

Telegram's command menu suggests `/status`, `/tstatus`, and `/mediafiles` after the bot starts. `/tstatus` shows each torrent's state, download progress, and current download speed. `/status` reports qBittorrent API health, the VPN route and live Gluetun state, qBittorrent's peer listening port, Gluetun's forwarded port, Prowlarr and Telegram reachability, and container-safe disk/RAM/CPU information.

`/mediafiles` lets an authorized user choose `Movie`, `TV`, or `Others`, then browse the direct contents of that configured media folder. Each entry shows its name, type, and size. Selecting an entry opens `Delete` and `Cancel` actions. Deleting a file is permanent; deleting a folder recursively removes its contents as well. The bot validates every deletion against the selected category root and does not follow symbolic links or Windows junctions.

The media paths are the same qBittorrent category paths configured by `QB_CATEGORY_MOVIE_PATH`, `QB_CATEGORY_TV_PATH`, and `QB_CATEGORY_OTHERS_PATH`. The host folders must be writable by the bot container. On Windows Docker Desktop, grant the project or download drive access in Docker Desktop before using `/mediafiles`.

The Compose setup grants the bot read-only access to Gluetun's internal control API on port 8000. That port is deliberately not published on the host; do not publish it unless you separately configure authentication and TLS.
