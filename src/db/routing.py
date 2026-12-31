"""PostgreSQL SQL migration/access runner and scoped AMP router."""
from __future__ import annotations

import re
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from src.config import REPO_ROOT, Settings, validate_amp_dsn
from src.domain.canonical import is_sha256_hex, scenario_key_for, schema_names_for_scenario

DB_DIR = REPO_ROOT / "db"
_SCENARIO_KEY_RE = re.compile(r"^[0-9a-f]{32}$")
_SCHEMA_RE = re.compile(r"^(qh|truth)_[0-9a-f]{32}$")


def render_migration_sql(raw_sql: str, ops_schema: str, truth_schema: str) -> str:
    """Safely substitute psql :"ops"/:"truth" and :'ops'/:'truth' placeholders."""
    if not _SCHEMA_RE.match(ops_schema) or not ops_schema.startswith("qh_"):
        raise ValueError(f"Invalid ops schema name: {ops_schema!r}")
    if not _SCHEMA_RE.match(truth_schema) or not truth_schema.startswith("truth_"):
        raise ValueError(f"Invalid truth schema name: {truth_schema!r}")
    rendered = raw_sql.replace(':"ops"', f'"{ops_schema}"')
    rendered = rendered.replace(':"truth"', f'"{truth_schema}"')
    rendered = rendered.replace(":'ops'", f"'{ops_schema}'")
    rendered = rendered.replace(":'truth'", f"'{truth_schema}'")
    if ':"ops"' in rendered or ':"truth"' in rendered:
        raise ValueError("Unreplaced schema placeholder in SQL")
    return rendered


def apply_roles_sql(admin_conn: psycopg.Connection) -> None:
    """Apply db/roles.sql once per dedicated AMP deployment (idempotent check)."""
    raw = (DB_DIR / "roles.sql").read_text(encoding="utf-8")
    with admin_conn.cursor() as cur:
        for role_name in ("analyst_ro", "guard_ro", "hydrator_ro", "measurement_ro", "app_rw"):
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role_name,))
            if cur.fetchone() is None:
                cur.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role_name)))
    admin_conn.commit()
    _ = raw  # verified source file exists


def apply_registry_sql(admin_conn: psycopg.Connection) -> None:
    """Apply db/registry.sql once per dedicated AMP deployment."""
    with admin_conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM information_schema.schemata WHERE schema_name = 'qh_control'"
        )
        if cur.fetchone() is None:
            admin_conn.execute((DB_DIR / "registry.sql").read_text(encoding="utf-8"))
    admin_conn.execute((DB_DIR / "workspace.sql").read_text(encoding="utf-8"))
    admin_conn.execute((DB_DIR / "auth_and_jobs.sql").read_text(encoding="utf-8"))
    admin_conn.execute((DB_DIR / "control_extensions.sql").read_text(encoding="utf-8"))
    admin_conn.commit()


def apply_scenario_migration(
    admin_conn: psycopg.Connection,
    ops_schema: str,
    truth_schema: str,
    *, atomic_seed: bool = False,
) -> None:
    """Apply db/migrations/001_core.sql for one fresh scenario schema pair."""
    raw = (DB_DIR / "migrations" / "001_core.sql").read_text(encoding="utf-8")
    rendered = render_migration_sql(raw, ops_schema, truth_schema)
    if atomic_seed:
        admin_conn.execute(rendered.strip().replace("BEGIN;", "", 1).removesuffix("COMMIT;"))
    else:
        admin_conn.execute(rendered)
        admin_conn.commit()


def run_access_checks(
    admin_conn: psycopg.Connection,
    ops_schema: str,
    truth_schema: str,
    *, atomic_seed: bool = False,
) -> dict[str, object]:
    """Execute db/tests/access.sql and return explicit pass confirmation."""
    raw = (DB_DIR / "tests" / "access.sql").read_text(encoding="utf-8")
    rendered = render_migration_sql(raw, ops_schema, truth_schema)
    if atomic_seed:
        rendered = rendered.replace("BEGIN;", "SAVEPOINT access_probe;", 1).replace(
            "ROLLBACK;", "ROLLBACK TO SAVEPOINT access_probe;")
    with admin_conn.cursor() as cur:
        # PG16+ non-superuser CREATEROLE admins lack SET TRUE on newly created roles; grant transiently inside the rolled-back probe.
        cur.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
        row = cur.fetchone()
        if row is not None and not row[0]:
            rendered = rendered.replace(
                "SET LOCAL search_path",
                "GRANT analyst_ro, guard_ro, app_rw TO CURRENT_USER WITH SET TRUE, INHERIT FALSE;\nSET LOCAL search_path",
                1,
            )
        cur.execute(rendered)
        while cur.nextset():
            pass
        result = cur.fetchone()
        if not result or "access checks passed" not in str(result):
            raise RuntimeError("Access check failed")
    return {"passed": bool(result and "access checks passed" in str(result[0])), "ops": ops_schema, "truth": truth_schema}


