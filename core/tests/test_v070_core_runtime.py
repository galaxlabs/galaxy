"""Tests for v0.7.0 Core Runtime: connection pool, SKIP LOCKED worker, and file service."""

from __future__ import annotations

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.core.runtime_services import EventOutboxService, JobQueueService
from galaxy.core.worker import WorkerRegistry, run_once
from galaxy.database import connect_site
from galaxy.database.pool import close_all_pools, pooled_site_connection
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator
from galaxy.web.files import sanitize_filename


def test_sanitize_filename_strips_traversal_and_unsafe_chars():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("my report (final).pdf") == "my_report_final_.pdf"
    assert sanitize_filename("   ") == "file"
    assert sanitize_filename("..hidden..txt") == "hidden..txt"


def test_pooled_site_connection_reuses_and_rolls_back(site_config):
    bootstrap_site(site_config)
    try:
        with pooled_site_connection(site_config) as c1:
            id1 = id(c1)
            row = c1.execute("SELECT 1 AS ok").fetchone()
            assert row["ok"] == 1
        with pooled_site_connection(site_config) as c2:
            assert id(c2) == id1
            row = c2.execute("SELECT 2 AS ok").fetchone()
            assert row["ok"] == 2
    finally:
        close_all_pools()


def test_worker_drains_jobs_and_events(site_config):
    bootstrap_site(site_config)
    conn = connect_site(site_config)
    try:
        jobs = JobQueueService(conn)
        outbox = EventOutboxService(conn)

        seen_jobs: list[dict] = []
        seen_events: list[dict] = []

        registry = WorkerRegistry()
        registry.register_job("echo.test", lambda p: (seen_jobs.append(p) or {"echo": p.get("v")}))
        registry.register_job("boom.test", lambda _p: (_ for _ in ()).throw(RuntimeError("boom")))
        registry.register_event("doc.ping", lambda e: seen_events.append(e))

        j1 = jobs.enqueue(job_type="echo.test", actor="Administrator", payload={"v": 42})
        j2 = jobs.enqueue(job_type="boom.test", actor="Administrator", payload={}, max_attempts=1)
        outbox.publish(event_type="doc.ping", actor="Administrator", payload={"k": "ok"}, commit=True)

        summary = run_once(conn, registry, job_limit=10, event_limit=10)
        assert summary["jobs"]["completed"] >= 1
        assert summary["jobs"]["failed"] >= 1
        assert summary["events"]["delivered"] >= 1
        assert any(item.get("v") == 42 for item in seen_jobs)
        assert any(item["payload"].get("k") == "ok" for item in seen_events)

        r1 = conn.execute('SELECT status FROM "__Job" WHERE id = %s', (j1["id"],)).fetchone()
        r2 = conn.execute('SELECT status, last_error FROM "__Job" WHERE id = %s', (j2["id"],)).fetchone()
        assert r1["status"] == "completed"
        assert r2["status"] == "failed"
        assert "boom" in (r2["last_error"] or "")
    finally:
        conn.close()


def test_file_upload_auth_csrf_safety_and_roundtrip(site_config):
    bootstrap_site(site_config)
    seed_administrator(site_config, "AdminPass123!")

    app = create_app(site_config, secret_key="test-secret-key-for-v070-files-123456")
    base_url = f"http://{site_config.site_name}"
    client = TestClient(app, base_url=base_url)

    # Unauthenticated upload rejected
    r_unauth = client.post("/api/v1/files/upload", files={"file": ("a.txt", b"hi", "text/plain")})
    assert r_unauth.status_code == 401

    # Login
    r_login = client.post(
        "/login",
        data={"username": "Administrator", "password": "AdminPass123!"},
        follow_redirects=False,
    )
    assert r_login.status_code in {302, 303}

    me = client.get("/api/v1/auth/me").json()
    csrf = me["data"]["csrf_token"]

    # Blocked executable rejected
    r_blocked = client.post(
        "/api/v1/files/upload",
        headers={"x-csrf-token": csrf},
        files={"file": ("evil.exe", b"MZ", "application/octet-stream")},
    )
    assert r_blocked.status_code == 400
    assert r_blocked.json()["error"]["code"] == "BLOCKED_FILE_TYPE"

    # Private HTML upload is forced to attachment download with nosniff
    r_up = client.post(
        "/api/v1/files/upload",
        headers={"x-csrf-token": csrf},
        data={"visibility": "private"},
        files={"file": ("note.html", b"<script>alert(1)</script>", "text/html")},
    )
    assert r_up.status_code == 201
    url = r_up.json()["data"]["url"]
    assert url.startswith("/api/v1/files/private/")

    r_dl = client.get(url)
    assert r_dl.status_code == 200
    assert r_dl.headers.get("x-content-type-options") == "nosniff"
    assert "attachment" in (r_dl.headers.get("content-disposition") or "").lower()

    # Unauthenticated private download blocked
    anon = TestClient(app, base_url=base_url)
    assert anon.get(url).status_code == 401
    assert anon.get("/api/v1/files/private/..secret.txt").status_code in {400, 401, 404}
