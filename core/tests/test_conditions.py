"""Safe metadata-condition parser and compiler coverage."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest
from galaxy.model.compiler import compile_doctype
from galaxy.model.conditions import ConditionSyntaxError, compile_condition

from galaxy.model.field_type_registry import FieldTypeError


def _json(value: str) -> str:
    return value.replace("'", '"')


def test_condition_dependencies_representation_and_evaluation():
    condition = compile_condition(_json("""
        {'op':'and','args':[
          {'op':'==','args':[{'field':'status'},{'literal':'Open'}]},
          {'op':'present','args':[{'field':'customer'}]},
          {'op':'not-in','args':[{'field':'region'},{'literal':['Blocked','Closed']}]}
        ]}
    """))
    assert condition.dependencies == frozenset({"status", "customer", "region"})
    assert condition.evaluate({"status": "Open", "customer": "C-1", "region": "North"})
    assert not condition.evaluate({"status": "Open", "customer": "", "region": "North"})
    assert condition.to_dict()["dependencies"] == ["customer", "region", "status"]
    with pytest.raises(FrozenInstanceError):
        condition.root.kind = "literal"


@pytest.mark.parametrize("source", [
    "status == 'Open'",
    "__import__('os').system('whoami')",
    "document.customer.name",
    _json("{'op':'call','args':[]}"),
    _json("{'op':'==','args':[{'field':'x'},{'attribute':'y'}]}"),
    _json("{'op':'in','args':[{'field':'x'},{'field':'items'}]}"),
])
def test_condition_rejects_code_calls_attributes_and_unsupported_shapes(source):
    with pytest.raises(ConditionSyntaxError):
        compile_condition(source)


def test_metadata_compiles_conditions_and_rejects_unknown_dependencies():
    expression = _json(
        "{'op':'==','args':[{'field':'status'},{'literal':'Closed'}]}"
    )
    bundle = compile_doctype({
        "name": "Ticket", "label": "Ticket", "application": "Test",
        "fields": [
            {"fieldname": "status", "fieldtype": "Data"},
            {"fieldname": "resolution", "fieldtype": "Data", "required_when": expression},
        ],
    }, include_system_fields=False)
    projected = bundle.field_map["resolution"].ui_dict()["required_when"]
    assert projected["dependencies"] == ["status"]
    assert projected["expression"]["op"] == "=="

    with pytest.raises(FieldTypeError, match="unknown fields"):
        compile_doctype({
            "name": "Broken", "label": "Broken", "application": "Test",
            "fields": [{
                "fieldname": "value", "fieldtype": "Data",
                "visible_when": _json(
                    "{'op':'present','args':[{'field':'missing'}]}"
                ),
            }],
        }, include_system_fields=False)