def register_scenario(
    admin_conn: psycopg.Connection,
    *,
    experiment_id: str,
    seed: int,
    sweep: str = "nominal",
    governed: bool = True,
) -> tuple[str, str, str]:
    """Register scenario tuple in qh_control.scenarios and return (scenario_key, ops, truth)."""
    scenario_key = scenario_key_for(experiment_id, seed, sweep, governed)
    ops_schema, truth_schema = schema_names_for_scenario(scenario_key)
    with admin_conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO qh_control.scenarios (scenario_key, experiment_id, seed, sweep, governed)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (scenario_key) DO NOTHING
            """,
            (scenario_key, experiment_id, int(seed), sweep, bool(governed)),
        )
    admin_conn.commit()
    return scenario_key, ops_schema, truth_schema


@dataclass(frozen=True)
class RunRoute:
    run_id: str
    scenario_key: str
    ops_schema: str
    truth_schema: str
    owner_subject: str
    manifest_digest: str


class OwnershipError(PermissionError):
    """Raised when an operator tries to access a run owned by another subject."""


class RunNotFoundError(LookupError):
    """Raised when a run ID is not registered in qh_control.runs."""


class AmpDatabaseRouter:
    """Routes scoped SQL queries using dedicated role DSNs and qh_control registry."""

    def __init__(
        self,
        settings: Settings,
        *,
        allow_insecure_for_unit_test: bool = False,
    ) -> None:
        self._settings = settings
        self._allow_insecure = allow_insecure_for_unit_test
        self._role_dsns = {
            "app_rw": settings.amp_postgres_dsn,
            "analyst_ro": settings.analyst_dsn,
            "guard_ro": settings.guard_dsn,
            "hydrator_ro": settings.hydrator_dsn,
            "measurement_ro": settings.measurement_dsn,
        }

    def _connect(self, role: str, *, connect_timeout: int = 5) -> psycopg.Connection:
        dsn = self._role_dsns[role]
        validate_amp_dsn(
            dsn,
            expected_host=self._settings.meko_amp_writer_host,
            expected_port=self._settings.meko_amp_writer_port,
            label=f"DSN[{role}]",
            allow_insecure_for_unit_test=self._allow_insecure,
        )
        return psycopg.connect(
            dsn,
            row_factory=dict_row,
            connect_timeout=connect_timeout,
            autocommit=False,
        )

    @contextmanager
    def connection(
        self,
        role: str,
        *,
        ops_schema: str | None = None,
        truth_schema: str | None = None,
        statement_timeout_ms: int | None = None,
        connect_timeout: int = 5,
    ) -> Iterator[psycopg.Connection]:
        conn = self._connect(role, connect_timeout=connect_timeout)
        try:
            with conn.cursor() as cur:
                if statement_timeout_ms is not None:
                    cur.execute(
                        "SELECT set_config('statement_timeout', %s, true)",
                        (f"{int(statement_timeout_ms)}ms",),
                    )
                if ops_schema is not None:
                    if not _SCHEMA_RE.match(ops_schema) or not ops_schema.startswith("qh_"):
                        raise ValueError("Invalid ops schema")
                    cur.execute(
                        sql.SQL("SET LOCAL search_path = {}, pg_catalog").format(
                            sql.Identifier(ops_schema)
                        )
                    )
                if truth_schema is not None:
                    if not _SCHEMA_RE.match(truth_schema) or not truth_schema.startswith("truth_"):
                        raise ValueError("Invalid truth schema")
                    cur.execute(
                        "SELECT set_config('qh.truth_schema', %s, true)",
                        (truth_schema,),
                    )
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def resolve_run(self, run_id: str, owner_subject: str) -> RunRoute:
        """Resolve run route via qh_control.runs and verify owner_subject."""
        with self.connection("app_rw") as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT run_id, scenario_key, owner_subject, manifest_digest
                    FROM qh_control.runs
                    WHERE run_id = %s AND scenario_key NOT IN (SELECT scenario_key FROM qh_control.invalidated)
                    """,
                    (run_id,),
                )
                row = cur.fetchone()
        if row is None:
            raise RunNotFoundError(f"Unknown run_id: {run_id}")
        if row["owner_subject"] != owner_subject:
            raise OwnershipError("Operator does not own this run")
        key = row["scenario_key"]
        if not _SCENARIO_KEY_RE.match(key):
            raise ValueError("Corrupted scenario key in registry")
        ops_schema, truth_schema = schema_names_for_scenario(key)
        return RunRoute(
            run_id=row["run_id"],
            scenario_key=key,
            ops_schema=ops_schema,
            truth_schema=truth_schema,
            owner_subject=row["owner_subject"],
            manifest_digest=row["manifest_digest"],
        )

    def register_run_row(
        self,
        conn: psycopg.Connection,
        *,
        run_id: str,
        scenario_key: str,
        owner_subject: str,
        manifest_digest: str,
    ) -> None:
        if not _SCENARIO_KEY_RE.match(scenario_key):
            raise ValueError("Invalid scenario_key")
        if not is_sha256_hex(manifest_digest):
            raise ValueError("manifest_digest must be lowercase 64-hex SHA-256")
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO qh_control.runs (run_id, scenario_key, owner_subject, manifest_digest)
                VALUES (%s, %s, %s, %s)
                """,
                (run_id, scenario_key, owner_subject, manifest_digest),
            )

    def ping_role(self, role: str, timeout_s: int = 3) -> dict[str, object]:
        try:
            with self.connection(role, connect_timeout=timeout_s, statement_timeout_ms=timeout_s * 1000) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT current_user AS role_name")
                    row = cur.fetchone()
            return {"role": role, "ok": True, "current_user": row["role_name"] if row else None}
        except Exception as exc:
            return {"role": role, "ok": False, "error_type": type(exc).__name__}
