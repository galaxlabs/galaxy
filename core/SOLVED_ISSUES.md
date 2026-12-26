# Galaxy V1 - Solved Issues & Development Memory

Working log of errors/issues encountered while building the Galaxy Foundation
(F1 kernel, web Desk/Console, R1/R2 repairs) on **Windows (cmd.exe), Python
3.14, PostgreSQL 18 service, psycopg 3**.

Use this as a reference when a similar error appears in a new session.
Each entry: **symptom -> root cause -> fix**.

---

## 1. Windows / shell environment quirks

| Issue | Cause | Fix |
|---|---|---|
| `'charmap' codec can't encode character '\u2192'` (->) | Windows console default cp1252 can't print non-ASCII. Any `print()` with `->`, `-`, `...` crashes. | Keep ALL CLI/print output ASCII-only. Non-ASCII is fine in docstrings/comments (files are UTF-8), but never in printed strings. |
| `'head' is not recognized` / `'tail' is not recognized` | cmd.exe has no `head`/`tail`. | Use `findstr`, `type file | findstr pattern`, or run full output. |
| `timeout /t 4 >nul` printed "Input redirection is not supported, exiting" | Windows `timeout` errors when stdout is redirected. | Avoid `timeout` for sleeps; use `python -c "import time; time.sleep(4)"` or a `.py` probe script. |
| `python -c "..."` sometimes returned **no output** (no error) | Inline Python through this shell occasionally swallowed stdout. | Write a temporary `.py` script and run it - reliable. Delete afterwards. |
| `tasklist`, `netstat -ano \| findstr :8000`, `sc query`, `taskkill /pid N /f` | Checking/stopping processes on Windows. | Use `tasklist \| findstr /i "python"`, `netstat -ano \| findstr ":PORT"`, `taskkill /pid <pid> /f`. |

---

## 2. CLI / argparse

