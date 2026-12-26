"""Validated fixture planning and transactional PostgreSQL synchronization."""

from __future__ import annotations

import json
import uuid
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from galaxy.app_runtime.models import AppManifest
from galaxy.config import SiteIdentity
from galaxy.database import assert_connection_identity
from galaxy.document import DocumentContext, DocumentService
from galaxy.fixtures.models import (
    FixtureItem,
    FixtureOperation,
    FixturePlan,
    FixtureRule,
    FixtureSet,
    FixtureSyncResult,
    thaw,
)
from galaxy.fixtures.parser import (
    canonical_hash,
    canonical_json,
    dump_fixture,
    fixture_set_payload,
    parse_fixture,
)
from galaxy.model.compiler import CompiledMetaBundle
from galaxy.model.meta_service import MetaContext, MetaService


class FixtureError(RuntimeError):
    """Base controlled fixture failure."""


class FixtureValidationError(FixtureError):
    """Fixture metadata or content violates fixture policy."""


class StaleFixturePlanError(FixtureError):
    """The submitted plan no longer matches fixture or database state."""


_FORBIDDEN_FIELD_TERMS = {
    "password", "password_hash", "hash", "secret", "secret_plaintext",
    "token", "access_token", "refresh_token", "api_key", "private_key",
    "otp", "otp_secret", "ciphertext", "file_content", "content_blob",
}
_FORBIDDEN_KINDS = {
    "transaction", "business_transaction", "ledger", "ledger_entry",
    "accounting_transaction", "operation_history",
}
_FORBIDDEN_DOCTYPE_TERMS = (
    "session", "otp", "managed secret", "audit log", "audit trail",
    "security log", "security event", "migration record", "migration history",
    "app operation", "app install history", "operation history", "ledger",
    "sales invoice", "purchase invoice", "payment entry", "stock entry",
)


