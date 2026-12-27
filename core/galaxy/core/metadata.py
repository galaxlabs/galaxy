"""Canonical Core metadata (Foundation section 4, layer 1).

Version-controlled definitions shipped by Galaxy Core.  These are loaded
by galaxy/core/loader.py during install/upgrade and written to the
Installed Metadata Snapshot.  Site users do not edit these directly
(section 15.1).
"""

from __future__ import annotations

GALAXY_CORE_VERSION = "0.1.0"
GALAXY_CORE_MANIFEST_VERSION = "1.0"

APPLICATIONS = [
    {
        "name": "Galaxy Core",
        "app_name": "galaxy_core",
        "label": "Galaxy Core",
        "version": GALAXY_CORE_VERSION,
        "publisher": "Galaxy Labs",
        "description": "Core metadata and framework foundation.",
        "package_name": "galaxy",
        "source_type": "package",
        "source_path": "galaxy/core",
        "manifest_version": GALAXY_CORE_MANIFEST_VERSION,
        "framework_version_min": "0.1.0",
        "is_core": True,
        "enabled": True,
    }
]

MODULES = [
    {
        "name": "Core",
        "module_name": "core",
        "label": "Core",
        "application": "Galaxy Core",
        "description": "Core metadata model: Application, Module Def, "
                       "DocType, DocField.",
        "icon": "core",
        "sequence": 0,
        "is_core": True,
        "hidden": False,
        "enabled": True,
    },
    {
        "name": "Integrations",
        "module_name": "integrations",
        "label": "Integrations",
        "application": "Galaxy Core",
        "description": "Integration adapters (reserved for later parts).",
        "icon": "plug",
        "sequence": 10,
        "is_core": True,
        "hidden": True,
        "enabled": True,
    },
]


def _fields(rows):
    """Build the __DocField rows.  idx is positional."""
    out = []
    for idx, row in enumerate(rows):
        item = dict(row)
        item.setdefault("idx", idx)
        out.append(item)
    return out


def _app_field(fieldname: str, label: str, fieldtype: str = "Data",
               **kw) -> dict:
    item = {"fieldname": fieldname, "label": label, "fieldtype": fieldtype}
    item.update(kw)
    return item


# ---------------------------------------------------------------------------
# Application fields
# ---------------------------------------------------------------------------
APPLICATION_FIELDS = _fields([
    _app_field("app_name", "App Name", "Data", required=True,
               immutable=True, searchable=True, in_list_view=True),
    _app_field("label", "Label", "Data", required=True, in_list_view=True),
    _app_field("version", "Version", "Data", required=True, in_list_view=True),
    _app_field("publisher", "Publisher", "Data", in_list_view=True),
    _app_field("description", "Description", "Text"),
    _app_field("package_name", "Package Name", "Data"),
    _app_field("source_type", "Source Type", "Select",
               options="package\ngit\nlocal", default="package"),
    _app_field("source_path", "Source Path", "Data"),
    _app_field("manifest_version", "Manifest Version", "Data"),
    _app_field("framework_version_min", "Framework Min Version", "Data"),
    _app_field("framework_version_max", "Framework Max Version", "Data"),
    _app_field("is_core", "Is Core", "Check", default=0),
    _app_field("enabled", "Enabled", "Check", default=1),
    _app_field("installed", "Installed", "Check", default=0),
    _app_field("installed_version", "Installed Version", "Data"),
    _app_field("installed_at", "Installed At", "Datetime"),
    _app_field("metadata_hash", "Metadata Hash", "Data", read_only=True),
])

# ---------------------------------------------------------------------------
# Module Def fields
# ---------------------------------------------------------------------------
MODULE_DEF_FIELDS = _fields([
    _app_field("module_name", "Module Name", "Data", required=True,
               in_list_view=True),
    _app_field("label", "Label", "Data", required=True, in_list_view=True),
    _app_field("application", "Application", "Link", options="Application",
               required=True, in_list_view=True),
    _app_field("description", "Description", "Text"),
    _app_field("icon", "Icon", "Data"),
    _app_field("sequence", "Sequence", "Int", default=0),
    _app_field("is_core", "Is Core", "Check", default=0),
    _app_field("hidden", "Hidden", "Check", default=0),
    _app_field("enabled", "Enabled", "Check", default=1),
])

