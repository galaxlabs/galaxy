"""Tests for Kernel v10 Core RBAC, RoleBasedAuthorizationPolicy, and User Permissions."""

from __future__ import annotations

import re
from types import SimpleNamespace

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.database import connect_site
from galaxy.document.models import DocumentContext
from galaxy.document.policy import RoleBasedAuthorizationPolicy
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def _fake_bundle(name: str, link_field: str | None = None, target: str | None = None):
    fields = ()
    if link_field and target:
        fields = (
            SimpleNamespace(
                fieldname=link_field,
                fieldtype="Link",
                relation_target=target,
                options=target,
            ),
        )
    return SimpleNamespace(
        doctype=name,
        name=name,
        fields=fields,
        readable_fields=("name", link_field) if link_field else ("name",),
        writable_fields=("name", link_field) if link_field else ("name",),
    )


def test_core_users_roles_and_user_permissions_end_to_end(site_config):
    result = bootstrap_site(site_config)
    assert result.ok, f"bootstrap failed: {result.error}"
    seed_administrator(site_config, password="Admin!12345")
    app = create_app(site_config, secret_key="test-secret")

    with TestClient(app, base_url=f"http://{site_config.site_key}") as client:
        # Anonymous blocked
        assert client.get("/studio/users", follow_redirects=False).status_code in (303, 401, 403)
        assert client.get("/api/v1/studio/users").status_code in (401, 403)

        # Admin login
        login = client.post(
            "/login",
            data={"username": "Administrator", "password": "Admin!12345"},
            follow_redirects=False,
        )
        assert login.status_code in (302, 303)

        page = client.get("/studio/users")
        assert page.status_code == 200
        assert "Users, Roles &amp; User Permissions" in page.text
        assert client.get("/static/user-permissions.js").status_code == 200
        m = re.search(r'data-csrf-token="([^"]+)"', page.text)
        assert m
        headers = {"X-CSRF-Token": m.group(1)}

        # Verify built-in roles seeded
        listing = client.get("/api/v1/studio/users")
        assert listing.status_code == 200
        role_names = {r["name"] for r in listing.json()["data"]["roles"]}
        assert {"Administrator", "System Manager", "All", "Guest", "Portal User"}.issubset(role_names)

        # Built-in role cannot be deleted
        prot = client.post(
            "/api/v1/studio/users",
            headers=headers,
            json={"action": "delete_role", "name": "System Manager"},
        )
        assert prot.status_code == 400

        # Create user 'ali' and custom role 'Branch Manager'
        assert client.post(
            "/api/v1/studio/users",
            headers=headers,
            json={"action": "create_user", "name": "ali", "full_name": "Ali Khan", "email": "ali@example.com", "password": "StrongPassword123"},
        ).status_code == 201

        assert client.post(
            "/api/v1/studio/users",
            headers=headers,
            json={"action": "create_role", "name": "Branch Manager", "description": "Branch scoped access"},
        ).status_code == 201

        # Policy checks before role assignment -> deny
        conn = connect_site(site_config)
        try:
            policy = RoleBasedAuthorizationPolicy(conn)
            invoice_bundle = _fake_bundle("Module Def", link_field="branch", target="Branch")
            ali_ctx = DocumentContext(
                principal="ali",
                site=site_config.site_key,
                fingerprint=site_config.identity.fingerprint,
            )
            admin_ctx = DocumentContext(
                principal="Administrator",
                site=site_config.site_key,
                fingerprint=site_config.identity.fingerprint,
            )

            assert policy.authorize(admin_ctx, "read", invoice_bundle) is True
            assert policy.authorize(ali_ctx, "read", invoice_bundle) is False

            # Assign role + create __DocPerm rule with if_owner=True
            assert client.post(
                "/api/v1/studio/users",
                headers=headers,
                json={"action": "assign_role", "user_name": "ali", "role_name": "Branch Manager"},
            ).status_code == 201

            pm_page = client.get("/studio/permissions")
            pm_csrf = re.search(r'data-csrf-token="([^"]+)"', pm_page.text).group(1)
            pm_headers = {"X-CSRF-Token": pm_csrf}

            perm_resp = client.post(
                "/api/v1/studio/permissions",
                headers=pm_headers,
                json={"action": "create", "doctype": "Module Def", "role": "Branch Manager", "permission_level": "read"},
            )
            assert perm_resp.status_code == 201
            perm_id = perm_resp.json()["data"]["id"]
            assert client.post(
                "/api/v1/studio/permissions",
                headers=pm_headers,
                json={"action": "update", "id": perm_id, "flags": {"if_owner": True}},
            ).status_code == 200

            # if_owner check: own allowed, other's denied
            assert policy.authorize(ali_ctx, "read", invoice_bundle, {"name": "INV-1", "owner": "ali"}) is True
            assert policy.authorize(ali_ctx, "read", invoice_bundle, {"name": "INV-2", "owner": "other"}) is False

            # Add Frappe-style User Permission: allow Branch = Lahore
            up_resp = client.post(
                "/api/v1/studio/users",
                headers=headers,
                json={
                    "action": "create_user_permission",
                    "user_name": "ali",
                    "allow_doctype": "Branch",
                    "for_value": "Lahore",
                    "apply_to_all_doctypes": True,
                    "is_default": True,
                },
            )
            assert up_resp.status_code == 201
            up_id = up_resp.json()["data"]["id"]

            # Scoped row check: Lahore allowed, Karachi denied!
            assert policy.authorize(ali_ctx, "read", invoice_bundle, {"name": "INV-LHR", "owner": "ali", "branch": "Lahore"}) is True
            assert policy.authorize(ali_ctx, "read", invoice_bundle, {"name": "INV-KHI", "owner": "ali", "branch": "Karachi"}) is False

            # Delete user permission -> Karachi allowed again (for owned doc)
            assert client.post(
                "/api/v1/studio/users",
                headers=headers,
                json={"action": "delete_user_permission", "id": up_id},
            ).status_code == 200
            assert policy.authorize(ali_ctx, "read", invoice_bundle, {"name": "INV-KHI", "owner": "ali", "branch": "Karachi"}) is True
        finally:
            conn.close()
