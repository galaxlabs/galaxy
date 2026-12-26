"""Tests for app patches runner (`patches.py`) and customization layer (`customizations.py`)."""

from __future__ import annotations

from pathlib import Path

import pytest

from galaxy.app_runtime.patches import (
    InMemoryPatchLogStore,
    PatchError,
    parse_patches_txt,
    plan_pending_patches,
    run_pending_patches,
)
from galaxy.model.customizations import (
    CustomizationError,
    CustomFieldSpec,
    PropertySetterSpec,
    apply_customizations,
)


def test_parse_patches_txt_ignores_comments_blanks_and_duplicates(tmp_path: Path):
    p = tmp_path / "patches.txt"
    p.write_text("# header\n\npatch_001\npatch_002\npatch_001\n  # note\npatch_003\n", encoding="utf-8")
    assert parse_patches_txt(p) == ["patch_001", "patch_002", "patch_003"]


def test_run_pending_patches_is_idempotent_and_stops_on_failure():
    store = InMemoryPatchLogStore()
    executed: list[str] = []

    def resolver(pid: str):
        def _fn() -> None:
            if pid == "p2":
                raise RuntimeError("boom")
            executed.append(pid)
        return _fn

    # First run fails on p2 after p1 succeeded
    with pytest.raises(PatchError, match="p2"):
        run_pending_patches(
            app_name="contract_decoder",
            patch_ids=["p1", "p2", "p3"],
            log_store=store,
            resolver=resolver,
        )
    assert executed == ["p1"]
    assert plan_pending_patches(
        app_name="contract_decoder",
        patch_ids=["p1", "p2", "p3"],
        log_store=store,
    ) == ["p2", "p3"]

    # Retry with p2 fixed skips p1 and runs only p2, p3
    res = run_pending_patches(
        app_name="contract_decoder",
        patch_ids=["p1", "p2", "p3"],
        log_store=store,
        resolver=lambda pid: (lambda: executed.append(pid)),
    )
    assert [r.patch_id for r in res] == ["p2", "p3"]
    assert executed == ["p1", "p2", "p3"]


def test_apply_customizations_does_not_mutate_base_fields():
    base = [
        {"fieldname": "phone", "label": "Phone", "fieldtype": "Data", "required": True},
        {"fieldname": "plan", "label": "Plan", "fieldtype": "Select", "options": "free\npro"},
    ]
    out = apply_customizations(
        doctype="Decoder User",
        base_fields=base,
        custom_fields=[
            CustomFieldSpec(
                doctype="Decoder User",
                module="decoder",
                fieldname="city",
                label="City",
                insert_after="phone",
            )
        ],
        property_setters=[
            PropertySetterSpec(
                doctype="Decoder User",
                module="decoder",
                fieldname="phone",
                property="label",
                value="WhatsApp Number",
            )
        ],
    )
    assert [f["fieldname"] for f in out] == ["phone", "city", "plan"]
    assert out[0]["label"] == "WhatsApp Number"
    assert out[1]["is_custom"] is True
    # Base remains untouched
    assert len(base) == 2
    assert base[0]["label"] == "Phone"


def test_customizations_reject_reserved_name_and_unsafe_property_setter():
    base = [{"fieldname": "phone", "label": "Phone", "fieldtype": "Data"}]
    with pytest.raises(CustomizationError, match="reserved"):
        apply_customizations(
            doctype="Decoder User",
            base_fields=base,
            custom_fields=[
                CustomFieldSpec(doctype="Decoder User", module="decoder", fieldname="owner", label="Owner")
            ],
        )
    with pytest.raises(CustomizationError, match="not allowed"):
        apply_customizations(
            doctype="Decoder User",
            base_fields=base,
            property_setters=[
                PropertySetterSpec(
                    doctype="Decoder User",
                    module="decoder",
                    fieldname="phone",
                    property="fieldtype",
                    value="Int",
                )
            ],
        )