# ---------------------------------------------------------------------------
# DocType fields
# ---------------------------------------------------------------------------
DOCTYPE_FIELDS = _fields([
    _app_field("identity_tab", "Identity", "Tab Break"),
    _app_field("identity_section", "Identity", "Section Break"),
    _app_field("label", "Label", "Data", required=True, in_list_view=True),
    _app_field("application", "Application", "Link", options="Application",
               in_list_view=True),
    _app_field("module", "Module", "Link", options="Module Def",
               in_list_view=True),
    _app_field("namespace", "Namespace", "Data"),
    _app_field("kind", "Kind", "Select",
               options="master\ntransaction\nconfiguration\nchild\nevent\n"
                       "system\nexternal\nvirtual",
               default="master", in_list_view=True),
    _app_field("semantic_type", "Semantic Type", "Data"),
    _app_field("schema_version", "Schema Version", "Int", default=1),
    _app_field("metadata_version", "Metadata Version", "Int", default=1),
    _app_field("storage_mode", "Storage Mode", "Select",
               options="table\nsingle\nvirtual\nexternal", default="table"),
    _app_field("table_name", "Table Name", "Data", read_only=True,
               in_list_view=True),
    _app_field("is_child", "Is Child", "Check", default=0),
    _app_field("is_single", "Is Single", "Check", default=0),
    _app_field("is_virtual", "Is Virtual", "Check", default=0),
    _app_field("is_tree", "Is Tree", "Check", default=0),
    _app_field("storage_connector", "Storage Connector", "Data"),
    _app_field("lifecycle_mode", "Lifecycle Mode", "Select",
               options="simple\ncontrolled\nfinancial\nimmutable_event",
               default="simple"),
    _app_field("is_submittable", "Is Submittable", "Check", default=0),
    _app_field("allow_amend", "Allow Amend", "Check", default=0),
    _app_field("posting_policy", "Posting Policy", "Data"),
    _app_field("cancellation_policy", "Cancellation Policy", "Data"),
    _app_field("deletion_policy", "Deletion Policy", "Select",
               options="restrict\ncascade\nsoft", default="restrict"),
    _app_field("retention_policy", "Retention Policy", "Data"),
    _app_field("identity_strategy", "Identity Strategy", "Select",
               options="uuid\nulid", default="uuid"),
    _app_field("business_name_strategy", "Business Name Strategy", "Select",
               options="manual\nseries\nfield\nexpression\nprovider",
               default="manual"),
    _app_field("business_name_pattern", "Business Name Pattern", "Data"),
    _app_field("business_name_mutable", "Business Name Mutable", "Check",
               default=0),
    _app_field("title_field", "Title Field", "Data"),
    _app_field("image_field", "Image Field", "Data"),
    _app_field("default_sort_field", "Default Sort Field", "Data"),
    _app_field("default_sort_order", "Default Sort Order", "Select",
               options="asc\ndesc", default="asc"),
    _app_field("quick_entry", "Quick Entry", "Check", default=0),
    _app_field("allow_import", "Allow Import", "Check", default=0),
    _app_field("allow_export", "Allow Export", "Check", default=0),
    _app_field("user_cannot_create", "User Cannot Create", "Check", default=0),
    _app_field("allow_copy", "Allow Copy", "Check", default=1),
    _app_field("allow_rename", "Allow Rename", "Check", default=0),
    _app_field("search_fields", "Search Fields", "JSON"),
    _app_field("default_view", "Default View", "Data"),
    _app_field("icon", "Icon", "Data"),
    _app_field("color_token", "Color Token", "Data"),
    _app_field("track_changes", "Track Changes", "Check", default=0),
    _app_field("audit_mode", "Audit Mode", "Select",
               options="disabled\ntrack\naudit", default="disabled"),
    _app_field("revision_mode", "Revision Mode", "Select",
               options="none\nversioned", default="none"),
    _app_field("api_exposure", "API Exposure", "Select",
               options="private\nauthenticated\npublic", default="private"),
    _app_field("portal_exposure", "Portal Exposure", "Select",
               options="private\nauthenticated\npublic", default="private"),
    _app_field("allow_guest_read", "Allow Guest Read", "Check", default=0),
    _app_field("allow_guest_create", "Allow Guest Create", "Check", default=0),
    _app_field("metadata_tab", "Metadata", "Tab Break"),
    _app_field("metadata_section", "Owned Collections", "Section Break"),
    _app_field("fields", "Fields", "Table", child_doctype="DocField"),
    _app_field("permissions", "Permissions", "Table", child_doctype="DocPerm"),
    _app_field("actions", "Actions", "Table", child_doctype="DocAction"),
    _app_field("links", "Links", "Table", child_doctype="DocLink"),
    _app_field("states", "States", "Table", child_doctype="DocState"),
    _app_field("views", "Views", "Table", child_doctype="DocView"),
    _app_field("indexes", "Indexes", "Table", child_doctype="DocIndex"),
    _app_field("constraints", "Constraints", "Table",
               child_doctype="DocConstraint"),
])

