"""Tests for v0.34.0: Entry 16 P0 security/API fixes & DocType Builder parity."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

from galaxy.core.api_tokens import (
    hash_api_token,
    token_allows_scope,
    verify_api_token,
    verify_api_token_with_scopes,
)
from galaxy.core.metadata import DOCTYPE_FIELDS
from galaxy.web.resource_api import _list_query
from galaxy.web.studio import BUILDER_TABS


def _mock_conn(row):
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = row
    return conn


def test_token_allows_scope():
    assert token_allows_scope("*", "read") is True
    assert token_allows_scope("*", "write") is True
    assert token_allows_scope("all", "write") is True
    assert token_allows_scope("admin", "write") is True
    assert token_allows_scope("read", "read") is True
    assert token_allows_scope("read", "write") is False
    assert token_allows_scope("write", "read") is True
    assert token_allows_scope("write", "write") is True
    assert token_allows_scope("read,create", "create") is True
    assert token_allows_scope("", "read") is False
    assert token_allows_scope(None, "read") is False


def test_bug036_disabled_user_token_rejected():
    raw = "gx_test_token_value"
    future = datetime.now(UTC) + timedelta(days=1)
    # Disabled user -> rejected
    conn_disabled = _mock_conn({
        "id": "tok-1",
        "user_name": "bilal",
        "scopes": "*",
        "enabled": True,
        "expires_at": future,
        "user_enabled": False,
    })
    assert verify_api_token(conn_disabled, raw) is None
    assert verify_api_token_with_scopes(conn_disabled, raw) is None

    # Active user -> accepted with scopes
    conn_active = _mock_conn({
        "id": "tok-2",
        "user_name": "bilal",
        "scopes": "read",
        "enabled": True,
        "expires_at": future,
        "user_enabled": True,
    })
    info = verify_api_token_with_scopes(conn_active, raw)
    assert info == {"user_name": "bilal", "scopes": "read"}
    assert hash_api_token(raw) != raw


def test_core12_list_query_accepts_operator_filters():
    from starlette.datastructures import QueryParams

    req = MagicMock()
    req.query_params = QueryParams({"filters": '{"amount": [">", 5], "status": "Open"}'})
    parsed = _list_query(req)
    assert parsed["filters"] == {"amount": [">", 5], "status": "Open"}


def test_core12_list_query_rejects_bad_operator():
    import pytest
    from starlette.datastructures import QueryParams

    from galaxy.web.resource_api import APIRequestError

    req = MagicMock()
    req.query_params = QueryParams({"filters": '{"amount": ["DROP", 5]}'})
    with pytest.raises(APIRequestError):
        _list_query(req)


def test_builder_tabs_and_metadata_expose_frappe16_flags():
    fieldnames = {f["fieldname"] for f in DOCTYPE_FIELDS}
    for required in ("is_virtual", "user_cannot_create", "allow_copy", "allow_rename"):
        assert required in fieldnames, f"missing {required} in DOCTYPE_FIELDS"

    settings_tab = next(t for t in BUILDER_TABS if t["key"] == "settings")
    section_fields = {
        fn
        for sec in settings_tab["sections"]
        for fn in sec["fields"]
    }
    for required in ("is_virtual", "user_cannot_create", "allow_copy", "allow_rename"):
        assert required in section_fields, f"missing {required} in BUILDER_TABS settings"
