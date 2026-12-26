"""Public /health probe: no auth, no site details, honors host binding."""

from __future__ import annotations

import pytest
from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app


@pytest.fixture()
def client(site_config):
    assert bootstrap_site(site_config).ok
    from starlette.testclient import TestClient
    app = create_app(site_config, secret_key="test-secret")
    with TestClient(app, base_url=f"http://{site_config.site_key}") as c:
        yield c


def test_health_is_public_and_minimal(client):
    r = client.get("/health", follow_redirects=False)
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_health_rejects_unknown_host(client):
    r = client.get("/health", headers={"host": "evil.example"})
    assert r.status_code == 421