@dataclass
class FixtureService:
    conn: psycopg.Connection
    identity: SiteIdentity
    meta_service: MetaService | None = None
    candidate_bundles: dict[str, CompiledMetaBundle] | None = None
    clock: Any = lambda: datetime.now(UTC)
    _plans: dict[tuple[str, str], tuple[str, FixtureSet]] = field(
        default_factory=dict, init=False, repr=False
    )
    document_service: DocumentService = field(init=False, repr=False)

    def __post_init__(self) -> None:
        assert_connection_identity(self.conn, self.identity, require_kernel=True)
        if self.meta_service is None:
            self.meta_service = MetaService(self.conn, self.identity)
        if self.meta_service.identity != self.identity:
            raise FixtureError("FixtureService and MetaService identities do not match")
        self.document_service = DocumentService(
            self.conn, self.identity, _FixtureMetaGateway(self)
        )

    def load_selected(self, app_path: str | Path, manifest: AppManifest) -> tuple[FixtureSet, ...]:
        root = Path(app_path).resolve(strict=True)
        selected: list[FixtureSet] = []
        for relative in manifest.fixture_sets:
            posix = PurePosixPath(relative)
            if not posix.parts or posix.parts[0] != "fixtures" or posix.suffix != ".json":
                raise FixtureValidationError(
                    f"fixture_sets entry must be a JSON file under fixtures/: {relative}"
                )
            path = (root / Path(*posix.parts)).resolve(strict=True)
            try:
                path.relative_to(root / "fixtures")
            except ValueError:
                raise FixtureValidationError(f"fixture path escapes fixtures/: {relative}") from None
            selected.append(self.validate(parse_fixture(path)))
        names = [item.name for item in selected]
        if len(names) != len(set(names)):
            raise FixtureValidationError("manifest selects duplicate fixture set names")
        return tuple(selected)

    def validate(self, fixture_set: FixtureSet) -> FixtureSet:
        for rule in fixture_set.rules:
            if rule.include_children:
                raise FixtureValidationError(
                    f"{rule.doctype}: include_children requires DocumentService child support"
                )
            try:
                bundle = self._meta(rule.doctype)
            except KeyError as exc:
                raise FixtureValidationError(str(exc)) from exc
            self._validate_bundle(bundle)
            allowed = {
                name for name in bundle.writable_fields
                if bundle.field_map[name].creates_column
                and not bundle.field_map[name].sensitive
                and not self._forbidden_field(name)
            }
            referenced = set(rule.fields) | set(rule.identity_key) | set(rule.filters)
            rejected = referenced - allowed
            if rejected:
                raise FixtureValidationError(
                    f"{rule.doctype}: fields must be declared writable and non-sensitive: "
                    f"{sorted(rejected)}"
                )
            if bundle.storage_mode != "table" or not bundle.table_name:
                raise FixtureValidationError(f"{rule.doctype}: fixtures require table storage")
            for item in rule.items:
                for key, value in rule.filters.items():
                    if key in item.values and item.values[key] != value:
                        raise FixtureValidationError(
                            f"{rule.doctype}: item does not satisfy rule filter {key!r}"
                        )
        return fixture_set

    def preview(self, application: str, fixture_set: FixtureSet) -> FixturePlan:
        plan = self._build_plan(application, fixture_set)
        self._plans[(self.identity.fingerprint, plan.plan_hash)] = (
            application,
            fixture_set,
        )
        return plan

    def _build_plan(self, application: str, fixture_set: FixtureSet) -> FixturePlan:
        self.validate(fixture_set)
        operations: list[FixtureOperation] = []
        for rule in fixture_set.rules:
            operations.extend(self._preview_rule(application, fixture_set, rule))
        operations.sort(key=self._operation_sort_key)
        payload = {
            "site_fingerprint": self.identity.fingerprint,
            "application": application,
            "fixture_set": fixture_set.name,
            "fixture_version": fixture_set.version,
            "fixture_hash": fixture_set.fixture_hash,
            "operations": [self._operation_payload(item) for item in operations],
        }
        return FixturePlan(
            self.identity.fingerprint, application, fixture_set.name, fixture_set.version,
            fixture_set.fixture_hash, canonical_hash(payload), tuple(operations),
        )

    def sync(
        self,
        application: str,
        fixture_set: FixtureSet,
        plan_hash: str,
        *,
        executed_by: str = "Administrator",
        manage_transaction: bool = True,
        operation_id: str | None = None,
    ) -> FixtureSyncResult:
        key = (self.identity.fingerprint, plan_hash)
        known = self._plans.get(key)
        if known is None or known != (application, fixture_set):
            raise StaleFixturePlanError("unknown fixture plan hash")

        sync_id = str(uuid.uuid4())
        counts = {"created": 0, "updated": 0, "deleted": 0, "skipped": 0, "conflicts": 0}
        current: FixturePlan | None = None
        status = "applied"
        try:
            transaction = self.conn.transaction() if manage_transaction else nullcontext()
            with transaction:
                current = self._build_plan(application, fixture_set)
                if current.plan_hash != plan_hash:
                    raise StaleFixturePlanError(
                        "fixture source or database state changed after preview"
                    )
                conflicts = [
                    item for item in current.operations if item.action == "conflict"
                ]
                status = "conflict" if conflicts else "applied"
                if not conflicts:
                    for operation in current.operations:
                        self._apply_operation(
                            application, fixture_set, operation, sync_id, counts,
                        )
                else:
                    counts["conflicts"] = len(conflicts)
                    counts["skipped"] = len(current.operations) - len(conflicts)
                self._record_sync(
                    sync_id, application, fixture_set, current, status,
                    executed_by, counts, None,
                    operation_id,
                )
        except StaleFixturePlanError:
            self._plans.pop(key, None)
            raise
        except Exception as exc:
            failed = {key: 0 for key in counts}
            if current is None:
                self._plans.pop(key, None)
                raise FixtureError(f"fixture sync failed: {exc}") from exc
            if manage_transaction:
                with self.conn.transaction():
                    self._record_sync(
                        sync_id, application, fixture_set, current, "failed",
                        executed_by, failed, str(exc),
                        operation_id,
                    )
            self._plans.pop(key, None)
            raise FixtureError(f"fixture sync failed: {exc}") from exc
        self._plans.pop(key, None)
        return FixtureSyncResult(
            sync_id=sync_id, plan_hash=plan_hash, status=status, **counts,
        )

    def export(self, fixture_set: FixtureSet) -> str:
        self.validate(fixture_set)
        rules: list[FixtureRule] = []
        for rule in fixture_set.rules:
            bundle = self._meta(rule.doctype)
            rows = self._select_filtered(bundle, rule)
            items = tuple(
                FixtureItem(
                    identity={key: row[key] for key in rule.identity_key},
                    values={key: row[key] for key in rule.fields},
                    item_hash=canonical_hash({key: row[key] for key in rule.fields}),
                )
                for row in rows
            )
            rules.append(FixtureRule(
                rule.doctype, rule.filters, rule.fields, rule.identity_key,
                rule.sync_mode, rule.order, False, items,
            ))
        payload = fixture_set_payload(fixture_set.name, fixture_set.version, tuple(rules))
        exported = FixtureSet(
            1, fixture_set.name, fixture_set.version, tuple(rules), canonical_hash(payload),
        )
        return dump_fixture(exported)

    def _validate_bundle(self, bundle: CompiledMetaBundle) -> None:
        lowered = bundle.doctype.casefold()
        kind = bundle.kind.casefold().replace("-", "_").replace(" ", "_")
        if kind in _FORBIDDEN_KINDS or any(term in lowered for term in _FORBIDDEN_DOCTYPE_TERMS):
            raise FixtureValidationError(f"{bundle.doctype}: forbidden fixture category")

    @staticmethod
    def _forbidden_field(fieldname: str) -> bool:
        lowered = fieldname.casefold()
        return lowered in _FORBIDDEN_FIELD_TERMS or any(
            term in lowered for term in ("password", "token", "secret", "private_key")
        )

    @staticmethod
    def _rule_key(rule: FixtureRule) -> str:
        return f"{rule.order}:{rule.doctype}"

    def _preview_rule(
        self, application: str, fixture_set: FixtureSet, rule: FixtureRule,
    ) -> list[FixtureOperation]:
        bundle = self._meta(rule.doctype)
        key = self._rule_key(rule)
        desired_hashes: set[str] = set()
        operations: list[FixtureOperation] = []
        for item in rule.items:
            identity_hash = canonical_hash(dict(item.identity))
            desired_hashes.add(identity_hash)
            row = self._select_identity(bundle, rule, item.identity)
            state = self._state(application, fixture_set.name, key, identity_hash)
            current_hash = self._row_hash(row, rule.fields) if row else None
            if state and row and current_hash != state["applied_hash"]:
                action, reason = "conflict", "tracked record diverged locally"
            elif state and row and state["item_hash"] == item.item_hash:
                action, reason = "skip", "already identical"
            elif row is None:
                if rule.sync_mode == "update_existing":
                    action, reason = "skip", "record does not exist"
                else:
                    action, reason = "create", None
            elif current_hash == item.item_hash:
                action, reason = "skip", "already identical"
            elif rule.sync_mode == "create_only":
                action, reason = "skip", "create_only preserves existing record"
            else:
                action, reason = "update", None
            operations.append(FixtureOperation(
                action, key, rule.doctype, item.identity, item.item_hash,
                current_hash, reason,
            ))

        if rule.sync_mode == "protected_replace":
            for state in self._states(application, fixture_set.name, key):
                if state["identity_hash"] in desired_hashes:
                    continue
                identity = json.loads(state["identity_json"])
                row = self._select_identity(bundle, rule, identity)
                current_hash = self._row_hash(row, rule.fields) if row else None
                if row and current_hash != state["applied_hash"]:
                    action, reason = "conflict", "tracked stale record diverged locally"
                elif row:
                    action, reason = "delete", None
                else:
                    action, reason = "forget", "tracked record already absent"
                operations.append(FixtureOperation(
                    action, key, rule.doctype, identity, state["item_hash"],
                    current_hash, reason,
                ))
        return operations

    def _select_identity(
        self, bundle: CompiledMetaBundle, rule: FixtureRule, identity: Any,
    ) -> dict[str, Any] | None:
        columns = tuple(dict.fromkeys(("id", "name", *rule.fields, *rule.identity_key)))
        statement = sql.SQL("SELECT {} FROM {} WHERE {} LIMIT 2").format(
            sql.SQL(", ").join(sql.Identifier(name) for name in columns),
            sql.Identifier(bundle.table_name),
            sql.SQL(" AND ").join(
                sql.SQL("{} = %s").format(sql.Identifier(name))
                for name in rule.identity_key
            ),
        )
        rows = self.conn.execute(
            statement,
            tuple(
                self._db_value(bundle, name, identity[name])
                for name in rule.identity_key
            ),
        ).fetchall()
        if len(rows) > 1:
            raise FixtureValidationError(
                f"{rule.doctype}: identity_key does not uniquely identify a record"
            )
        return rows[0] if rows else None

    def _select_filtered(self, bundle: CompiledMetaBundle, rule: FixtureRule) -> list[dict[str, Any]]:
        statement = sql.SQL("SELECT {} FROM {}").format(
            sql.SQL(", ").join(sql.Identifier(name) for name in rule.fields),
            sql.Identifier(bundle.table_name),
        )
        params: list[Any] = []
        if rule.filters:
            clauses = []
            for name in sorted(rule.filters):
                value = rule.filters[name]
                if value is None:
                    clauses.append(sql.SQL("{} IS NULL").format(sql.Identifier(name)))
                else:
                    clauses.append(sql.SQL("{} = %s").format(sql.Identifier(name)))
                    params.append(self._db_value(bundle, name, value))
            statement += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(clauses)
        statement += sql.SQL(" ORDER BY ") + sql.SQL(", ").join(
            sql.Identifier(name) for name in rule.identity_key
        )
        return self.conn.execute(statement, tuple(params)).fetchall()

    @staticmethod
    def _row_hash(row: dict[str, Any], fields: tuple[str, ...]) -> str:
        return canonical_hash({name: row[name] for name in fields})

    @staticmethod
    def _db_value(bundle: CompiledMetaBundle, fieldname: str, value: Any) -> Any:
        if bundle.field_map[fieldname].fieldtype == "JSON" and value is not None:
            return Jsonb(thaw(value))
        return thaw(value)

    def _state(self, application: str, fixture_set: str, rule_key: str, identity_hash: str):
        return self.conn.execute(
            'SELECT * FROM "__Fixture Item State" WHERE application = %s '
            'AND fixture_set = %s AND rule_key = %s AND identity_hash = %s',
            (application, fixture_set, rule_key, identity_hash),
        ).fetchone()

    def _states(self, application: str, fixture_set: str, rule_key: str):
        return self.conn.execute(
            'SELECT * FROM "__Fixture Item State" WHERE application = %s '
            'AND fixture_set = %s AND rule_key = %s ORDER BY identity_hash',
            (application, fixture_set, rule_key),
        ).fetchall()

    def _apply_operation(
        self, application: str, fixture_set: FixtureSet,
        operation: FixtureOperation, sync_id: str, counts: dict[str, int],
    ) -> None:
        rule = next(rule for rule in fixture_set.rules if self._rule_key(rule) == operation.rule_key)
        bundle = self._meta(rule.doctype)
        item = next(
            (item for item in rule.items if dict(item.identity) == dict(operation.identity)), None,
        )
        if operation.action == "skip":
            counts["skipped"] += 1
            return
        identity_hash = canonical_hash(dict(operation.identity))
        if operation.action in {"delete", "forget"}:
            if operation.action == "delete":
                row = self._select_identity(bundle, rule, operation.identity)
                if row is not None:
                    self.document_service.delete(
                        self._document_context(), rule.doctype,
                        row.get("id") or row["name"], policy="hard",
                    )
                counts["deleted"] += 1
            else:
                counts["skipped"] += 1
            self._delete_state(application, fixture_set.name, operation.rule_key, identity_hash)
            return
        if item is None:
            raise FixtureError("planned item is absent from fixture source")
        if operation.action == "create":
            self.document_service.create(
                self._document_context(), rule.doctype, thaw(item.values),
            )
            counts["created"] += 1
        elif operation.action == "update":
            row = self._select_identity(bundle, rule, operation.identity)
            if row is None:
                raise FixtureError("fixture record disappeared before update")
            self.document_service.update(
                self._document_context(), rule.doctype,
                row.get("id") or row["name"], thaw(item.values),
            )
            counts["updated"] += 1
        else:
            raise FixtureError(f"cannot apply fixture action {operation.action!r}")
        applied_row = self._select_identity(bundle, rule, item.identity)
        if applied_row is None:
            raise FixtureError("fixture record disappeared during synchronization")
        self._upsert_state(
            application, fixture_set, operation.rule_key, rule, item,
            identity_hash, self._row_hash(applied_row, rule.fields), sync_id,
        )

    def _upsert_state(
        self, application: str, fixture_set: FixtureSet, rule_key: str,
        rule: FixtureRule, item: FixtureItem, identity_hash: str,
        applied_hash: str, sync_id: str,
    ) -> None:
        self.conn.execute(
            'INSERT INTO "__Fixture Item State" '
            '(application, fixture_set, rule_key, doctype, identity_hash, '
            'identity_json, item_hash, applied_hash, last_sync_id, updated_at) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now()) '
            'ON CONFLICT (application, fixture_set, rule_key, identity_hash) '
            'DO UPDATE SET doctype = EXCLUDED.doctype, '
            'identity_json = EXCLUDED.identity_json, item_hash = EXCLUDED.item_hash, '
            'applied_hash = EXCLUDED.applied_hash, last_sync_id = EXCLUDED.last_sync_id, '
            'updated_at = now()',
            (
                application, fixture_set.name, rule_key, rule.doctype,
                identity_hash, canonical_json(thaw(item.identity)), item.item_hash,
                applied_hash, sync_id,
            ),
        )

    def _delete_state(self, application: str, fixture_set: str, rule_key: str, identity_hash: str):
        self.conn.execute(
            'DELETE FROM "__Fixture Item State" WHERE application = %s '
            'AND fixture_set = %s AND rule_key = %s AND identity_hash = %s',
            (application, fixture_set, rule_key, identity_hash),
        )

    def _record_sync(
        self, sync_id: str, application: str, fixture_set: FixtureSet,
        plan: FixturePlan, status: str, executed_by: str,
        counts: dict[str, int], error: str | None,
        operation_id: str | None,
    ) -> None:
        self.conn.execute(
            'INSERT INTO "__Fixture Sync Record" '
            '(id, application, fixture_set, fixture_version, fixture_hash, '
            'plan_hash, status, operation_count, created_count, updated_count, '
            'deleted_count, skipped_count, conflict_count, operations_json, '
            'error_message, executed_by, started_at, finished_at, operation_id) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, '
            '%s, %s, %s, %s, %s, %s)',
            (
                sync_id, application, fixture_set.name, fixture_set.version,
                fixture_set.fixture_hash, plan.plan_hash, status,
                len(plan.operations), counts["created"], counts["updated"],
                counts["deleted"], counts["skipped"], counts["conflicts"],
                canonical_json({
                    "site_fingerprint": self.identity.fingerprint,
                    "operations": [
                        self._operation_payload(item) for item in plan.operations
                    ],
                }),
                error, executed_by, self.clock(), self.clock(), operation_id,
            ),
        )

    @staticmethod
    def _operation_payload(operation: FixtureOperation) -> dict[str, Any]:
        return {
            "action": operation.action, "rule_key": operation.rule_key,
            "doctype": operation.doctype, "identity": thaw(operation.identity),
            "item_hash": operation.item_hash, "current_hash": operation.current_hash,
            "reason": operation.reason,
        }

    @staticmethod
    def _operation_sort_key(operation: FixtureOperation):
        order = int(operation.rule_key.split(":", 1)[0])
        rank = {"conflict": 0, "delete": 1, "forget": 2, "create": 3, "update": 4, "skip": 5}
        return order, operation.doctype, canonical_json(dict(operation.identity)), rank[operation.action]

    def _meta(self, doctype: str) -> CompiledMetaBundle:
        if self.candidate_bundles and doctype in self.candidate_bundles:
            return self.candidate_bundles[doctype]
        return self.meta_service.get_meta(doctype)

    def _document_context(self) -> DocumentContext:
        return DocumentContext(
            self.identity.site_key,
            self.identity.fingerprint,
            principal="Administrator",
            system=True,
        )


class _FixtureMetaGateway:
    """Expose candidate bundles without assembling alternate metadata."""

    def __init__(self, service: FixtureService) -> None:
        self.service = service
        self.registry = service.meta_service.registry
        self.identity = service.identity

    def get_meta(self, context_or_doctype, doctype=None):
        if isinstance(context_or_doctype, MetaContext):
            self.service.meta_service._validated_context(context_or_doctype)
        name = doctype if doctype is not None else context_or_doctype
        return self.service._meta(name)
