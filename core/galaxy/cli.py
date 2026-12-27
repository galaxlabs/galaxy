"""Command-line interface (sections 44-45).

CLI and the Web Console must share the same services.  In this
foundation layer the shared services are bootstrap, doctor, and
metadata compile/status.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

from galaxy import __version__
from galaxy.app_runtime import (
    AppCreateSpec,
    AppService,
    FrameworkCompatibility,
    LifecycleRecoveryService,
    RecoveryApproval,
    RecoveryContext,
)
from galaxy.assets import AssetRoot, AssetService
from galaxy.bootstrap.site import bootstrap_site
from galaxy.commands.doctor import run_doctor
from galaxy.config import (
    SiteConfig,
    canonical_site_key,
    create_site_config,
    resolve_site,
)
from galaxy.database import connect_admin, connect_site
from galaxy.db.engine import default_registry
from galaxy.fixtures import FixtureService, parse_fixture
from galaxy.migration import MigrationApproval, MigrationService
from galaxy.model import MetaService
from galaxy.website import WebsiteRoot, WebsiteRouteService, normalize_route


def _get_site(args) -> SiteConfig:
    sites_dir = getattr(args, "sites_dir", "sites")
    site_name = resolve_site(sites_dir, getattr(args, "site", None))
    return SiteConfig.load(sites_dir, site_name)


def _app_service(args, *, site: bool = False) -> tuple[AppService, object | None]:
    roots = [Path(args.apps_dir)]
    if not site:
        return AppService(roots, framework_version=__version__), None
    cfg = _get_site(args)
    conn = connect_site(cfg)
    migration = MigrationService(
        MetaService(conn, cfg.identity),
        default_registry().create_engine(cfg),
        cfg.identity,
    )
    site_root = cfg.path.parent
    service = AppService(
        roots,
        conn=conn,
        migration_service=migration,
        identity=cfg.identity,
        framework_version=__version__,
        asset_public_root=site_root / "public",
        asset_staging_root=site_root / ".asset-staging",
    )
    return service, conn


def _recovery_service(args):
    service, conn = _app_service(args, site=True)
    return (
        LifecycleRecoveryService(
            conn,
            service.migration_service,
            identity=service.identity,
            asset_public_root=service.asset_public_root,
            asset_staging_root=service.asset_staging_root,
        ),
        service,
        conn,
    )


def _json_value(value) -> str:
    if dataclasses.is_dataclass(value):
        value = dataclasses.asdict(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _fixture_service(args) -> tuple[FixtureService, object]:
    cfg = _get_site(args)
    conn = connect_site(cfg)
    return FixtureService(
        conn, cfg.identity, MetaService(conn, cfg.identity)
    ), conn


def _approval(args, risk: str) -> MigrationApproval | None:
    if risk == "A":
        return None
    if risk == "B":
        if not args.approve_risk_b:
            raise ValueError("risk B apply requires --approve-risk-b")
        return MigrationApproval(approved_by=args.user, risk_b_approved=True)
    missing = [
        flag
        for flag, present in (
            ("--approve-elevated", args.approve_elevated),
            ("--step-up-authenticated", args.step_up_authenticated),
            ("--reason", bool(args.reason and args.reason.strip())),
            ("--recovery-plan", bool(args.recovery_plan and args.recovery_plan.strip())),
            ("--acknowledge-recovery", args.acknowledge_recovery),
            ("--confirm", args.confirm),
        )
        if not present
    ]
    if missing:
        raise ValueError("risk C apply requires " + ", ".join(missing))
    return MigrationApproval(
        approved_by=args.user,
        elevated_approved=True,
        step_up_authenticated=True,
        reason=args.reason,
        recovery_plan=args.recovery_plan,
        recovery_acknowledged=True,
        explicit_confirmation=True,
    )


def cmd_app_create(args) -> int:
    service, _ = _app_service(args)
    app = service.create_app(
        AppCreateSpec(
            args.app_name,
            args.label,
            args.publisher,
            args.version,
            FrameworkCompatibility(args.framework_min, args.framework_max),
        )
    )
    print(f"created {app.manifest.app_name} {app.manifest.version} {app.path}")
    return 0


def cmd_app_list(args) -> int:
    service, _ = _app_service(args)
    apps = service.discover()
    for app in apps:
        print(f"{app.manifest.app_name} {app.manifest.version} {app.path}")
    print(f"apps: {len(apps)}")
    return 0


def cmd_app_validate(args) -> int:
    service, _ = _app_service(args)
    report = service.validate_app(args.path)
    if not report.valid:
        for error in report.errors:
            print(f"invalid: {error}")
        return 1
    print(f"valid {report.manifest.app_name} {report.manifest.version}")
    return 0


def cmd_app_lifecycle(args) -> int:
    service, conn = _app_service(args, site=True)
    try:
        planner = service.plan_install if args.app_command == "install" else service.plan_upgrade
        plan = planner(args.path, requested_by=args.user)
        print(
            f"preview {plan.operation} {plan.app_name} "
            f"{plan.from_version or '-'}->{plan.to_version} risk={plan.risk}"
        )
        print(f"plan {plan.plan_hash}")
        print(f"operations: {len(plan.payload['migration_operations'])}")
        for warning in plan.warnings:
            print(f"warning: {warning}")
        if not args.apply:
            return 0
        approval = _approval(args, plan.risk)
        apply = service.install_app if args.app_command == "install" else service.upgrade_app
        result = apply(plan.plan_hash, executed_by=args.user, approval=approval)
        print(f"applied {plan.operation} {plan.app_name} status={result['status']}")
        return 0 if result["status"] == "completed" else 1
    finally:
        conn.close()


def cmd_app_uninstall(args) -> int:
    service, conn = _app_service(args, site=True)
    try:
        result = service.uninstall_app(args.app_name, executed_by=args.user)
        print(f"disabled {args.app_name} status={result['status']}")
        return 0 if result["status"] == "completed" else 1
    finally:
        conn.close()


def cmd_app_enable(args) -> int:
    service, conn = _app_service(args, site=True)
    try:
        result = service.enable_app(args.app_name, executed_by=args.user)
        print(f"enabled {args.app_name} status={result['status']}")
        return 0 if result["status"] == "completed" else 1
    finally:
        conn.close()


def cmd_app_status(args) -> int:
    service, conn = _app_service(args, site=True)
    try:
        if args.operation:
            row = service.operation_status(args.operation)
            print(
                f"{row['id']} {row['operation']} {row['app_name']} "
                f"status={row['status']} phase={row['phase']}"
            )
        else:
            rows = service.installed()
            for row in rows:
                state = "enabled" if row["enabled"] else "disabled"
                print(f"{row['app_name']} {row['installed_version']} {state} status={row['status']}")
            print(f"installed: {len(rows)}")
        return 0
    finally:
        conn.close()


def cmd_app_history(args) -> int:
    service, conn = _app_service(args, site=True)
    try:
        rows = service.operation_history(args.app_name, limit=args.limit)
        for row in rows:
            print(f"{row['id']} {row['operation']} {row['app_name']} status={row['status']}")
        print(f"operations: {len(rows)}")
        return 0
    finally:
        conn.close()


def cmd_app_operation_status(args) -> int:
    service, conn = _app_service(args, site=True)
    try:
        row = service.operation_status(args.operation_id)
        if args.json:
            print(_json_value(row))
        else:
            print(
                f"operation={row['id']} app={row['app_name']} action={row['operation']} "
                f"status={row['status']} phase={row['phase']} "
                f"recovery={row['recovery_status']}"
            )
        return 0 if row["status"] == "completed" else 1
    finally:
        conn.close()


def cmd_app_reconcile(args) -> int:
    recovery, _, conn = _recovery_service(args)
    try:
        report = recovery.reconcile(args.operation_id)
        if args.json:
            print(_json_value(report))
        else:
            print(
                f"operation={report.operation_id} severity={report.severity} "
                f"source={report.source_status} reconcile_hash={report.reconcile_hash}"
            )
            print(
                f"residue={len(report.residue)} checkpoints={len(report.checkpoints)} "
                f"old_active_preserved={str(report.old_active_pointer_preserved).lower()}"
            )
        return 0 if report.severity in {"none", "info", "warning"} else 1
    finally:
        conn.close()


def cmd_app_recover(args) -> int:
    recovery, _, conn = _recovery_service(args)
    context = RecoveryContext(args.user, authenticated=True)
    try:
        if not args.apply:
            plan = recovery.preview_action(
                args.operation_id,
                args.action,
                args.phase,
                context=context,
                reason=args.reason,
            )
            if args.json:
                print(_json_value(plan))
            else:
                print(
                    f"preview action={plan.action} operation={plan.operation_id} "
                    f"risk={plan.risk} blocked={len(plan.blocked_reasons)}"
                )
                print(f"reconcile_hash={plan.reconcile_hash}")
                print(f"action_plan_hash={plan.action_plan_hash}")
                print(f"phases={','.join(plan.phases) or '-'}")
                for reason in plan.blocked_reasons:
                    print(f"blocked: {reason}")
                for guidance in plan.guidance:
                    print(f"guidance: {guidance}")
            return 1 if plan.blocked_reasons else 0
        if not args.reconcile_hash or not args.action_plan_hash:
            raise ValueError("--apply requires --reconcile-hash and --action-plan-hash")
        approval = RecoveryApproval(
            approved_by=args.user,
            reason=args.reason,
            typed_confirmation=args.confirm,
        )
        result = recovery.apply_action(
            args.operation_id,
            args.action,
            args.action_plan_hash,
            args.reconcile_hash,
            context=context,
            approval=approval,
        )
        if args.json:
            print(_json_value(result))
        else:
            print(
                f"recovery action={result.action} operation={result.operation_id} "
                f"status={result.status}"
            )
            print(f"phases={','.join(result.phases) or '-'} artifacts={len(result.artifacts)}")
        return 0 if result.status == "executed" else 1
    finally:
        conn.close()


def cmd_app_recovery_history(args) -> int:
    recovery, _, conn = _recovery_service(args)
    try:
        rows = recovery.recovery_history(args.operation_id)
        if args.json:
            print(_json_value(rows))
        else:
            for row in rows:
                print(
                    f"{row['id']} action={row['action']} status={row['status']} "
                    f"plan={row['action_plan_hash'] or '-'}"
                )
            print(f"recovery_actions={len(rows)}")
        return 0
    finally:
        conn.close()


def cmd_fixtures(args) -> int:
    service, conn = _fixture_service(args)
    try:
        fixture_set = parse_fixture(args.path)
        fixture_set = service.validate(fixture_set)
        if args.fixtures_command == "validate":
            print(f"valid {fixture_set.name} {fixture_set.version} rules={len(fixture_set.rules)}")
            return 0
        if args.fixtures_command == "export":
            print(service.export(fixture_set), end="")
            return 0
        plan = service.preview(args.application, fixture_set)
        counts: dict[str, int] = {}
        for operation in plan.operations:
            counts[operation.action] = counts.get(operation.action, 0) + 1
        summary = " ".join(f"{key}={counts[key]}" for key in sorted(counts)) or "none"
        print(f"preview {fixture_set.name} plan={plan.plan_hash} operations={len(plan.operations)} {summary}")
        if args.fixtures_command == "preview" or not args.apply:
            return 0
        result = service.sync(args.application, fixture_set, plan.plan_hash, executed_by=args.user)
        print(
            f"synced {fixture_set.name} status={result.status} created={result.created} "
            f"updated={result.updated} deleted={result.deleted} "
            f"skipped={result.skipped} conflicts={result.conflicts}"
        )
        return 0 if result.status == "applied" else 1
    finally:
        conn.close()


def _asset_roots(args) -> list[AssetRoot]:
    apps = AppService([args.apps_dir], framework_version=__version__).discover()
    return [
        AssetRoot(app.manifest.app_name, app.path / "public", source_identity=app.manifest.version)
        for app in apps
        if (app.path / "public").is_dir()
    ]


def cmd_assets_build(args) -> int:
    manifest = AssetService(_asset_roots(args)).build_manifest()
    for entry in manifest.entries:
        print(f"{entry.logical_key} {entry.output_url} {entry.sha256}")
    print(f"manifest {manifest.manifest_hash} assets={len(manifest.entries)}")
    return 0


def cmd_assets_status(args) -> int:
    cfg = _get_site(args)
    conn = connect_site(cfg)
    try:
        rows = conn.execute(
            'SELECT app_name, app_version, manifest_hash FROM "__Asset Manifest" '
            "WHERE active = TRUE ORDER BY app_name"
        ).fetchall()
        for row in rows:
            print(f"{row['app_name']} {row['app_version']} {row['manifest_hash']}")
        print(f"active manifests: {len(rows)}")
        return 0
    finally:
        conn.close()


def _website_plan(args):
    apps = AppService([args.apps_dir], framework_version=__version__).discover()
    roots = [
        WebsiteRoot(app.manifest.app_name, app.path / "www", source_identity=app.manifest.version)
        for app in apps
        if (app.path / "www").is_dir()
    ]
    return WebsiteRouteService(roots).build_plan()


def cmd_website_routes(args) -> int:
    plan = _website_plan(args)
    for entry in plan.entries:
        print(f"{entry.route} {entry.app_key} {entry.relative_path} {entry.sha256}")
    print(f"routes: {len(plan.entries)} plan={plan.plan_hash}")
    return 0


def cmd_website_validate(args) -> int:
    if args.route:
        print(f"valid {normalize_route(args.route)}")
    else:
        plan = _website_plan(args)
        print(f"valid routes={len(plan.entries)} plan={plan.plan_hash}")
    return 0


def cmd_site_create(args) -> int:
    site_name = canonical_site_key(args.site_name)
    db_type = getattr(args, "db_type", "postgresql")
    if db_type != "postgresql":
        raise ValueError(
            "MariaDB is selectable but not yet conformant: provisioning, kernel "
            "bootstrap, runtime queries, recovery, and live tests must pass before "
            "a site config can be published"
        )
    db_name = args.db_name or f"galaxy_{site_name.replace('.', '_')}"
    db_port = args.db_port or 5432
    admin = connect_admin(
        host=args.db_host,
        port=db_port,
        user=args.db_user,
        password=args.db_password,
    )
    try:
        import secrets

        from galaxy.database import provision_site_database

        role_password = secrets.token_urlsafe(18)
        role = provision_site_database(admin, db_name, role_password)
    finally:
        admin.close()
    # Publish only the restricted runtime credentials after provisioning has
    # succeeded; failed provisioning leaves no admin-password site config.
    cfg = create_site_config(
        sites_dir=args.sites_dir,
        site_name=site_name,
        db_name=db_name,
        developer_mode=args.developer_mode,
        production_mode=args.production_mode,
        environment=args.environment,
        db_host=args.db_host,
        db_port=db_port,
        db_user=role,
        db_password=role_password,
        db_type=db_type,
    )
    print(f"site created: {site_name} -> database {cfg.db_name} (owner role {cfg.db_user})")
    print("  runtime DB credentials stored in site_config.json")
    return 0


def cmd_bootstrap(args) -> int:
    cfg = _get_site(args)
    result = bootstrap_site(cfg)
    print(result.summary())
    return 0 if result.ok else 1


def cmd_doctor(args) -> int:
    cfg = _get_site(args)
    result = run_doctor(cfg)
    print(result.render())
    return 0 if result.healthy else 1


def cmd_meta_status(args) -> int:
    cfg = _get_site(args)
    conn = connect_site(cfg)
    try:
        row = conn.execute(
            "SELECT value FROM __kernel_meta WHERE key = %s",
            ("installed_metadata",),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        print("no installed metadata snapshot for this site")
        return 1
    import json
    payload = json.loads(row["value"])
    print("site: {}".format(payload.get("site")))
    print("metadata_hash: {}...".format(str(payload.get("metadata_hash"))[:16]))
    print("applications:")
    for app in payload.get("applications", []):
        print("  - {} v{} (core={})".format(
            app.get("name"), app.get("version"), app.get("is_core")))
    print("doctypes:")
    for dt in payload.get("doctypes", []):
        print("  - {} -> {}".format(dt.get("name"), dt.get("table_name")))
    return 0


def cmd_meta_compile(args) -> int:
    cfg = _get_site(args)
    conn = connect_site(cfg)
    try:
        for bundle in MetaService(conn, cfg.identity).list_meta():
            print(f"{bundle.doctype}: hash={bundle.metadata_hash[:16]}... fields={len(bundle.fields)} db_columns={len(bundle.db_columns())}")
    finally:
        conn.close()
    return 0


def cmd_start(args) -> int:
    from galaxy.commands.serve import is_running, start_site
    from galaxy.web.auth import seed_administrator
    cfg = _get_site(args)
    if is_running(cfg):
        print(f"site {cfg.site_name} already running")
        return 0
    # Ensure the site is bootstrapped and Administrator exists BEFORE the
    # server starts, so the one-time password is shown once on the terminal
    # and never written to server logs (audit #22).
    from galaxy.bootstrap.site import bootstrap_site
    result = bootstrap_site(cfg)
    if not result.ok:
        print(f"error: site bootstrap failed: {result.error}")
        return 1
    seed_result = seed_administrator(cfg)
    if seed_result not in ("Administrator already exists",):
        print(f"GALAXY FIRST-RUN: Administrator password: {seed_result}")
        print("  CHANGE IT AFTER FIRST LOGIN.")
    proc = start_site(cfg, host=args.host, port=args.port, dev=args.dev)
    if proc is None:
        print(f"site {cfg.site_name} already running")
        return 0
    print(f"starting site {cfg.site_name} at http://{args.host}:{args.port}")
    print(f"PID {proc.pid}")
    return 0


def cmd_stop(args) -> int:
    from galaxy.commands.serve import is_running, stop_site
    cfg = _get_site(args)
    if not is_running(cfg):
        print(f"site {cfg.site_name} is not running")
        return 0
    stopped = stop_site(cfg)
    print(f"stopped site {cfg.site_name}" if stopped else
          f"could not stop site {cfg.site_name}")
    return 0 if stopped else 1


def cmd_worker(args) -> int:
    """Drain __Job and __Event Outbox queues for a site."""
    from galaxy.core.worker import build_default_registry, requeue_stale_jobs, run_loop, run_once

    cfg = _get_site(args)
    registry = build_default_registry(cfg)
    if args.once:
        conn = connect_site(cfg)
        try:
            requeued = requeue_stale_jobs(conn)
            summary = run_once(conn, registry)
            summary["requeued_stale"] = requeued
        finally:
            conn.close()
        print(json.dumps(summary, indent=2))
        return 0
    print(f"galaxy worker started for site={cfg.site_name} (poll={args.poll_interval}s)")
    run_loop(lambda: connect_site(cfg), registry, poll_interval=args.poll_interval)
    return 0


def cmd_reset_password(args) -> int:
    import getpass

    from galaxy.web.auth import reset_password
    cfg = _get_site(args)
    password = getattr(args, "password", None)
    if not password:
        # Interactive prompt so the password never appears in shell
        # history or process command lines (audit #21).
        password = getpass.getpass("Enter new password: ")
        confirm = getpass.getpass("Confirm new password: ")
        if password != confirm:
            print("error: passwords do not match")
            return 1
    try:
        reset_password(cfg, args.username, password)
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    print(f"password reset for {args.username}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="galaxy")
    parser.add_argument("--version", action="version",
                        version=f"galaxy {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--site", default=None)
    common.add_argument("--sites-dir", default="sites")

    apps = argparse.ArgumentParser(add_help=False)
    apps.add_argument("--apps-dir", default="apps")

    p_app = sub.add_parser("app", help="application development and lifecycle")
    app_sub = p_app.add_subparsers(dest="app_command", required=True)
    p_app_create = app_sub.add_parser("create", parents=[apps])
    p_app_create.add_argument("app_name")
    p_app_create.add_argument("--label", required=True)
    p_app_create.add_argument("--publisher", required=True)
    p_app_create.add_argument("--version", default="0.1.0")
    p_app_create.add_argument("--framework-min", default=__version__)
    p_app_create.add_argument("--framework-max", default=__version__)
    p_app_create.set_defaults(func=cmd_app_create)

    p_app_list = app_sub.add_parser("list", parents=[apps])
    p_app_list.set_defaults(func=cmd_app_list)
    p_app_validate = app_sub.add_parser("validate", parents=[apps])
    p_app_validate.add_argument("path")
    p_app_validate.set_defaults(func=cmd_app_validate)

    for name in ("install", "upgrade"):
        lifecycle = app_sub.add_parser(name, parents=[common, apps])
        lifecycle.add_argument("path")
        lifecycle.add_argument("--apply", action="store_true")
        lifecycle.add_argument("--user", default="Administrator")
        lifecycle.add_argument("--approve-risk-b", action="store_true")
        lifecycle.add_argument("--approve-elevated", action="store_true")
        lifecycle.add_argument("--step-up-authenticated", action="store_true")
        lifecycle.add_argument("--reason")
        lifecycle.add_argument("--recovery-plan")
        lifecycle.add_argument("--acknowledge-recovery", action="store_true")
        lifecycle.add_argument("--confirm", action="store_true")
        lifecycle.set_defaults(func=cmd_app_lifecycle)

    for name, function in (("uninstall", cmd_app_uninstall), ("enable", cmd_app_enable)):
        action = app_sub.add_parser(name, parents=[common, apps])
        action.add_argument("app_name")
        action.add_argument("--user", default="Administrator")
        action.set_defaults(func=function)
    p_app_status = app_sub.add_parser("status", parents=[common, apps])
    p_app_status.add_argument("operation", nargs="?")
    p_app_status.set_defaults(func=cmd_app_status)
    p_app_history = app_sub.add_parser("history", parents=[common, apps])
    p_app_history.add_argument("app_name", nargs="?")
    p_app_history.add_argument("--limit", type=int, default=100)
    p_app_history.set_defaults(func=cmd_app_history)

    p_operation_status = app_sub.add_parser("operation-status", parents=[common, apps])
    p_operation_status.add_argument("operation_id")
    p_operation_status.add_argument("--json", action="store_true")
    p_operation_status.set_defaults(func=cmd_app_operation_status)
    p_reconcile = app_sub.add_parser("reconcile", parents=[common, apps])
    p_reconcile.add_argument("operation_id")
    p_reconcile.add_argument("--json", action="store_true")
    p_reconcile.set_defaults(func=cmd_app_reconcile)
    p_recover = app_sub.add_parser("recover", parents=[common, apps])
    p_recover.add_argument("operation_id")
    p_recover.add_argument("--action", required=True, choices=sorted({
        "resume", "retry-phase", "adopt", "cleanup-artifacts", "close",
        "schema-compensation",
    }))
    p_recover.add_argument("--phase")
    p_recover.add_argument("--reconcile-hash")
    p_recover.add_argument("--action-plan-hash")
    p_recover.add_argument("--reason")
    p_recover.add_argument("--confirm")
    p_recover.add_argument("--apply", action="store_true")
    p_recover.add_argument("--json", action="store_true")
    p_recover.add_argument("--user", default="Administrator")
    p_recover.set_defaults(func=cmd_app_recover)
    p_recovery_history = app_sub.add_parser("recovery-history", parents=[common, apps])
    p_recovery_history.add_argument("operation_id")
    p_recovery_history.add_argument("--json", action="store_true")
    p_recovery_history.set_defaults(func=cmd_app_recovery_history)

    p_fixtures = sub.add_parser("fixtures", help="fixture validation and synchronization")
    fixture_sub = p_fixtures.add_subparsers(dest="fixtures_command", required=True)
    p_fixture_validate = fixture_sub.add_parser("validate", parents=[common])
    p_fixture_validate.add_argument("path")
    p_fixture_validate.set_defaults(func=cmd_fixtures)
    for name in ("preview", "sync"):
        fixture = fixture_sub.add_parser(name, parents=[common])
        fixture.add_argument("application")
        fixture.add_argument("path")
        fixture.add_argument("--user", default="Administrator")
        if name == "sync":
            fixture.add_argument("--apply", action="store_true")
        fixture.set_defaults(func=cmd_fixtures, apply=False)
    p_fixture_export = fixture_sub.add_parser("export", parents=[common])
    p_fixture_export.add_argument("path")
    p_fixture_export.set_defaults(func=cmd_fixtures)

    p_assets = sub.add_parser("assets", help="asset manifests")
    asset_sub = p_assets.add_subparsers(dest="assets_command", required=True)
    p_asset_build = asset_sub.add_parser("build", parents=[apps])
    p_asset_build.set_defaults(func=cmd_assets_build)
    p_asset_status = asset_sub.add_parser("status", parents=[common])
    p_asset_status.set_defaults(func=cmd_assets_status)

    p_website = sub.add_parser("website", help="website route discovery")
    website_sub = p_website.add_subparsers(dest="website_command", required=True)
    p_routes = website_sub.add_parser("routes", parents=[apps])
    p_routes.set_defaults(func=cmd_website_routes)
    p_route_validate = website_sub.add_parser("validate", parents=[apps])
    p_route_validate.add_argument("route", nargs="?")
    p_route_validate.set_defaults(func=cmd_website_validate)

    p_site_create = sub.add_parser("site", help="create a new site",
                                   parents=[common])
    p_site_create.add_argument("site_name")
    p_site_create.add_argument("--db-name", default=None)
    p_site_create.add_argument(
        "--db-type", choices=("postgresql", "mariadb"), default="postgresql",
        help="database backend; MariaDB remains gated until live conformance passes",
    )
    p_site_create.add_argument("--developer-mode", action="store_true")
    p_site_create.add_argument("--production-mode", action="store_true")
    p_site_create.add_argument("--environment", default="local")
    p_site_create.add_argument("--db-host", default="localhost")
    p_site_create.add_argument(
        "--db-port", type=int, default=None,
        help="database port (default: 5432 for PostgreSQL, 3306 for MariaDB)",
    )
    p_site_create.add_argument("--db-user", default="postgres")
    p_site_create.add_argument("--db-password", default="postgres")
    p_site_create.set_defaults(func=cmd_site_create)

    p_bootstrap = sub.add_parser("bootstrap", parents=[common],
                                 help="bootstrap a site database")
    p_bootstrap.set_defaults(func=cmd_bootstrap)

    p_doctor = sub.add_parser("doctor", parents=[common],
                              help="run conformance checks")
    p_doctor.set_defaults(func=cmd_doctor)

    p_status = sub.add_parser("meta", parents=[common],
                              help="metadata status")
    p_status.set_defaults(func=cmd_meta_status)

    p_compile = sub.add_parser("compile", parents=[common],
                               help="compile metadata")
    p_compile.set_defaults(func=cmd_meta_compile)

    p_start = sub.add_parser("start", parents=[common],
                             help="start the live web site")
    p_start.add_argument("--host", default="127.0.0.1")
    p_start.add_argument("--port", type=int, default=8000)
    p_start.add_argument("--dev", action="store_true",
                         help="enable uvicorn reload")
    p_start.set_defaults(func=cmd_start)

    p_stop = sub.add_parser("stop", parents=[common],
                            help="stop the live web site")
    p_stop.set_defaults(func=cmd_stop)

    p_reset = sub.add_parser("reset-password", parents=[common],
                             help="reset a user password (operator action)")
    p_reset.add_argument("username")
    p_reset.add_argument("password", nargs="?", default=None,
                         help="optional; prompts interactively if omitted")
    p_reset.set_defaults(func=cmd_reset_password)

    p_worker = sub.add_parser("worker", parents=[common],
                              help="drain __Job and __Event Outbox queues")
    p_worker.add_argument("--once", action="store_true",
                          help="process one batch and exit")
    p_worker.add_argument("--poll-interval", type=float, default=2.0,
                          help="seconds between polls in daemon mode")
    p_worker.set_defaults(func=cmd_worker)

    def cmd_backup(args) -> int:
        from galaxy.core.backup import backup_site

        cfg = _get_site(args)
        result = backup_site(cfg)
        print(_json_value(result))
        return 0

    def cmd_restore(args) -> int:
        from galaxy.core.backup import restore_site

        cfg = _get_site(args)
        result = restore_site(cfg, Path(args.file), verify_sha256=not args.skip_verify)
        print(_json_value(result))
        return 0

    p_backup = sub.add_parser("backup", parents=[common],
                              help="create a SHA-256 verified database backup")
    p_backup.set_defaults(func=cmd_backup)

    p_restore = sub.add_parser("restore", parents=[common],
                               help="restore a database backup file")
    p_restore.add_argument("file", help="path to backup .sql file")
    p_restore.add_argument("--skip-verify", action="store_true",
                           help="skip SHA-256 verification")
    p_restore.set_defaults(func=cmd_restore)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