| Issue | Cause | Fix |
|---|---|---|
| `error: 'Namespace' object has no attribute 'sites_dir'` in `galaxy site` | `p_site_create` subparser didn't include the shared `common` parent args (only `bootstrap`/`doctor`/etc. used `parents=[common]`). | Add `parents=[common]` to the `site` subparser so `--site`, `--sites-dir` exist on its namespace. |
| `galaxy site client.local --db-host 10.1.1.50 --db-user myadmin ...` wrote default creds to site_config | `cmd_site_create` created the DB with CLI args but called `create_site_config()` without forwarding `db_host/port/user/password`. **(Audit R2-10)** | Forward the CLI DB args into `create_site_config()`. |
| `reset-password` put the password in shell history/process list | Password passed as CLI arg. **(Audit #21)** | Made the positional `password` optional (`nargs="?"`); when omitted, prompt with `getpass.getpass()` + confirm. |

---

## 3. PostgreSQL / psycopg 3

| Issue | Cause | Fix |
|---|---|---|
| `psycopg.OperationalError: no password supplied` on `localhost:5432` | Postgres 18 Windows service is running but `pg_isready`/`psql` not on PATH; default auth needs a password. | `postgres`/`postgres` works. Verified service via `sc query postgresql-x64-18` -> RUNNING. |
| `KeyError: 0` in `advisory_lock()` | Site connections use `row_factory=dict_row`, so rows are **dicts**, not tuples; `row[0]` fails. | Handle both: `if isinstance(row, dict): next(iter(row.values())) else row[0]`. |
| `psycopg.ProgrammingError: can't change 'autocommit' now: connection in transaction status INTRANS` | `begin()` set `conn.autocommit=False` after the advisory lock had already opened a transaction. | Connect with `autocommit=False` up front; make `begin()` a no-op. `pg_advisory_lock` is session-scoped so it survives commit/rollback. |
| `KeyError: 'column_default'` in `schema_signature()` | `SELECT ..., COALESCE(column_default, '')` - PostgreSQL names the result column after the expression (e.g. `coalesce`), not `column_default`, so dict access fails. | Add explicit alias: `COALESCE(column_default, '') AS column_default`. |
| `relation "__doctype" does not exist` from doctor (`SELECT 1 FROM __DocType`) | Unquoted camelCase identifier folds to lowercase `__doctype`. | Quote table names: `SELECT 1 FROM "__DocType"`. |
| `psycopg.errors.UndefinedTable: relation "__Application" does not exist` in tests | `install_core_metadata()` called on a fresh DB before kernel migrations ran. | Call `bootstrap_site()` first in tests (it runs kernel migrations + metadata install). |
| `psycopg.errors.SyntaxError: syntax error at or near "$1"` for `CREATE ROLE ... PASSWORD %s` | psycopg turns `%s` into a bind param `$1`, but `CREATE ROLE ... PASSWORD` position doesn't accept bind params. | Use `sql.Literal(password)` (escaped string literal) with `sql.Identifier(role)` - never bind params there. |
| `CREATE DATABASE "..."` / `DROP DATABASE IF EXISTS "..."` injection risk | Hand-built quoted SQL + weak site-name validation. **(Audit R2-8)** | `validate_db_identifier()` (regex `^[a-z_][a-z0-9_]{0,62}$`) + `psycopg.sql.Identifier()`/`sql.Literal()`. |
| Site code connecting as `postgres` superuser | Defaults were `db_user=postgres / db_password=postgres`. **(Audit R2-9)** | `galaxy site` provisions a dedicated non-superuser role (`galaxy_<db>`, `NOSUPERUSER NOCREATEDB NOCREATEROLE`), makes it DB owner, stores its credentials in `site_config.json`. |
| Test asserted `row["rolsuper"] is False` -> `TypeError: tuple indices` | `admin_conn` (connect_admin) uses **default tuple rows**, not dict_row. | Read by index: `row[0] is False`. |

---

## 4. Circular imports / package layout

| Issue | Cause | Fix |
|---|---|---|
| `ImportError: cannot import name 'install_core_metadata' from partially initialized module 'galaxy.core.loader'` | `galaxy/bootstrap/__init__.py` eagerly imported `site` -> `site` imports `core.loader` -> `loader` imports `bootstrap.kernel` -> package `__init__` partially initialized. | Made `galaxy/bootstrap/__init__.py` **empty** (import `galaxy.bootstrap.site` / `galaxy.bootstrap.kernel` directly). |
| `ImportError: cannot import name 'get_session_user' from partially initialized module 'galaxy.web.auth'` | `auth` imports `context`, `context` imports `auth` (session key helper). | Moved `SESSION_KEY` + `get_session_user()` into `context.py`; `auth.py` imports them from there. |
| `ImportError: cannot import name 'bootstrap' from 'tests.conftest'` - resolved to `E:\Projects\galaxy\tests\conftest.py` | Parent project `E:\Projects\galaxy` has its own `tests/` package that shadows the local `tests/` on sys.path. | Don't `from tests.conftest import ...`; import from `galaxy.bootstrap.site` directly (or define a tiny local wrapper). Applies to ALL test files. |

---

## 5. Metadata loader / canonical metadata

| Issue | Cause | Fix |
|---|---|---|
| `field 'name' collides with a reserved system field` | `name` was in `RESERVED_FIELDNAMES`, but `name` is the **business identity column** and app-declarable (kernel creates it). | Removed explicit `name` fields from canonical metadata (compiler injects it); later refined: `name` is NOT reserved, other system fields are. |
| `doctype Module Def: invalid table_name '__Module Def'` | Kernel table names contain spaces (quoted identifiers); validation regex rejected them. | Loosen table_name regex to allow spaces: `^[a-zA-Z_][a-zA-Z0-9_ ]*$`. |
| `field 'parent_doctype' collides with a reserved system field` | `parent_doctype` is a child-table system field, but `DocField.parent_doctype` is a legitimate business field. | Split reservation: `ALWAYS_RESERVED` (id, owner, timestamps, revision, docstatus, is_archived) vs `CHILD_RESERVED` (parent_id/doctype/field, idx). Child fields reserved only when `is_child=True`. |
| `no unique or exclusion constraint matching the ON CONFLICT specification` | `_insert_row` always used `ON CONFLICT (name)`, but `__Module Def` has `UNIQUE (name, application)` and `__DocField` has `UNIQUE (parent_doctype, fieldname)`. | `_insert_row` accepts a `conflict` column list parameter. |
| Existing rows never updated on metadata changes (`ON CONFLICT DO NOTHING`) | Install used `DO NOTHING`, so label/field changes didn't propagate -> dual state (snapshot new, rows old). **(Audit R1-7)** | Rewrote as `_upsert_row` with `ON CONFLICT (...) DO UPDATE SET ...` preserving `id`, updating changed columns. |
| `doctype DocType: default_sort_field 'name' references a missing field` | New referential validation didn't know `name` is a system field. **(Audit R1-17)** | Reference checks (`title_field`/`image_field`/`default_sort_field`) also accept `SYSTEM_FIELDS` names. |
| Duplicate-corrupted file tail (e.g. `ne()\n    return row is not None`, `uto_commit=False,`) | The `edit_file` tool intermittently appended garbage fragments at file ends on this machine. | Re-read the file tail after edits; fix with `write_file` full rewrite or a Python in-place replace script. |

---

## 6. Field Type Registry

| Issue | Cause | Fix |
|---|---|---|
| `Select field requires 'options'` raised during registry construction | The `_validator_select(None)` closure raised eagerly when no options bound. | Make validator lazy: registry-level validator stores nothing; loader calls `bind_options()` per field during validation. |
| **Select validation shared mutable state across fields** **(Audit #14, design note)** | Field-specific options were captured in the singleton's validator closure. | Validation now binds options per field at load time; long-term model = `FieldTypeDefinition` stateless + `CompiledField` carries options (documented; full refactor deferred). |
| `Check.coerce(0)` raised `FieldTypeError` | `_coerce_bool` only accepted bool/str, not int 0/1 (common in DB defaults). | Accept `int in (0,1)` -> `bool`. |
| **Decimal/Currency use Python `float`** **(Audit #15, not fixed yet)** | `_coerce_float` used for Decimal/Currency/Percent. | TODO for F3: switch financial types to `decimal.Decimal`. |
| `Secret` compiled `sensitive=False` despite `sensitive_default=True` | Compiler used `definition.get("sensitive", False)` ignoring field-type default. **(Audit R1-4)** | `sensitive = definition.get("sensitive"); if None: sensitive = ft.sensitive_default`. |

---

## 7. Metadata Compiler

| Issue | Cause | Fix |
|---|---|---|
| Normal DocTypes got child fields (`parent_id` etc.); child DocTypes got none - reversed. **(Audit R1-2)** | `if include_system_fields and not doctype.get("is_child")` block looped all system fields; the inner child check was dead. | Split `COMMON_SYSTEM_FIELD_DEFS` vs `CHILD_SYSTEM_FIELD_DEFS`; normal -> common only; child -> common + parent linkage. |
| `Table` field appeared in `db_columns()` | `db_columns()` filtered only layout fields; Table has `db_type=None` but isn't layout. **(Audit R1-3)** | `CompiledField.creates_column` (False for layout AND child_table), `storage_kind`, `is_child_table`, `is_relation`; `db_columns()` filters `creates_column`. |
| Metadata hash didn't include `hidden`, `label`, options, etc. - UI change didn't change hash. **(Audit R1-5)** | Hash payload was a small subset. | Two hashes: `effective_metadata_hash` (full `to_dict()` of every field + doctype flags) and `schema_hash` (schema-affecting subset). Tests confirm hidden/label changes only alter effective hash. |
| Unknown field type raised during `resolve_db_type` loop instead of diagnostic | Compiler loop called `resolve_db_type` unconditionally. | Skip `resolve_db_type` when `not registry.has(fieldtype)`; collect diagnostic instead. |

---

## 8. Web site (Starlette) runtime

| Issue | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: No module named 'itsdangerous'` | Starlette `SessionMiddleware` requires it; not installed. | `pip install itsdangerous` + added to `pyproject.toml` dependencies. |
| `/console/health` 500: `AttributeError: 'State' object has no attribute 'cfg'` in mounted API | `meta_api` is a nested Starlette app; `request.app` = the sub-app, `request.app.state.cfg` missing. `request.state` (scope state) also empty for sub-apps. | `make_meta_api(cfg)` factory: build the sub-app per site and set `api.state.cfg = cfg`; handlers read `request.app.state.cfg`. |
| `column "is_core" does not exist` on `__DocType` (dashboard 500) | `DeskData.doctypes()` selected `is_core`, but `__DocType` has no `is_core` (that's on Application/Module). | Select `is_child, is_single, is_tree` instead. |
| Login redirect followed -> 500 on `/` | After login success, `/` errored (see above); probe followed the 303. | Fixed the dashboard query; probes use cookie jar + follow. |
| `__User` insert: `null value in column "id" violates not-null` | `seed_administrator` omitted `id` (UUID NOT NULL). | Add `str(uuid.uuid4())` to insert. |
| `galaxy start` server never listening (process died, stale `.galaxy.pid`) | Spawned uvicorn crashed; PID file left behind. | Run uvicorn manually first to see the traceback (`python -m uvicorn --factory galaxy.web.serve:app_factory ...`); fix root cause; `is_running()` checks `os.kill(pid, 0)`. |
| Meta API returned 200 for unauthenticated request (test expected 401) | `_guard_admin` returned 303 redirect for API; TestClient followed to `/login` -> 200. **(Audit R2-12)** | `_guard_admin(request, redirect=False)` -> 401 JSON for APIs; 303 redirect only for HTML pages. |
| **First-run Administrator password printed to server logs** **(Audit #22)** | `app_factory` printed the generated password. | `galaxy start` now seeds + prints once on the operator terminal before spawning; server never prints it. |
| **No authorization - any authenticated user could see Console/API** **(Audit R2-12)** | Only `authenticated?` check. | `_require_administrator()` checks `__User.is_administrator`; Console + meta API admin-only (401/403). |
| **Session signing key fallback `"dev-secret-change-me"`** **(Audit R2-11)** | `os.environ.get("GALAXY_SECRET_KEY", default)`. | `resolve_secret_key()` (env:/file:/literal:), `ensure_site_secret()`: production **raises** on missing key; local generates `.galaxy_secret` file (with `mkdir(parents=True)`). |
| `ensure_site_secret` `FileNotFoundError` writing secret file | Parent dir of secret file didn't exist. | `secret_file.parent.mkdir(parents=True, exist_ok=True)` before write. |

---

## 9. Runtime metadata authority (audit R1-1)

| Issue | Cause | Fix |
|---|---|---|
| Desk/API read raw `__DocType`/`__DocField` directly; compiler only used by CLI/tests -> **two truths** | `galaxy/web/deskdata.py` queried bootstrap tables directly. | New `MetaService` (`galaxy/model/meta_service.py`): reads installed rows, applies overlays, calls `compile_doctype()` -> `CompiledMetaBundle`. `DeskData` exposes `doctype_bundle()/list_meta()`; Desk + Console + API all use compiled bundles. |

---

## 10. Tests / pytest

| Issue | Cause | Fix |
|---|---|---|
| `tests.test_bootstrap` shadowed by parent repo `E:\Projects\galaxy\tests` | Parent project's `tests/` package wins on sys.path. | Never `from tests.conftest import ...`; use direct package imports + local fixtures. |
| `test_schema_hash_changes_on_required_change` failed (hash equal) | Mutated `label.required` but `label` was **already** required in baseline -> no-op. | Mutate a non-required field (`namespace`). |
| `test_fresh_bootstrap_installs_kernel` asserted `kernel_version == 1` | Added kernel migration v2 (`__User`). | Compute expected version from `max(v for v, _, _ in KERNEL_MIGRATIONS)` and assert the `__User` table exists. |
| R1 tests failed `UndefinedTable` intermittently | `edit_file` silently dropped 4 of 7 `_bootstrap(site_config)` insertions. | Use a Python script to insert missing lines; re-grep to confirm. |
| Test file got corrupted tail again (`uto_commit=False,`) | Same `edit_file` tail-corruption issue. | Read tail, rewrite with `edit_file` exact match of the corrupted block. |

---

## 11. Audit-driven repair summary (the ZIP review)

The external audit produced 7 R1 + 6 R2 findings; all are fixed and covered by
tests in `tests/test_repair.py` (R1) and `tests/test_repair_r2.py` (R2):

- **R1-1** MetaService runtime authority -> `galaxy/model/meta_service.py`
- **R1-2** normal/child system-field injection fixed
- **R1-3** `creates_column` / child-table semantics
- **R1-4** Secret sensitive-by-default
- **R1-5** `effective_metadata_hash` + `schema_hash`
- **R1-6** `__Metadata Version` populated per DocType
- **R1-7** deterministic metadata upsert
- **R2-8** strict identifier validation + `psycopg.sql`
- **R2-9** per-site non-superuser role provisioning
- **R2-10** CLI DB params forwarded to site config
- **R2-11** `secret_key_ref` resolution; production fails closed
- **R2-12** Administrator-only Console/API

Also fixed from the audit's [orange] list: referential validation (R1-17),
capability-flag enforcement (R1-18), interactive `reset-password` (#21),
one-time password not in logs (#22), doctor checks package-vs-snapshot hash
(#20).

**Deferred (documented, not yet fixed):**
- Decimal/Currency float->Decimal (audit #15)
- Select validator shared-state model -> stateless registry + per-field options (audit #14, partially mitigated)
- Full schema signature incl. indexes/constraints/FKs (audit #19) - before F3
- Session/device model, CSRF, secure cookies (audit #23/#24) - F6

---

## 12. Recurring tool gotchas (this machine)

1. **`edit_file` is unreliable here**: occasionally reports success without
   persisting, silently drops edits (especially repeated same-value edits),
   or appends garbage to file tails. **Mitigation**: prefer `write_file` for
   full-file rewrites; use Python scripts (`pathlib` read/replace/write) for
   surgical multi-point edits; always re-verify with `findstr`/`grep` after
   editing.
2. **Inline `python -c` output can be swallowed** -> use script files.
3. **Non-ASCII in print() crashes** on this console -> ASCII-only output.
4. **Parent repo `E:\Projects\galaxy` shadows imports** (its `tests/`,
   `galaxy/` packages) -> always import `galaxy.*` submodules explicitly;
   run pytest from `Galaxy V1` with `tests/` as testpath (pyproject sets it).
5. **Postgres**: use `postgres`/`postgres` on localhost:5432 for admin;
   site DBs get dedicated roles. Test DB env overrides:
   `GALAXY_TEST_DB_HOST/PORT/USER/PASSWORD`.
6. **Server lifecycle**: `galaxy start` is detached; check with
   `tasklist | findstr python` + `netstat -ano | findstr :8000`; kill with
   `taskkill /pid <pid> /f`. Remember to stop background servers after work.
7. **Kernel schema version is 2** (v1 bootstrap objects, v2 `__User`).
   Adding future kernel changes = new versioned migration entry.

---

## 13. Key commands for quick recovery

```bash
# sanity checks
python -m galaxy.cli --version
python -c "import galaxy.web, galaxy.model.compiler, galaxy.bootstrap.site; print('ok')"

# run tests (needs Postgres; ~2 min)
python -m pytest tests/

# recreate the live site from scratch
python -m galaxy.cli stop --site live.local   # if running
python -m galaxy.cli site live.local          # provisions dedicated role
python -m galaxy.cli start --site live.local  # prints one-time admin password
# login Administrator at http://127.0.0.1:8000
python -m galaxy.cli reset-password --site live.local Administrator   # interactive

# doctor / metadata status
python -m galaxy.cli doctor --site live.local
python -m galaxy.cli meta --site live.local
```
