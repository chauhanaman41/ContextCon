"""Application settings and strict Meko Cloud boundary validation."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping
from urllib.parse import parse_qs, urlparse

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parents[1]


class ConfigurationError(RuntimeError):
    """Raised when required Meko Cloud or security configuration is missing or invalid."""


def _is_local_or_wildcard_host(host: str | None) -> bool:
    if not host:
        return True
    normalized = host.strip().lower().strip("[]")
    return normalized in {
        "localhost",
        "127.0.0.1",
        "::1",
        "0.0.0.0",
        "host.docker.internal",
    } or normalized.endswith(".local")


def validate_amp_dsn(
    dsn: str,
    *,
    expected_host: str,
    expected_port: int | None,
    label: str,
    allow_insecure_for_unit_test: bool = False,
) -> None:
    """Verify AMP DSN points to the designated writer with TLS verification enabled."""
    if not dsn:
        raise ConfigurationError(f"{label} is not configured")
    parsed = urlparse(dsn)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ConfigurationError(f"{label} must use postgres:// or postgresql:// scheme")
    if not parsed.hostname:
        raise ConfigurationError(f"{label} is missing hostname")
    if not allow_insecure_for_unit_test:
        if _is_local_or_wildcard_host(parsed.hostname):
            raise ConfigurationError(f"{label} cannot target localhost or wildcard host")
        if not expected_host:
            raise ConfigurationError("MEKO_AMP_WRITER_HOST must be configured")
        if parsed.hostname.lower() != expected_host.lower():
            raise ConfigurationError(
                f"{label} host mismatch: expected configured AMP writer host"
            )
        if expected_port is not None and (parsed.port or 5432) != expected_port:
            raise ConfigurationError(
                f"{label} port mismatch: expected configured AMP writer port"
            )
        params = parse_qs(parsed.query)
        sslmode = (params.get("sslmode") or [""])[0].lower()
        if sslmode != "verify-full" or len(params.get("sslmode", [])) != 1:
            raise ConfigurationError(f"{label} requires sslmode=verify-full")
        if {"host","hostaddr","port","service","dbname"} & params.keys():
            raise ConfigurationError(f"{label} cannot override the registered endpoint")


@dataclass(frozen=True)
class Settings:
    qh_mode: str
    meko_api_url: str
    meko_owner_api_key: str = field(repr=False)
    meko_agents_api_key: str = field(repr=False)
    meko_brand_datapack_id: str
    meko_raw_datapack_id: str
    meko_ops_datapack_id: str
    amp_postgres_dsn: str = field(repr=False)
    analyst_dsn: str = field(repr=False)
    guard_dsn: str = field(repr=False)
    hydrator_dsn: str = field(repr=False)
    measurement_dsn: str = field(repr=False)
    amp_admin_dsn: str = field(repr=False)
    meko_amp_database_id: str
    meko_amp_writer_host: str
    meko_amp_writer_port: int | None
    meko_deployment_sha256: str
    holdout_hmac_secret: str = field(repr=False)
    qh_operator_token: str = field(repr=False)
    qh_owner_subject: str
    model_base_url: str
    model_id: str
    model_api_key: str = field(repr=False)
    meko_manifest_key: str = ""
    allowed_origin: str = "http://localhost:3000"
    guard_wall_ms: int = 800
    workspace_roles: tuple[str,...] = ()
    agent_keys: dict[str,str] = field(default_factory=dict,repr=False)
    clerk_secret_key: str = ""
    clerk_issuer: str = ""
    clerk_jwks_url: str = ""
    clerk_audience: str = ""
    clerk_authorized_parties: tuple[str, ...] = ()
    plan_rate_limit_per_hour: int = 6
    mutation_rate_limit_per_minute: int = 30
    invite_ttl_hours: int = 72

    @classmethod
    def from_env(
        cls,
        env_file: Path | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> "Settings":
        file_values: dict[str, str] = {}
        target = env_file if env_file is not None else REPO_ROOT / ".env"
        if target.is_file():
            raw = dotenv_values(target)
            file_values = {k: str(v) for k, v in raw.items() if v is not None}

        source: Mapping[str, str] = os.environ if environ is None else environ
        # Local monorepo development shares the existing server-only Clerk key.
        # Never import the dashboard's operator credentials or change explicit test settings.
        local_ui = REPO_ROOT / "ui" / ".env.local"
        if (env_file is None and environ is None and local_ui.is_file()
                and not (source.get("CLERK_SECRET_KEY") or file_values.get("CLERK_SECRET_KEY"))):
            file_values["CLERK_SECRET_KEY"] = dotenv_values(local_ui).get("CLERK_SECRET_KEY") or ""

        def get(key: str, default: str = "") -> str:
            if key in source and source[key] != "":
                return source[key].strip()
            return file_values.get(key, default).strip()

        port_raw = get("MEKO_AMP_WRITER_PORT")
        port_val = int(port_raw) if port_raw.isdigit() else None
        wall_raw = get("QH_GUARD_WALL_MS", "800")
        wall_val = max(800, min(10_000, int(wall_raw))) if wall_raw.isdigit() else 800

        return cls(
            qh_mode=get("QH_MODE", "meko_cloud"),
            meko_api_url=get("MEKO_API_URL", "https://mcp.mekodata.ai/mcp"),
            meko_owner_api_key=get("MEKO_OWNER_API_KEY"),
            meko_agents_api_key=get("MEKO_AGENTS_API_KEY"),
            workspace_roles=tuple(x.strip() for x in get("QH_WORKSPACE_ROLES").split(",") if x.strip()),
            agent_keys={name:get("MEKO_"+name.upper()+"_KEY") for name in (
                "research","segmentation","copy","channel","analytics","promo_agent","winback_agent",
                "support_nurture_agent","onboarding_agent","analyst_agent")},
            meko_brand_datapack_id=get("MEKO_BRAND_DATAPACK_ID"),
            meko_raw_datapack_id=get("MEKO_RAW_DATAPACK_ID"),
            meko_ops_datapack_id=get("MEKO_OPS_DATAPACK_ID"),
            amp_postgres_dsn=get("AMP_POSTGRES_DSN"),
            analyst_dsn=get("ANALYST_DSN"),
            guard_dsn=get("GUARD_DSN"),
            hydrator_dsn=get("HYDRATOR_DSN"),
            measurement_dsn=get("MEASUREMENT_DSN"),
            amp_admin_dsn=get("AMP_ADMIN_DSN"),
            meko_amp_database_id=get("MEKO_AMP_DATABASE_ID"),
            meko_amp_writer_host=get("MEKO_AMP_WRITER_HOST"),
            meko_amp_writer_port=port_val,
            meko_manifest_key=get("MEKO_MANIFEST_KEY"),
            meko_deployment_sha256=get("MEKO_DEPLOYMENT_SHA256"),
            holdout_hmac_secret=get("HOLDOUT_HMAC_SECRET"),
            qh_operator_token=get("QH_OPERATOR_TOKEN"),
            qh_owner_subject=get("QH_OWNER_SUBJECT", "operator_local"),
            model_base_url=get("MODEL_BASE_URL"),
            model_id=get("MODEL_ID"),
            model_api_key=get("MODEL_API_KEY"),
            allowed_origin=get("QH_ALLOWED_ORIGIN", "http://localhost:3000"),
            guard_wall_ms=wall_val,
            clerk_secret_key=get("CLERK_SECRET_KEY"),
            clerk_issuer=get("CLERK_ISSUER"),
            clerk_jwks_url=get("CLERK_JWKS_URL"),
            clerk_audience=get("CLERK_AUDIENCE"),
            clerk_authorized_parties=tuple(
                p.strip() for p in get("CLERK_AUTHORIZED_PARTIES").split(",") if p.strip()
            ),
            plan_rate_limit_per_hour=max(1, int(get("QH_PLAN_RATE_LIMIT_PER_HOUR", "6") or "6")),
            mutation_rate_limit_per_minute=max(1, int(get("QH_MUTATION_RATE_LIMIT_PER_MINUTE", "30") or "30")),
            invite_ttl_hours=max(1, min(720, int(get("QH_INVITE_TTL_HOURS", "72") or "72"))),
        )

    def secret_values(self) -> tuple[str, ...]:
        return tuple(
            v
            for v in (
                self.meko_owner_api_key,
                self.meko_agents_api_key,
                *self.agent_keys.values(),
                self.amp_postgres_dsn,
                self.analyst_dsn,
                self.guard_dsn,
                self.hydrator_dsn,
                self.measurement_dsn,
                self.amp_admin_dsn,
                self.holdout_hmac_secret,
                self.qh_operator_token,
                self.clerk_secret_key,
                self.model_api_key,
            )
            if v
        )

    def datapack_id_map(self) -> dict[str, str]:
        return {
            "brand": self.meko_brand_datapack_id,
            "raw": self.meko_raw_datapack_id,
            "ops": self.meko_ops_datapack_id,
        }

    def validate_cloud_mode(self) -> list[str]:
        """Return list of missing or invalid readiness prerequisites (never reveals secrets)."""
        issues: list[str] = []
        if self.qh_mode != "meko_cloud":
            issues.append("QH_MODE must be 'meko_cloud'; no local campaign mode exists")
        parsed_url = urlparse(self.meko_api_url)
        if parsed_url.scheme != "https" or not parsed_url.hostname:
            issues.append("MEKO_API_URL must be an HTTPS endpoint")
        if not self.meko_owner_api_key:
            issues.append("MEKO_OWNER_API_KEY is missing")
        if not self.meko_agents_api_key:
            issues.append("MEKO_AGENTS_API_KEY is missing (requires a separate Meko user)")
        if (
            self.meko_owner_api_key
            and self.meko_agents_api_key
            and self.meko_owner_api_key == self.meko_agents_api_key
        ):
            issues.append("MEKO_AGENTS_API_KEY must differ from MEKO_OWNER_API_KEY")
        dp_ids = [
            self.meko_brand_datapack_id,
            self.meko_raw_datapack_id,
            self.meko_ops_datapack_id,
        ]
        if not all(dp_ids):
            issues.append("All three datapack IDs (brand, raw, ops) must be configured")
        elif len(set(dp_ids)) != 3:
            issues.append("Brand, raw, and ops datapack IDs must be three distinct UUIDs")
        if not self.meko_amp_database_id:
            issues.append("MEKO_AMP_DATABASE_ID is missing")
        if not self.meko_amp_writer_host or _is_local_or_wildcard_host(self.meko_amp_writer_host):
            issues.append("MEKO_AMP_WRITER_HOST must be a provisioned non-local AMP writer host")
        if not self.meko_deployment_sha256:
            issues.append("MEKO_DEPLOYMENT_SHA256 is not pinned")
        for label, dsn in (
            ("AMP_POSTGRES_DSN", self.amp_postgres_dsn),
            *(([("AMP_ADMIN_DSN",self.amp_admin_dsn)]) if self.amp_admin_dsn else []),
            ("ANALYST_DSN", self.analyst_dsn),
            ("GUARD_DSN", self.guard_dsn),
            ("HYDRATOR_DSN", self.hydrator_dsn),
            ("MEASUREMENT_DSN", self.measurement_dsn),
        ):
            try:
                validate_amp_dsn(
                    dsn,
                    expected_host=self.meko_amp_writer_host,
                    expected_port=self.meko_amp_writer_port,
                    label=label,
                )
            except (ConfigurationError, ValueError) as exc:
                issues.append(str(exc))
        databases = {urlparse(dsn).path for dsn in (self.amp_postgres_dsn, self.guard_dsn,
            self.analyst_dsn,self.hydrator_dsn,self.measurement_dsn,self.amp_admin_dsn) if dsn}
        if len(databases) != 1 or databases & {"", "/"}:
            issues.append("All AMP credentials must name the same database")
        if not self.holdout_hmac_secret or len(self.holdout_hmac_secret) < 16:
            issues.append("HOLDOUT_HMAC_SECRET must be set (>= 16 chars)")
        if not self.qh_operator_token or len(self.qh_operator_token) < 16:
            issues.append("QH_OPERATOR_TOKEN must be set (>= 16 chars)")
        if self.model_base_url and urlparse(self.model_base_url).scheme != "https":
            issues.append("MODEL_BASE_URL must use HTTPS")
        if not self.model_base_url or not self.model_id or not self.model_api_key:
            issues.append("MODEL_BASE_URL, MODEL_ID, and MODEL_API_KEY must all be configured")
        return issues

    def diagnostics_summary(self) -> dict[str, object]:
        """Safe non-secret configuration diagnostics."""
        issues = self.validate_cloud_mode()
        return {
            "qh_mode": self.qh_mode,
            "meko_api_url": self.meko_api_url,
            "owner_key_configured": bool(self.meko_owner_api_key),
            "agents_key_configured": bool(self.meko_agents_api_key),
            "distinct_keys": bool(
                self.meko_owner_api_key
                and self.meko_agents_api_key
                and self.meko_owner_api_key != self.meko_agents_api_key
            ),
            "datapacks_configured": {
                "brand": bool(self.meko_brand_datapack_id),
                "raw": bool(self.meko_raw_datapack_id),
                "ops": bool(self.meko_ops_datapack_id),
            },
            "amp_database_configured": bool(self.meko_amp_database_id and self.meko_amp_writer_host),
            "deployment_digest_pinned": bool(self.meko_deployment_sha256),
            "role_dsns_configured": {
                "app_rw": bool(self.amp_postgres_dsn),
                "analyst_ro": bool(self.analyst_dsn),
                "guard_ro": bool(self.guard_dsn),
                "hydrator_ro": bool(self.hydrator_dsn),
                "measurement_ro": bool(self.measurement_dsn),
                "admin": bool(self.amp_admin_dsn),
            },
            "model_configured": bool(self.model_base_url and self.model_id and self.model_api_key),
            "model_id": self.model_id or None,
            "model_base_url": self.model_base_url or None,
            "ready": len(issues) == 0,
            "issues": issues,
        }
