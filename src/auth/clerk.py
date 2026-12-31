"""Real Clerk RS256 JWT verification via JWKS with TTL caching."""
from __future__ import annotations

from dataclasses import dataclass, replace
from urllib.parse import quote
import hmac
import threading
import time
from typing import Any

import httpx
import jwt
from jwt.algorithms import RSAAlgorithm


class AuthError(RuntimeError):
    """Raised when a bearer token is missing, malformed, expired, or untrusted."""


@dataclass(frozen=True)
class Principal:
    user_id: str
    email: str | None = None
    display_name: str | None = None
    is_operator: bool = False
    issuer: str | None = None


def verified_invitee(principal: Principal, secret: str) -> Principal:
    """Resolve the verified primary address even for sessions without email claims."""
    if not secret:
        raise RuntimeError("Clerk invitation verification is not configured.")
    response = httpx.get(
        "https://api.clerk.com/v1/users/" + quote(principal.user_id, safe=""),
        headers={"Authorization": "Bearer " + secret}, timeout=10,
    )
    response.raise_for_status()
    user = response.json()
    primary = user.get("primary_email_address_id")
    if user.get("id") == principal.user_id and primary:
        for item in user.get("email_addresses", []):
            if item.get("id") == primary and (item.get("verification") or {}).get("status") == "verified":
                return replace(principal, email=item["email_address"].strip().lower())
    raise PermissionError("Verify your primary Clerk email before accepting this invitation.")


class ClerkVerifier:
    """Verifies Clerk session JWTs against the instance JWKS endpoint."""

    def __init__(
        self,
        *,
        issuer: str,
        jwks_url: str | None = None,
        audience: str | None = None,
        authorized_parties: tuple[str, ...] = (),
        cache_ttl_seconds: int = 300,
        timeout_seconds: float = 5.0,
    ) -> None:
        self.issuer = issuer.rstrip("/")
        self.jwks_url = (jwks_url or f"{self.issuer}/.well-known/jwks.json").strip()
        self.audience = (audience or "").strip() or None
        self.authorized_parties = tuple(p.rstrip("/") for p in authorized_parties if p.strip())
        self.cache_ttl_seconds = cache_ttl_seconds
        self.timeout_seconds = timeout_seconds
        self._lock = threading.Lock()
        self._keys: dict[str, Any] = {}
        self._fetched_at: float = 0.0

    def _fetch_jwks(self) -> dict[str, Any]:
        try:
            resp = httpx.get(self.jwks_url, timeout=self.timeout_seconds)
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            raise AuthError(f"Unable to fetch Clerk JWKS ({type(exc).__name__})") from exc
        raw_keys = payload.get("keys")
        if not isinstance(raw_keys, list) or not raw_keys:
            raise AuthError("Clerk JWKS response contained no keys")
        parsed: dict[str, Any] = {}
        for item in raw_keys:
            if isinstance(item, dict) and item.get("kid"):
                parsed[str(item["kid"])] = RSAAlgorithm.from_jwk(item)
        if not parsed:
            raise AuthError("Clerk JWKS response contained no usable RSA keys")
        return parsed

    def _get_key(self, kid: str) -> Any:
        now = time.monotonic()
        with self._lock:
            stale = (now - self._fetched_at) > self.cache_ttl_seconds
            if self._keys and not stale and kid in self._keys:
                return self._keys[kid]
        keys = self._fetch_jwks()
        with self._lock:
            self._keys = keys
            self._fetched_at = time.monotonic()
            key = self._keys.get(kid)
        if key is None:
            raise AuthError("Token signing key not found in Clerk JWKS")
        return key

    def verify(self, token: str, *, resource: str | None = None) -> Principal:
        if not token or token.count(".") != 2:
            raise AuthError("Malformed session token")
        try:
            header = jwt.get_unverified_header(token)
        except jwt.InvalidTokenError as exc:
            raise AuthError("Invalid JWT header") from exc
        typ = str(header.get("typ", "")).lower()
        if resource:
            if typ not in {"at+jwt", "application/at+jwt"}:
                raise AuthError("OAuth access token required")
        elif typ not in {"jwt", ""}:
            raise AuthError("Session JWT required")
        alg = header.get("alg")
        kid = header.get("kid")
        if alg != "RS256" or not kid:
            raise AuthError("Unsupported JWT algorithm or missing key id")
        key = self._get_key(str(kid))
        options: dict[str, Any] = {
            "verify_signature": True,
            "verify_exp": True,
            "verify_nbf": True,
            "verify_iss": True,
            "verify_aud": bool(resource or self.audience),
            "require": ["sub", "exp", "iss"],
        }
        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=resource or self.audience,
                options=options,
                leeway=5,  # Account for small issuer / API clock differences.
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthError("Session token expired") from exc
        except jwt.InvalidTokenError as exc:
            raise AuthError("Invalid session token") from exc

        azp = claims.get("azp")
        if resource and claims.get("aud") not in (resource, [resource]):
            raise AuthError("Unexpected OAuth audience")
        if not resource and self.authorized_parties and azp and str(azp).rstrip("/") not in self.authorized_parties:
            raise AuthError("Token authorized party (azp) is not allowed")

        user_id = str(claims.get("sub") or "").strip()
        if not user_id:
            raise AuthError("Token missing subject claim")
        email = claims.get("email") or claims.get("primary_email")
        if not email:
            emails = claims.get("email_addresses")
            if isinstance(emails, list) and emails:
                email = str(emails[0])
        name = claims.get("name") or claims.get("full_name") or claims.get("first_name")
        return Principal(
            user_id=user_id,
            email=str(email).strip().lower() if email else None,
            display_name=str(name).strip() if name else None,
            is_operator=False,
            issuer=str(claims.get("iss") or self.issuer),
        )


def verify_bearer_token(
    authorization: str | None,
    *,
    operator_token: str,
    owner_subject: str,
    clerk_verifier: ClerkVerifier | None,
) -> Principal:
    """Authenticate either a verified Clerk JWT or the server-only operator token."""
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthError("Missing bearer token")
    presented = authorization[7:].strip()
    if not presented:
        raise AuthError("Empty bearer token")

    # Local/CLI automation token (never exposed to browser clients when Clerk is enabled).
    if operator_token and hmac.compare_digest(presented, operator_token):
        return Principal(user_id=owner_subject, is_operator=True)

    # Real Clerk session JWT.
    if clerk_verifier is not None:
        return clerk_verifier.verify(presented)

    raise AuthError("Invalid bearer token")
