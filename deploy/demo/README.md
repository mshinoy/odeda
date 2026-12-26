# Hosting the demo

How the public demo at odeda.run is run. It is a read-only copy of Odeda (`GA_DEMO=1`) holding
only synthetic data, behind Cloudflare. Nothing here is needed to use Odeda yourself.

```
visitor -> Cloudflare (odeda.run) -> this machine, IPv6, port 443 (nginx) -> odeda-demo
```

On a demo, `/` is the front page (`frontend/welcome.html`) and "Try the demo" leads to
`/status`. Its screenshots (`frontend/src/welcome/shots/`) are phone views of the demo itself,
never of real data.

1. **Image.** `docker compose up -d --build` builds it from this checkout (pull `main` first).
   **The maps need a Mapbox token.** Put it in `.env` as `MAPBOX_TOKEN`. The page never holds
   it: it asks the edge for map data under `/mapbox/`, and the edge adds the token on the
   server, allows only map requests (no geocoding or directions, no other accounts' styles)
   and limits how fast any one visitor, and all visitors together, can load maps and static
   images. Make a token just for the demo, with only the public scopes, restricted to
   `https://odeda.run/*`, and set a usage alert in your Mapbox account. The limits slow abuse
   down; they cannot cap a monthly bill. Without a token the basemap is blank; to use the free
   CARTO maps instead, build with `VITE_MAPBOX_PROXY=` set to nothing. Google Maps is a possible
   later addition (`FUTURE.md`).
2. **Volume.** `docker volume create odeda-demo-data`, then seed it once:
   `docker run --rm -e TZ=Asia/Qatar -e GA_DATA_DIR=/data -e GA_DB=/data/garmin.db -e GA_TOKEN_DIR=/data/tokens -v odeda-demo-data:/data odeda:demo seed`.
   Load a plan with `python3 scripts/demo-plan.py apply`. A demo refuses every change, so load it
   while demo mode is off: run a one-off copy on the same volume without `GA_DEMO`
   (`docker run --rm -p 127.0.0.1:8003:8000 ... odeda:demo serve`), then
   `ODEDA_URL=http://127.0.0.1:8003 python3 scripts/demo-plan.py apply`, then stop it.
3. **Certificate.** In Cloudflare, SSL/TLS → Origin Server → Create certificate for the domain.
   Save the two files as `cert.pem` and `key.pem` in a folder outside the repository.
4. **Settings.** `cp .env.example .env` and fill in the machine's public IPv6 address (in square
   brackets) and the certificate folder. The IPv6 address is used because Cloudflare's free plan
   always connects to the origin on port 443 (rewriting the port is Enterprise-only), and on a
   machine that already serves another site on IPv4 port 443, IPv6 is the free address for it.
5. **Start.** `docker compose up -d`.
6. **Cloudflare.** A proxied `AAAA` record for the domain pointing at that IPv6 address, and
   SSL/TLS mode "Full (strict)". Do not add an `A` record unless something else answers on the
   IPv4 address for this name.

The edge refuses any request not addressed to the demo's own name, caps uploads at 64 KB and
limits each visitor to ten requests a second. The demo itself refuses every change.

## Connect with Strava on /wrapped

`/wrapped` works from files with no setup. For the sign-in button, register an app at
strava.com/settings/api with the callback domain `odeda.run`, put its client id and secret in
`.env` beside this compose file as `STRAVA_CLIENT_ID` and `STRAVA_CLIENT_SECRET`, and
`docker compose up -d`. A new app serves only its owner until the athlete limit is raised
(10 by yourself, more after Strava's review). Before opening it to others, read Strava's API
agreement and brand guidelines: the button should be Strava's own artwork.

## Keeping it current

The seed ends on the day it runs, so an untouched demo goes stale and every page turns red. `scripts/demo-refresh.sh` reseeds into a scratch volume, loads the rolling plan and swaps it in. Run it from the host's cron every other day:

```
0 4 */2 * * /path/to/scripts/demo-refresh.sh >> ~/garmin-work/logs/demo-refresh.log 2>&1
```

`DRY=1` builds and checks the data without touching the live demo.

## Who visits

Two views, neither sends anything to a third party and neither sets a cookie.

- **Cloudflare analytics** (free, nothing to install): Cloudflare dashboard, the domain, Analytics
  and Logs, Traffic. Visitors, page views, countries, referrers. It counts some bots.
- **Our own summary of the edge's visit log:** the edge writes one line per request (real visitor
  address from `CF-Connecting-IP`, country, path without its query, status, referrer, user agent)
  to `EDGE_LOG_DIR` (default `./logs` next to the compose file; `mkdir logs` before `docker compose
  up -d`). The refresh script rotates it and keeps 90 days. Map requests under `/mapbox/` are not
  logged at all, here or in nginx's error log: their paths say where a visitor's routes are. Read it with:

  ```
  python3 scripts/demo-stats.py --days 14 --exclude-ip <your own address>
  ```

  It leaves out bots, scanners (wp-admin and the like), failed requests, maps and static files,
  and shows visitors and page loads per day, how many of them explored (opened five or more
  different data endpoints), countries, referrers and what people opened most. The log holds
  visitor addresses, so keep the folder private (it is git-ignored).