# ---------------------------------------------------------------------------
# DocField fields
# ---------------------------------------------------------------------------
DOCFIELD_FIELDS = _fields([
    _app_field("fieldname", "Fieldname", "Data", required=True,
               in_list_view=True),
    _app_field("label", "Label", "Data", required=True, in_list_view=True),
    _app_field("fieldtype", "Field Type", "Select",
               options="Data\nSmall Text\nLong Text\nText\nMarkdown\nCode\n"
                       "Email\nPhone\nURL\nColor\nInt\nBigInt\nFloat\nDecimal\n"
                       "Currency\nPercent\nRating\nDuration\nCheck\nDate\nTime\n"
                       "Datetime\nSelect\nMulti Select\nLink\nDynamic Link\n"
                        "Table\nTable MultiSelect\nJSON\nAttach\nAttach Image\n"
                        "Secret\nTab Break\n"
                       "Section Break\nColumn Break\nHeading\nHTML\nButton\n"
                       "Fold\nSpacer\nImage Display",
               required=True, in_list_view=True),
    _app_field("required", "Required", "Check", default=0),
    _app_field("nullable", "Nullable", "Check", default=1),
    _app_field("unique", "Unique", "Check", default=0),
    _app_field("indexed", "Indexed", "Check", default=0),
    _app_field("default", "Default", "Data"),
    _app_field("length", "Length", "Int"),
    _app_field("precision", "Precision", "Int"),
    _app_field("scale", "Scale", "Int"),
    _app_field("read_only", "Read Only", "Check", default=0),
    _app_field("immutable", "Immutable", "Check", default=0),
    _app_field("hidden", "Hidden", "Check", default=0),
    _app_field("sensitive", "Sensitive", "Check", default=0),
    _app_field("searchable", "Searchable", "Check", default=0),
    _app_field("sortable", "Sortable", "Check", default=0),
    _app_field("filterable", "Filterable", "Check", default=0),
    _app_field("in_list_view", "In List View", "Check", default=0),
    _app_field("options", "Options", "Text"),
    _app_field("relation_target", "Relation Target", "Link",
               options="DocType"),
    _app_field("dynamic_link_source", "Dynamic Link Source", "Data"),
    _app_field("child_doctype", "Child DocType", "Link", options="DocType"),
    _app_field("depends_on", "Depends On", "Data"),
    _app_field("visible_when", "Visible When", "Data"),
    _app_field("required_when", "Required When", "Data"),
    _app_field("read_only_when", "Read Only When", "Data"),
    _app_field("permission_level", "Permission Level", "Select",
               options="read\nwrite\nadmin", default="read"),
    _app_field("masking_policy", "Masking Policy", "Data"),
    _app_field("component", "Component", "Data"),
    _app_field("placeholder", "Placeholder", "Data"),
    _app_field("help_text", "Help Text", "Text"),
    _app_field("description", "Description", "Text"),
    _app_field("width", "Width", "Data"),
    _app_field("columns", "Columns", "Int"),
    _app_field("presentation_options", "Presentation Options", "JSON"),
    _app_field("is_system", "Is System", "Check", default=0),
    # Frappe 16 properties synced with kernel migrations v12 & v14
    _app_field("fetch_from", "Fetch From", "Data"),
    _app_field("fetch_if_empty", "Fetch If Empty", "Check", default=0),
    _app_field("mandatory_depends_on", "Mandatory Depends On", "Data"),
    _app_field("read_only_depends_on", "Read Only Depends On", "Data"),
    _app_field("ignore_user_permissions", "Ignore User Permissions", "Check", default=0),
    _app_field("allow_on_submit", "Allow On Submit", "Check", default=0),
    _app_field("translatable", "Translatable", "Check", default=0),
    _app_field("set_only_once", "Set Only Once", "Check", default=0),
    _app_field("no_copy", "No Copy", "Check", default=0),
    _app_field("print_hide", "Print Hide", "Check", default=0),
    _app_field("report_hide", "Report Hide", "Check", default=0),
    _app_field("in_standard_filter", "In Standard Filter", "Check", default=0),
    _app_field("in_global_search", "In Global Search", "Check", default=0),
    _app_field("bold", "Bold", "Check", default=0),
    _app_field("allow_in_quick_entry", "Allow In Quick Entry", "Check", default=0),
    _app_field("allow_bulk_edit", "Allow Bulk Edit", "Check", default=0),
    _app_field("link_filters", "Link Filters", "Text"),
])

