# Deploying Galaxy core to galaxy.galaxydigilabs.com

Status: prepared locally, NOT yet applied to the server. Nothing here contacts the VPS.

Pattern copied from the existing platform deployment (systemd + nginx on the same VPS).
Hard rules:
- Touch only `/opt/galaxy-core`, `galaxy-core-*` services, the nginx file `galaxy.galaxydigilabs.com`, and the PostgreSQL database/user `galaxy_core`.
- Never touch Frappe/Bench, `/opt/platform-engine`, or `platform.galaxydigilabs.com`.
- No secrets in this repo. Secrets live only in `/etc/galaxy-core/galaxy-core.env` on the server (mode 600).

## Files
| File | Purpose |
|---|---|
| `galaxy-core-web.service` | systemd unit running uvicorn on 127.0.0.1:8020 |
| `nginx-galaxy.conf` | nginx site: TLS, proxy to 8020, basic-auth gate for testing |
| `env.example` | names of environment variables (no values) |
| `deploy.sh` | dry-run by default; `--apply` performs the steps on the server |
| `check-health.sh` | external check for monitors/cron |

## Verified facts about the server (owner-run read-only checks, 2026-11-09)
- Ubuntu 24.04 with Python 3.12 (Galaxy needs >= 3.11, so it fits), nginx 1.24, certbot installed.
- **PostgreSQL is not installed** on the server (only MariaDB for other systems). Galaxy V1 needs PostgreSQL 16+.
- Port 8020 is free; no nginx site or certificate named `galaxy.galaxydigilabs.com` exists yet.

## How Galaxy creates its database (read from the code)
`galaxy site <name> --db-user <admin> --db-password <admin password> --production-mode --environment server`
connects as a PostgreSQL admin once, creates a dedicated role and database for the site, and writes the site config.
So no hand-written SQL is needed. Caution: passing the admin password on the command line leaves it in shell history and the process list; use a throw-away admin password or `PGPASSWORD`-style handling and change it afterwards.

## Order (each step needs your explicit approval before running on the VPS)
1. Install PostgreSQL 16 from Ubuntu's own packages; bind to 127.0.0.1 only. (Changes the shared server.)
2. Create user `galaxy-core`, folders under `/opt/galaxy-core`, copy the code, create the venv and install (`deploy.sh`). Needs the `python3-venv` package.
3. Create the site with the `galaxy site ...` command above; write `/etc/galaxy-core/galaxy-core.env` by hand (mode 600).
4. Install the systemd unit, start it, check `http://127.0.0.1:8020/health` on the server.
5. Add the nginx site (HTTP only first), run certbot for `galaxy.galaxydigilabs.com`, then switch on HTTPS and reload nginx.
6. Put `check-health.sh` into a monitor (Uptime Kuma or cron).

## Still not verified
- How production mode expects `secret_key_ref` (`env:VAR`, `file:PATH`) to be set for this site, and where the per-site database password is stored. `env.example` names are placeholders.
- Whether `sudo` works without a password for user `dg` (the check printed nothing).
- Frontend assets: `tailwind.css` must be committed so no build step is needed on the server.
- `deploy.sh` and the nginx file have only been written, never executed.
- Note: `core/docs/QUICK-START.md` says Python 3.14+, while `pyproject.toml` says >= 3.11 and the tests pass on 3.12.
