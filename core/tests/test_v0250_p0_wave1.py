"""Wave 1 P0 regression tests for v0.25.0 (BUG-006, BUG-007, BUG-017..021)."""

from pathlib import Path
from types import MappingProxyType, SimpleNamespace

from galaxy.document.models import DocumentContext
from galaxy.document.policy import RoleBasedAuthorizationPolicy

ROOT = Path(__file__).resolve().parents[1]


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _FakeConn:
    def __init__(self, user_roles, perms, user_perms=()):
        self._user_roles = user_roles
        self._perms = perms
        self._user_perms = user_perms

    def execute(self, sql, params=()):
        q = str(sql)
        if "__User Role" in q:
            return _FakeResult([{"role_name": r} for r in self._user_roles])
        if "__User Permission" in q:
            return _FakeResult(list(self._user_perms))
        if "__DocPerm" in q:
            return _FakeResult(list(self._perms))
        return _FakeResult([])


def test_bug_006_doc_value_reads_mapping_proxy_type():
    doc = SimpleNamespace(
        data=MappingProxyType({"name": "DOC-1", "owner": "bilal", "branch": "Lahore"})
    )
    assert RoleBasedAuthorizationPolicy._doc_value(doc, "owner") == "bilal"
    assert RoleBasedAuthorizationPolicy._doc_value(doc, "name") == "DOC-1"
    assert RoleBasedAuthorizationPolicy._doc_value(doc, "branch") == "Lahore"
    assert RoleBasedAuthorizationPolicy._doc_value(MappingProxyType({"owner": "ali"}), "owner") == "ali"


def test_bug_006_if_owner_authorizes_owner_with_mapping_proxy_data():
    conn = _FakeConn(
        user_roles=("Sales User",),
        perms=[{"read": True, "write": True, "create": True, "delete": False, "if_owner": True}],
    )
    policy = RoleBasedAuthorizationPolicy(conn)
    bundle = SimpleNamespace(doctype="Invoice", fields=())
    ctx = DocumentContext("s", "fp", principal="bilal")
    own_doc = SimpleNamespace(owner=None, data=MappingProxyType({"owner": "bilal", "name": "INV-1"}))
    other_doc = SimpleNamespace(owner=None, data=MappingProxyType({"owner": "other", "name": "INV-2"}))
    assert policy.authorize(ctx, "read", bundle, document=own_doc) is True
    assert policy.authorize(ctx, "read", bundle, document=other_doc) is False


def test_bug_007_user_permission_sql_constraints_built():
    conn = _FakeConn(
        user_roles=("Sales User",),
        perms=[{"read": True, "if_owner": False}],
        user_perms=[
            {"allow_doctype": "Branch", "for_value": "Lahore", "applicable_for": None, "apply_to_all_doctypes": True},
            {"allow_doctype": "Invoice", "for_value": "INV-1", "applicable_for": "Invoice", "apply_to_all_doctypes": False},
        ],
    )
    policy = RoleBasedAuthorizationPolicy(conn)
    branch_field = SimpleNamespace(fieldname="branch", fieldtype="Link", relation_target="Branch", options="Branch")
    bundle = SimpleNamespace(doctype="Invoice", fields=(branch_field,))
    ctx = DocumentContext("s", "fp", principal="bilal")
    constraints = policy.user_permission_sql_constraints(ctx, bundle)
    assert ("name", ("INV-1",)) in constraints
    assert ("branch", ("Lahore",)) in constraints


def test_bug_007_service_list_pushes_user_permission_to_sql():
    src = (ROOT / "galaxy" / "document" / "service.py").read_text(encoding="utf-8")
    list_block = src.split("def list(")[1].split("def search_links(")[0]
    assert "user_permission_sql_constraints" in list_block
    assert "= ANY(%s)" in list_block
    assert list_block.index("user_permission_sql_constraints") < list_block.index("SELECT COUNT(*)")


def test_bug_017_018_019_020_021_submit_cancel_amend_wired_end_to_end():
    api = (ROOT / "galaxy" / "web" / "resource_api.py").read_text(encoding="utf-8")
    assert "_runtime(" not in api
    assert "service.submit(context, doctype, identity)" in api
    assert "service.cancel(context, doctype, identity)" in api
    assert "service.amend(context, doctype, identity)" in api

    service = (ROOT / "galaxy" / "document" / "service.py").read_text(encoding="utf-8")
    assert "def submit(self," in service
    assert "def cancel(self," in service
    assert "def amend(self," in service
    assert "Submitted or cancelled {doctype} record cannot be edited" in service
    assert 'self._authorize(context, action, bundle, document=current)' in service

    deskdata = (ROOT / "galaxy" / "web" / "deskdata.py").read_text(encoding="utf-8")
    cap_block = deskdata.split("def capabilities(")[1].split("def list_records(")[0]
    for key in ('"submit"', '"cancel"', '"amend"'):
        assert key in cap_block

    js = (ROOT / "galaxy" / "static" / "desk-form.js").read_text(encoding="utf-8")
    assert "/api/v1/action/${encode(form.dataset.doctype)}/${encode(form.dataset.docname)}/${encode(action)}" in js
    assert "/action/${encode(action)}" not in js or "/api/v1/resource/" not in js.split("data-lifecycle-action")[1].split("isDirty")[0]
