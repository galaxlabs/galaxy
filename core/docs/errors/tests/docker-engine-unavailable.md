# Error: Docker Engine Unavailable

## Area

test

## Symptom

`docker compose -f compose.database-tests.yml up -d --wait` failed with:

```text
failed to connect to the docker API at
npipe:////./pipe/dockerDesktopLinuxEngine
```

## Root Cause

Docker Desktop was not running. The `com.docker.service` Windows service was
stopped, and the current non-elevated process was not permitted to start it.

## Fix Applied

Docker Desktop was started by the operator. No application or machine
configuration was changed. The Compose stack then started successfully.

## Verification

```text
docker compose -f compose.database-tests.yml config   # passed
Get-Service com.docker.service                         # Stopped
Start-Service com.docker.service                       # access denied/unavailable
docker compose -f compose.database-tests.yml up -d --wait  # passed after Docker Desktop started
```

Verified services:

- PostgreSQL `16.13`, healthy;
- MariaDB `11.4.12`, healthy with `utf8mb4` and `utf8mb4_unicode_ci`;
- containers, volumes, and the temporary network were removed afterward.

## Prevention

Start Docker Desktop before running the database conformance matrix, then run:

```bash
docker compose -f compose.database-tests.yml up -d --wait
docker compose -f compose.database-tests.yml down -v
```