# ---------------------------------------------------------------------------
# Metadata Version fields
# ---------------------------------------------------------------------------
METADATA_VERSION_FIELDS = _fields([
    _app_field("doctype", "DocType", "Link", options="DocType", required=True),
    _app_field("metadata_version", "Metadata Version", "Int", required=True,
               default=1),
    _app_field("standard_version", "Standard Version", "Int", required=True,
               default=1),
    _app_field("metadata_hash", "Metadata Hash", "Data", read_only=True,
               required=True),
    _app_field("schema_hash", "Schema Hash", "Data", read_only=True),
    _app_field("ui_hash", "UI Hash", "Data", read_only=True),
    _app_field("permission_hash", "Permission Hash", "Data", read_only=True),
    _app_field("customization_version", "Customization Version", "Int",
               default=0),
    _app_field("source_app", "Source App", "Data", read_only=True),
    _app_field("source_app_version", "Source App Version", "Data",
               read_only=True),
    _app_field("compiled_at", "Compiled At", "Datetime", read_only=True),
    _app_field("installed_at", "Installed At", "Datetime", read_only=True),
])

# ---------------------------------------------------------------------------
# DocType aggregate child models. Envelope fields are compiler-injected.
# ---------------------------------------------------------------------------
DOCPERM_FIELDS = _fields([
    _app_field("role", "Role", "Data", required=True, in_list_view=True),
    _app_field("permission_level", "Permission Level", "Select",
               options="read\nwrite\nadmin", default="read"),
    *[_app_field(action, action.replace("_", " ").title(), "Check", default=0)
      for action in ("read", "write", "create", "delete", "submit", "cancel",
                     "amend", "export", "import", "share", "print")],
    _app_field("if_owner", "If Owner", "Check", default=0),
    _app_field("condition", "Condition", "Data"),
])

DOCACTION_FIELDS = _fields([
    _app_field("action_name", "Action Name", "Data", required=True),
    _app_field("label", "Label", "Data", required=True),
    _app_field("action_type", "Action Type", "Select",
               options="server\nclient\nworkflow\nurl", default="server"),
    _app_field("handler", "Handler", "Data"),
    _app_field("method", "Method", "Data"),
    _app_field("endpoint", "Endpoint", "Data"),
    _app_field("confirmation_message", "Confirmation Message", "Text"),
    _app_field("condition", "Condition", "Data"),
    _app_field("enabled", "Enabled", "Check", default=1),
])

DOCLINK_FIELDS = _fields([
    _app_field("link_doctype", "Link DocType", "Link", options="DocType",
               required=True),
    _app_field("link_fieldname", "Link Fieldname", "Data", required=True),
    _app_field("label", "Label", "Data"),
    _app_field("group_label", "Group Label", "Data"),
    _app_field("condition", "Condition", "Data"),
])

DOCSTATE_FIELDS = _fields([
    _app_field("state", "State", "Data", required=True),
    _app_field("label", "Label", "Data", required=True),
    _app_field("target_docstatus", "Target DocStatus", "Int"),
    _app_field("color", "Color", "Color"),
    _app_field("is_initial", "Is Initial", "Check", default=0),
    _app_field("is_terminal", "Is Terminal", "Check", default=0),
])

DOCVIEW_FIELDS = _fields([
    _app_field("view_name", "View Name", "Data", required=True),
    _app_field("label", "Label", "Data", required=True),
    _app_field("view_type", "View Type", "Select",
               options="list\nform\ntree\nreport\ncalendar\nkanban\n"
                       "dashboard\nsingle", required=True),
    _app_field("config", "Config", "JSON"),
    _app_field("is_default", "Is Default", "Check", default=0),
    _app_field("enabled", "Enabled", "Check", default=1),
])

DOCINDEX_FIELDS = _fields([
    _app_field("index_name", "Index Name", "Data", required=True),
    _app_field("fields", "Fields", "JSON", required=True),
    _app_field("unique", "Unique", "Check", default=0),
    _app_field("index_type", "Index Type", "Select",
               options="btree\nhash\ngin\ngist\nfulltext", default="btree"),
    _app_field("condition", "Condition", "Data"),
    _app_field("enabled", "Enabled", "Check", default=1),
])

DOCCONSTRAINT_FIELDS = _fields([
    _app_field("constraint_name", "Constraint Name", "Data", required=True),
    _app_field("constraint_type", "Constraint Type", "Select",
               options="check\nunique\nforeign_key", required=True),
    _app_field("fields", "Fields", "JSON"),
    _app_field("expression", "Expression", "Data"),
    _app_field("reference_doctype", "Reference DocType", "Link",
               options="DocType"),
    _app_field("reference_fields", "Reference Fields", "JSON"),
    _app_field("on_delete", "On Delete", "Select",
               options="restrict\ncascade\nset_null\nno_action"),
    _app_field("on_update", "On Update", "Select",
               options="restrict\ncascade\nset_null\nno_action"),
    _app_field("enabled", "Enabled", "Check", default=1),
])

