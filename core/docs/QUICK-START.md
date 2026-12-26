# Galaxy Framework — Quick Start Guide

## Prerequisites

- Python 3.14+
- PostgreSQL 16+ (running locally or remote)
- All dependencies installed (`pyproject.toml`)

## 1. Start the Server

### Windows

```powershell
# Navigate to project root
cd "E:\Projects\galaxy\Galaxy V1"

# Start the server (background, no reload)
python -m uvicorn --factory galaxy.web.serve:app_factory --host 127.0.0.1 --port 8081

# Or with auto-reload for development
python -m uvicorn --factory galaxy.web.serve:app_factory --host 127.0.0.1 --port 8081 --reload
```

### Linux / macOS

```bash
cd /path/to/galaxy/Galaxy\ V1

# Start the server
python -m uvicorn --factory galaxy.web.serve:app_factory --host 127.0.0.1 --port 8081

# Or with auto-reload
python -m uvicorn --factory galaxy.web.serve:app_factory --host 127.0.0.1 --port 8081 --reload
```

### Environment Variables (Optional)

```bash
# Set site name (default: auto-detected from sites/ directory)
export GALAXY_SITE=live.local

# Set sites directory (default: ./sites)
export GALAXY_SITES_DIR=/path/to/sites
```

## 2. Verify Server is Running

```bash
# Check health endpoint (requires authentication)
curl http://127.0.0.1:8081/console/health

# Expected response (unauthenticated):
# {"ok":false,"error":"unauthenticated"}
```

## 3. Login

### Web Interface

1. Open browser: **http://127.0.0.1:8081/login**
2. Enter credentials:
   - **Username:** `Administrator`
   - **Password:** `Admin!12345`
3. Click **Sign In**

### Default Administrator Account

| Field | Value |
|-------|-------|
| Username | `Administrator` |
| Password | `Admin!12345` |
| Role | System Administrator |
| Access | Full system access |

> **Note:** The Administrator account is created automatically during site bootstrap. If the password was changed during installation, use the password displayed during setup.

## 4. Access Key Pages

After logging in, you can access:

| Page | URL | Description |
|------|-----|-------------|
| Dashboard | `/` | System overview and statistics |
| Records | `/records` | List of all DocTypes |
| DocType List | `/records/{doctype}` | Records for a specific DocType |
| New Record | `/records/{doctype}/new` | Create new record |
| Edit Record | `/records/{doctype}/{name}/edit` | Edit existing record |
| View Record | `/records/{doctype}/{name}` | View record details |
| Studio Builder | `/studio/doctypes/{doctype}` | Universal DocType Builder |
| Console | `/console` | Operations Console |
| Health | `/console/health` | System health check |

## 5. API Endpoints

### Authentication

```bash
# Login via API
curl -X POST http://127.0.0.1:8081/login \
  -d "username=Administrator&password=Admin!12345" \
  -c cookies.txt

# Check authentication
curl -b cookies.txt http://127.0.0.1:8081/api/v1/auth/me
```

### Metadata API

```bash
# List all DocTypes
curl -b cookies.txt http://127.0.0.1:8081/api/v1/meta/doctypes

# Get DocType metadata
curl -b cookies.txt http://127.0.0.1:8081/api/v1/meta/doctypes/Module%20Def

# Get field types
curl -b cookies.txt http://127.0.0.1:8081/api/v1/meta/field-types
```

### Resource API

```bash
# List records
curl -b cookies.txt http://127.0.0.1:8081/api/v1/resource/Module%20Def

# Get single record
curl -b cookies.txt http://127.0.0.1:8081/api/v1/resource/Module%20Def/Core

# Create record
curl -X POST -b cookies.txt http://127.0.0.1:8081/api/v1/resource/Module%20Def \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <token>" \
  -d '{"data": {"module_name": "Test", "label": "Test Module"}}'
```

### Studio API

```bash
# Get DocType definition
curl -b cookies.txt http://127.0.0.1:8081/api/v1/studio/doctypes/Module%20Def

# Save draft
curl -X POST -b cookies.txt http://127.0.0.1:8081/api/v1/studio/doctypes/Module%20Def/drafts \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <token>" \
  -d '{"definition": {...}, "expected_metadata_hash": "..."}'

# Preview migration
curl -X POST -b cookies.txt http://127.0.0.1:8081/api/v1/studio/doctypes/Module%20Def/preview \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <token>" \
  -d '{"draft_id": "..."}'
```

## 6. Stop the Server

```bash
# Press Ctrl+C in the terminal where the server is running

# Or kill the process
# Windows:
taskkill /F /IM python.exe

# Linux/macOS:
pkill -f uvicorn
```

## 7. Troubleshooting

### Server won't start

```bash
# Check if port 8081 is in use
# Windows:
netstat -ano | findstr :8081

# Linux/macOS:
lsof -i :8081

# Kill process using the port
# Windows:
taskkill /F /PID <PID>

# Linux/macOS:
kill -9 <PID>
```

### Database connection error

```bash
# Verify PostgreSQL is running
# Windows:
pg_ctl status -D "C:\Program Files\PostgreSQL\18\data"

# Linux:
systemctl status postgresql

# Check site configuration
cat sites/live.local/site_config.json
```

### Login fails

```bash
# Reset Administrator password (requires database access)
# Connect to PostgreSQL and run:
UPDATE "__User" SET password = '<hashed_password>' WHERE name = 'Administrator';
```

### Health check returns error

```bash
# Check server logs for errors
# The server outputs logs to stdout/stderr

# Verify site bootstrap completed
curl http://127.0.0.1:8081/console/status
```

## 8. Development Mode

For development with auto-reload:

```bash
python -m uvicorn --factory galaxy.web.serve:app_factory --host 127.0.0.1 --port 8081 --reload
```

The server will automatically restart when you modify:
- Python files (`.py`)
- Templates (`.html`)
- Static files (`.js`, `.css`)

## 9. Production Deployment

For production, use a proper WSGI/ASGI server:

```bash
# Using gunicorn (Linux/macOS)
gunicorn galaxy.web.serve:app_factory --factory -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8081

# Using hypercorn
hypercorn galaxy.web.serve:app_factory --factory --bind 0.0.0.0:8081
```

## 10. Environment Configuration

### Site Configuration (`sites/<site>/site_config.json`)

```json
{
  "site_name": "live.local",
  "db_type": "postgresql",
  "db_name": "galaxy_live_local",
  "db_host": "localhost",
  "db_port": 5432,
  "db_user": "galaxy_galaxy_live_local",
  "db_password": "<password>",
  "tenancy_mode": "database_per_site"
}
```

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `GALAXY_SITE` | Site name to load | Auto-detected |
| `GALAXY_SITES_DIR` | Path to sites directory | `./sites` |
| `GALAXY_TEST_DB_HOST` | Test database host | `localhost` |
| `GALAXY_TEST_DB_PORT` | Test database port | `5432` |
| `GALAXY_TEST_DB_USER` | Test database user | `postgres` |
| `GALAXY_TEST_DB_PASSWORD` | Test database password | `postgres` |
