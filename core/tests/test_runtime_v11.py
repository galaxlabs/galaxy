"""Tests for Kernel v11 runtime services and /studio/ops console."""

from __future__ import annotations

import re

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.core.runtime_services import (
    AuditService,
    EventOutboxService,
    JobQueueService,
    SessionService,
)
from galaxy.database import connect_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_kernel_v11_services_and_ops_console(site_config):
    result = bootstrap_site(site_config)
    assert result.ok, f"bootstrap failed: {result.error}"
    seed_administrator(site_config, password="Admin!12345")

    conn = connect_site(site_config)
    site_key = site_config.identity.site_key
    try:
        # 01: Persistent Sessions
        sessions = SessionService(conn)
        sid, token = sessions.create("Administrator", ip_address="127.0.0.1")
        validated = sessions.validate(token)
        assert validated is not None and validated["user_name"] == "Administrator"
        assert sessions.revoke(sid) is True
        assert sessions.validate(token) is None

        # 02: Hash-Chained Audit Log
        audit = AuditService(conn, site_key=site_key)
        e1 = audit.append(actor="Administrator", action="doctype.create", doctype="Lead")
        e2 = audit.append(actor="Administrator", action="doctype.update", doctype="Lead")
        assert e2["previous_hash"] == e1["entry_hash"]
        assert audit.verify_chain()["ok"] is True

        # 03a: Transactional Outbox Events
        outbox = EventOutboxService(conn)
        ev = outbox.publish(event_type="lead.created", actor="Administrator", aggregate_doctype="Lead", aggregate_id="L-1", commit=True)
        assert ev["status"] == "pending"
        assert outbox.mark_delivered(ev["id"]) is True

        # 03b: Idempotent Background Jobs
        jobs = JobQueueService(conn)
        j1 = jobs.enqueue(job_type="index.rebuild", actor="Administrator", idempotency_key="idx-1")
        j2 = jobs.enqueue(job_type="index.rebuild", actor="Administrator", idempotency_key="idx-1")
        assert j1["id"] == j2["id"]
        assert jobs.complete(j1["id"], {"rows": 42}) is True

        # Verify tampering is detected by verify_chain
        conn.execute('UPDATE "__Audit Log" SET action = %s WHERE id = %s', ("tampered", e1["id"]))
        conn.commit()
        check = audit.verify_chain()
        assert check["ok"] is False
        assert check["broken_id"] == e1["id"]
    finally:
        conn.close()

    # /studio/ops UI & API check
    app = create_app(site_config, secret_key="test-secret")
    with TestClient(app, base_url=f"http://{site_key}") as client:
        assert client.get("/studio/ops", follow_redirects=False).status_code in (303, 401, 403)
        login = client.post(
            "/login",
            data={"username": "Administrator", "password": "Admin!12345"},
            follow_redirects=False,
        )
        assert login.status_code in (302, 303)
        page = client.get("/studio/ops")
        assert page.status_code == 200
        assert "Sessions, Audit Chain, Outbox" in page.text
        assert client.get("/static/ops-console.js").status_code == 200

        csrf = re.search(r'data-csrf-token="([^"]+)"', page.text).group(1)
        data = client.get("/api/v1/studio/ops")
        assert data.status_code == 200
        payload = data.json()["data"]
        assert len(payload["audit"]) == 3
        assert any(a["action"] == "auth.login" for a in payload["audit"])
        assert len(payload["events"]) == 2
        assert any(e["event_type"] == "auth.login" for e in payload["events"])
        assert len(payload["jobs"]) == 1

        # API verify_chain detects the tampered row
        res = client.post(
            "/api/v1/studio/ops",
            headers={"X-CSRF-Token": csrf},
            json={"action": "verify_chain"},
        )
        assert res.status_code == 200
        assert res.json()["data"]["ok"] is False