# ---------------------------------------------------------------------------
# Migration Record fields
# ---------------------------------------------------------------------------
MIGRATION_RECORD_FIELDS = _fields([
    _app_field("migration_id", "Migration ID", "Data", read_only=True,
               required=True),
    _app_field("site", "Site", "Data", required=True),
    _app_field("application", "Application", "Link", options="Application"),
    _app_field("application_version", "Application Version", "Data"),
    _app_field("doctype", "DocType", "Link", options="DocType"),
    _app_field("metadata_hash_before", "Metadata Hash Before", "Data",
               read_only=True),
    _app_field("metadata_hash_after", "Metadata Hash After", "Data",
               read_only=True),
    _app_field("schema_hash_before", "Schema Hash Before", "Data",
               read_only=True),
    _app_field("schema_hash_after", "Schema Hash After", "Data",
               read_only=True),
    _app_field("plan_hash", "Plan Hash", "Data", read_only=True),
    _app_field("operations_json", "Operations JSON", "JSON", read_only=True),
    _app_field("risk_level", "Risk Level", "Select", options="A\nB\nC",
               default="A"),
    _app_field("approval_required", "Approval Required", "Check", default=0),
    _app_field("approved_by", "Approved By", "Data"),
    _app_field("approved_at", "Approved At", "Datetime"),
    _app_field("executed_by", "Executed By", "Data"),
    _app_field("executed_at", "Executed At", "Datetime"),
    _app_field("status", "Status", "Select",
               options="metadata_draft\npending\napproved\napplying\napplied\n"
                       "failed\nsuperseded",
               default="pending"),
    _app_field("started_at", "Started At", "Datetime"),
    _app_field("finished_at", "Finished At", "Datetime"),
    _app_field("error_code", "Error Code", "Data"),
    _app_field("error_message", "Error Message", "Text"),
    _app_field("backup_reference", "Backup Reference", "Data"),
    _app_field("request_id", "Request ID", "Data"),
])


def _docfield_rows(doctype: str, fields: list[dict]) -> list[dict]:
    del doctype
    return [dict(field) for field in fields]


CORE_CHILD_MODELS = (
    ("DocPerm", "__DocPerm", DOCPERM_FIELDS),
    ("DocAction", "__DocAction", DOCACTION_FIELDS),
    ("DocLink", "__DocLink", DOCLINK_FIELDS),
    ("DocState", "__DocState", DOCSTATE_FIELDS),
    ("DocView", "__DocView", DOCVIEW_FIELDS),
    ("DocIndex", "__DocIndex", DOCINDEX_FIELDS),
    ("DocConstraint", "__DocConstraint", DOCCONSTRAINT_FIELDS),
)


def _child_doctype(name: str, table_name: str, fields: list[dict]) -> dict:
    return {
        "name": name,
        "label": name,
        "application": "Galaxy Core",
        "module": "Core",
        "kind": "child",
        "storage_mode": "table",
        "table_name": table_name,
        "is_child": True,
        "is_core": True,
        "fields": _docfield_rows(name, fields),
    }


def build_core_metadata() -> dict:
    """Assemble the full canonical metadata payload for Galaxy Core."""
    return {
        "applications": APPLICATIONS,
        "modules": MODULES,
        "doctypes": [
            {
                "name": "Application",
                "label": "Application",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Application",
                "is_core": True,
                "track_changes": True,
                "audit_mode": "audit",
                "api_exposure": "authenticated",
                "fields": _docfield_rows("Application", APPLICATION_FIELDS),
            },
            {
                "name": "Module Def",
                "label": "Module Def",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Module Def",
                "is_core": True,
                "track_changes": True,
                "fields": _docfield_rows("Module Def", MODULE_DEF_FIELDS),
            },
            {
                "name": "DocType",
                "label": "DocType",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__DocType",
                "is_core": True,
                "track_changes": True,
                "audit_mode": "audit",
                "title_field": "label",
                "default_sort_field": "name",
                "fields": _docfield_rows("DocType", DOCTYPE_FIELDS),
            },
            {
                "name": "DocField",
                "label": "DocField",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__DocField",
                "is_core": True,
                "track_changes": True,
                "audit_mode": "audit",
                "is_child": True,
                "fields": _docfield_rows("DocField", DOCFIELD_FIELDS),
            },
            *[
                _child_doctype(name, table_name, fields)
                for name, table_name, fields in CORE_CHILD_MODELS
            ],
            {
                "name": "Metadata Version",
                "label": "Metadata Version",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Metadata Version",
                "is_core": True,
                "fields": _docfield_rows("Metadata Version",
                                         METADATA_VERSION_FIELDS),
            },
            {
                "name": "Migration Record",
                "label": "Migration Record",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Migration Record",
                "is_core": True,
                "audit_mode": "audit",
                "fields": _docfield_rows("Migration Record",
                                         MIGRATION_RECORD_FIELDS),
            },
            {
                "name": "Role",
                "label": "Role",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "master",
                "storage_mode": "table",
                "table_name": "__Role",
                "is_core": True,
                "title_field": "name",
                "default_sort_field": "name",
                "fields": _docfield_rows("Role", _fields([
                    _app_field("description", "Description", "Small Text", in_list_view=True),
                    _app_field("is_builtin", "Is Built-in", "Check", default=0, read_only=True, in_list_view=True),
                    _app_field("desk_access", "Desk Access", "Check", default=1, in_list_view=True),
                    _app_field("enabled", "Enabled", "Check", default=1, in_list_view=True),
                ])),
            },
            {
                "name": "User",
                "label": "User",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "master",
                "storage_mode": "table",
                "table_name": "__User",
                "is_core": True,
                "title_field": "full_name",
                "default_sort_field": "name",
                "fields": _docfield_rows("User", _fields([
                    _app_field("full_name", "Full Name", "Data", in_list_view=True),
                    _app_field("email", "Email", "Email", in_list_view=True),
                    _app_field("password_hash", "Password Hash", "Secret", hidden=True, sensitive=True, read_only=True),
                    _app_field("enabled", "Enabled", "Check", default=1, in_list_view=True),
                    _app_field("is_administrator", "Is Administrator", "Check", default=0, read_only=True, in_list_view=True),
                    _app_field("last_login_at", "Last Login At", "Datetime", read_only=True),
                ])),
            },
            {
                "name": "Print Format",
                "label": "Print Format",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "master",
                "storage_mode": "table",
                "table_name": "__Print Format",
                "is_core": True,
                "title_field": "name",
                "default_sort_field": "name",
                "fields": _docfield_rows("Print Format", _fields([
                    _app_field("doctype", "DocType", "Link", options="DocType", required=True, in_list_view=True),
                    _app_field("page_size", "Page Size", "Select", options="A4\nLetter\nThermal 80mm", default="A4", in_list_view=True),
                    _app_field("orientation", "Orientation", "Select", options="portrait\nlandscape", default="portrait"),
                    _app_field("is_default", "Is Default", "Check", default=0, in_list_view=True),
                    _app_field("enabled", "Enabled", "Check", default=1, in_list_view=True),
                    _app_field("header_html", "Header HTML", "Code"),
                    _app_field("footer_html", "Footer HTML", "Code"),
                    _app_field("layout_json", "Layout JSON", "JSON"),
                    _app_field("custom_css", "Custom CSS", "Code"),
                ])),
            },
            {
                "name": "User Role",
                "label": "User Role",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__User Role",
                "is_core": True,
                "title_field": "role_name",
                "fields": _docfield_rows("User Role", _fields([
                    _app_field("user_name", "User", "Link", options="User", required=True, in_list_view=True),
                    _app_field("role_name", "Role", "Link", options="Role", required=True, in_list_view=True),
                ])),
            },
            {
                "name": "User Permission",
                "label": "User Permission",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__User Permission",
                "is_core": True,
                "title_field": "for_value",
                "fields": _docfield_rows("User Permission", _fields([
                    _app_field("user_name", "User", "Link", options="User", required=True, in_list_view=True),
                    _app_field("allow_doctype", "Allow DocType", "Link", options="DocType", required=True, in_list_view=True),
                    _app_field("for_value", "For Value", "Data", required=True, in_list_view=True),
                    _app_field("applicable_for", "Applicable For", "Link", options="DocType"),
                    _app_field("apply_to_all_doctypes", "Apply to All DocTypes", "Check", default=1),
                    _app_field("is_default", "Is Default", "Check", default=0),
                    _app_field("hide_descendants", "Hide Descendants", "Check", default=0),
                    _app_field("enabled", "Enabled", "Check", default=1, in_list_view=True),
                ])),
            },
            {
                "name": "Part Registry",
                "label": "Part Registry",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Part Registry",
                "is_core": True,
                "title_field": "title",
                "fields": _docfield_rows("Part Registry", _fields([
                    _app_field("part_id", "Part ID", "Data", required=True, in_list_view=True),
                    _app_field("kind", "Kind", "Data", required=True, in_list_view=True),
                    _app_field("title", "Title", "Data", required=True, in_list_view=True),
                    _app_field("version", "Version", "Data", default="0.1.0", in_list_view=True),
                    _app_field("license", "License", "Data", default="Proprietary"),
                    _app_field("status", "Status", "Data", default="draft", in_list_view=True),
                    _app_field("test_pass_rate", "Test Pass Rate", "Int", default=0, in_list_view=True),
                    _app_field("enabled", "Enabled", "Check", default=0),
                ])),
            },
            {
                "name": "Audit Log",
                "label": "Audit Log",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "log",
                "storage_mode": "table",
                "table_name": "__Audit Log",
                "is_core": True,
                "title_field": "action",
                "fields": _docfield_rows("Audit Log", _fields([
                    _app_field("site_key", "Site Key", "Data", read_only=True),
                    _app_field("actor", "Actor", "Data", read_only=True, in_list_view=True),
                    _app_field("action", "Action", "Data", read_only=True, in_list_view=True),
                    _app_field("doctype", "DocType", "Data", read_only=True, in_list_view=True),
                    _app_field("docname", "DocName", "Data", read_only=True),
                    _app_field("payload_json", "Payload JSON", "JSON", read_only=True),
                    _app_field("previous_hash", "Previous Hash", "Data", read_only=True),
                    _app_field("entry_hash", "Entry Hash", "Data", read_only=True),
                ])),
            },
            {
                "name": "Event Outbox",
                "label": "Event Outbox",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "log",
                "storage_mode": "table",
                "table_name": "__Event Outbox",
                "is_core": True,
                "title_field": "event_type",
                "fields": _docfield_rows("Event Outbox", _fields([
                    _app_field("event_type", "Event Type", "Data", required=True, in_list_view=True),
                    _app_field("aggregate_doctype", "Aggregate DocType", "Data", in_list_view=True),
                    _app_field("aggregate_id", "Aggregate ID", "Data"),
                    _app_field("actor", "Actor", "Data", in_list_view=True),
                    _app_field("status", "Status", "Data", default="pending", in_list_view=True),
                    _app_field("attempts", "Attempts", "Int", default=0),
                    _app_field("last_error", "Last Error", "Small Text"),
                ])),
            },
            {
                "name": "Custom Field",
                "label": "Custom Field",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Custom Field",
                "is_core": True,
                "title_field": "label",
                "fields": _docfield_rows("Custom Field", _fields([
                    _app_field("target_doctype", "Target DocType", "Link", options="DocType", required=True, in_list_view=True),
                    _app_field("fieldname", "Fieldname", "Data", required=True, in_list_view=True),
                    _app_field("label", "Label", "Data", required=True, in_list_view=True),
                    _app_field("fieldtype", "Field Type", "Data", required=True, in_list_view=True),
                    _app_field("insert_after", "Insert After", "Data"),
                    _app_field("options", "Options", "Text"),
                    _app_field("required", "Required", "Check", default=0),
                    _app_field("hidden", "Hidden", "Check", default=0),
                    _app_field("in_list_view", "In List View", "Check", default=0),
                    _app_field("enabled", "Enabled", "Check", default=1, in_list_view=True),
                ])),
            },
            {
                "name": "Property Override",
                "label": "Property Override",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Property Override",
                "is_core": True,
                "title_field": "property",
                "fields": _docfield_rows("Property Override", _fields([
                    _app_field("target_doctype", "Target DocType", "Link", options="DocType", required=True, in_list_view=True),
                    _app_field("fieldname", "Fieldname", "Data", required=True, in_list_view=True),
                    _app_field("property", "Property", "Data", required=True, in_list_view=True),
                    _app_field("property_value", "Property Value", "Text", in_list_view=True),
                    _app_field("enabled", "Enabled", "Check", default=1, in_list_view=True),
                ])),
            },
            {
                "name": "Installed Application",
                "label": "Installed Application",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Installed Application",
                "is_core": True,
                "title_field": "application",
                "fields": _docfield_rows("Installed Application", _fields([
                    _app_field("app_name", "App Name", "Data", required=True, in_list_view=True),
                    _app_field("application", "Application", "Data", required=True, in_list_view=True),
                    _app_field("installed_version", "Installed Version", "Data", required=True, in_list_view=True),
                    _app_field("status", "Status", "Data", default="installed", in_list_view=True),
                    _app_field("enabled", "Enabled", "Check", default=1, in_list_view=True),
                    _app_field("source_path", "Source Path", "Data", read_only=True),
                ])),
            },
            {
                "name": "Metadata Draft",
                "label": "Metadata Draft",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Metadata Draft",
                "is_core": True,
                "title_field": "doctype",
                "fields": _docfield_rows("Metadata Draft", _fields([
                    _app_field("doctype", "DocType", "Link", options="DocType", required=True, in_list_view=True),
                    _app_field("status", "Status", "Data", default="draft", in_list_view=True),
                    _app_field("base_metadata_hash", "Base Metadata Hash", "Data", read_only=True),
                    _app_field("draft_hash", "Draft Hash", "Data", read_only=True),
                ])),
            },
            {
                "name": "Session",
                "label": "Session",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Session",
                "is_core": True,
                "title_field": "user_name",
                "fields": _docfield_rows("Session", _fields([
                    _app_field("token_hash", "Token Hash", "Secret", hidden=True, sensitive=True, read_only=True),
                    _app_field("user_name", "User", "Link", options="User", required=True, in_list_view=True),
                    _app_field("ip_address", "IP Address", "Data", read_only=True, in_list_view=True),
                    _app_field("user_agent", "User Agent", "Small Text", read_only=True),
                    _app_field("expires_at", "Expires At", "Datetime", read_only=True, in_list_view=True),
                    _app_field("revoked_at", "Revoked At", "Datetime", read_only=True, in_list_view=True),
                ])),
            },
            {
                "name": "Job",
                "label": "Job",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "log",
                "storage_mode": "table",
                "table_name": "__Job",
                "is_core": True,
                "title_field": "job_type",
                "fields": _docfield_rows("Job", _fields([
                    _app_field("job_type", "Job Type", "Data", required=True, in_list_view=True),
                    _app_field("idempotency_key", "Idempotency Key", "Data"),
                    _app_field("actor", "Actor", "Data", in_list_view=True),
                    _app_field("status", "Status", "Data", default="queued", in_list_view=True),
                    _app_field("attempts", "Attempts", "Int", default=0),
                    _app_field("max_attempts", "Max Attempts", "Int", default=3),
                    _app_field("last_error", "Last Error", "Small Text"),
                ])),
            },
            {
                "name": "Comment",
                "label": "Comment",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__Comment",
                "is_core": True,
                "title_field": "reference_name",
                "fields": _docfield_rows("Comment", _fields([
                    _app_field("reference_doctype", "Reference DocType", "Data", required=True, in_list_view=True),
                    _app_field("reference_name", "Reference Name", "Data", required=True, in_list_view=True),
                    _app_field("content", "Content", "Text", required=True),
                    _app_field("is_deleted", "Is Deleted", "Check", default=0),
                ])),
            },
            {
                "name": "API Token",
                "label": "API Token",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "system",
                "storage_mode": "table",
                "table_name": "__API Token",
                "is_core": True,
                "title_field": "label",
                "fields": _docfield_rows("API Token", _fields([
                    _app_field("user_name", "User", "Link", options="User", required=True, in_list_view=True),
                    _app_field("label", "Label", "Data", in_list_view=True),
                    _app_field("token_hash", "Token Hash", "Secret", hidden=True, sensitive=True, read_only=True),
                    _app_field("scopes", "Scopes", "Data", default="*", in_list_view=True),
                    _app_field("enabled", "Enabled", "Check", default=1, in_list_view=True),
                    _app_field("last_used_at", "Last Used At", "Datetime", read_only=True),
                    _app_field("expires_at", "Expires At", "Datetime"),
                ])),
            },
            {
                "name": "Error Log",
                "label": "Error Log",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "log",
                "storage_mode": "table",
                "table_name": "__Error Log",
                "is_core": True,
                "title_field": "error_type",
                "fields": _docfield_rows("Error Log", _fields([
                    _app_field("request_id", "Request ID", "Data", read_only=True, in_list_view=True),
                    _app_field("method", "Method", "Data", read_only=True, in_list_view=True),
                    _app_field("path", "Path", "Data", read_only=True, in_list_view=True),
                    _app_field("principal", "Principal", "Data", read_only=True),
                    _app_field("error_type", "Error Type", "Data", read_only=True, in_list_view=True),
                    _app_field("message", "Message", "Text", read_only=True),
                    _app_field("traceback", "Traceback", "Text", read_only=True),
                ])),
            },
            {
                "name": "Email Queue",
                "label": "Email Queue",
                "application": "Galaxy Core",
                "module": "Core",
                "kind": "log",
                "storage_mode": "table",
                "table_name": "__Email Queue",
                "is_core": True,
                "title_field": "subject",
                "fields": _docfield_rows("Email Queue", _fields([
                    _app_field("recipient", "Recipient", "Data", required=True, in_list_view=True),
                    _app_field("sender", "Sender", "Data"),
                    _app_field("subject", "Subject", "Data", required=True, in_list_view=True),
                    _app_field("body", "Body", "Text", required=True),
                    _app_field("reference_doctype", "Reference DocType", "Data"),
                    _app_field("reference_name", "Reference Name", "Data"),
                    _app_field("status", "Status", "Data", default="queued", in_list_view=True),
                    _app_field("attempts", "Attempts", "Int", default=0),
                    _app_field("max_attempts", "Max Attempts", "Int", default=3),
                    _app_field("last_error", "Last Error", "Text"),
                    _app_field("sent_at", "Sent At", "Datetime", read_only=True),
                ])),
            },
        ],
    }


CORE_METADATA = build_core_metadata()
