"""Unit tests for Clerk RS256 JWT verification, owner auto-provisioning, invites, rate limits, and jobs."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import time

from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
from jwt.algorithms import RSAAlgorithm
import pytest

from src.auth import AuthError, ClerkVerifier, Principal, verify_bearer_token
from src.services.auth_workspace import (
    ALL_ROLES,
    InviteError,
    PermissionDeniedError,
    RateLimitError,
    WorkspaceMembership,
    _hash_token,
    tenant_key_for_workspace,
)


def _generate_rsa_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    jwk = json.loads(RSAAlgorithm.to_jwk(public_key))
    jwk["kid"] = "test-kid-1"
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"
    return private_key, jwk


def test_clerk_verifier_accepts_valid_rs256_and_rejects_bad_tokens(monkeypatch):
    private_key, jwk = _generate_rsa_keypair()
    verifier = ClerkVerifier(
        issuer="https://clerk.example.test",
        authorized_parties=("https://app.example.test",),
    )
    monkeypatch.setattr(
        verifier,
        "_fetch_jwks",
        lambda: {"test-kid-1": RSAAlgorithm.from_jwk(jwk)},
    )
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": "user_abc123",
            "iss": "https://clerk.example.test",
            "azp": "https://app.example.test",
            "email": "Owner@Example.com",
            "name": "Aman",
            "nbf": now - 5,
            "exp": now + 300,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-kid-1"},
    )
    principal = verifier.verify(token)
    assert principal.user_id == "user_abc123"
    assert principal.email == "owner@example.com"
    assert principal.display_name == "Aman"
    assert principal.is_operator is False

    # Wrong azp rejected
    bad_azp = jwt.encode(
        {
            "sub": "user_abc123",
            "iss": "https://clerk.example.test",
            "azp": "https://evil.example.test",
            "exp": now + 300,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-kid-1"},
    )
    with pytest.raises(AuthError, match="azp"):
        verifier.verify(bad_azp)

    # Expired token rejected
    expired = jwt.encode(
        {
            "sub": "user_abc123",
            "iss": "https://clerk.example.test",
            "exp": now - 10,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-kid-1"},
    )
    with pytest.raises(AuthError, match="expired"):
        verifier.verify(expired)

    # Wrong issuer rejected
    bad_iss = jwt.encode(
        {
            "sub": "user_abc123",
            "iss": "https://other.example.test",
            "exp": now + 300,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-kid-1"},
    )
    with pytest.raises(AuthError):
        verifier.verify(bad_iss)


def test_verify_bearer_token_supports_operator_and_clerk(monkeypatch):
    private_key, jwk = _generate_rsa_keypair()
    verifier = ClerkVerifier(issuer="https://clerk.example.test")
    monkeypatch.setattr(
        verifier,
        "_fetch_jwks",
        lambda: {"test-kid-1": RSAAlgorithm.from_jwk(jwk)},
    )
    op = verify_bearer_token(
        "Bearer op-secret-token-123456",
        operator_token="op-secret-token-123456",
        owner_subject="operator_local",
        clerk_verifier=verifier,
    )
    assert op.is_operator is True
    assert op.user_id == "operator_local"

    now = int(time.time())
    clerk_jwt = jwt.encode(
        {"sub": "user_xyz", "iss": "https://clerk.example.test", "exp": now + 300},
        private_key,
        algorithm="RS256",
        headers={"kid": "test-kid-1"},
    )
    user = verify_bearer_token(
        f"Bearer {clerk_jwt}",
        operator_token="op-secret-token-123456",
        owner_subject="operator_local",
        clerk_verifier=verifier,
    )
    assert user.is_operator is False
    assert user.user_id == "user_xyz"


def test_tenant_isolation_and_hash_properties():
    assert tenant_key_for_workspace("ops-dp", None) == "ops-dp"
    assert tenant_key_for_workspace("ops-dp", "ws_a") == "ops-dp:ws:ws_a"
    assert tenant_key_for_workspace("ops-dp", "ws_a") != tenant_key_for_workspace("ops-dp", "ws_b")
    assert len(_hash_token("raw-invite-secret")) == 64
    assert _hash_token("raw-invite-secret") != "raw-invite-secret"
    assert set(ALL_ROLES) == {"lifecycle", "operations", "support", "sales", "privacy"}


def test_authoritative_workspace_roles():
    from src.services.auth_workspace import member_roles

    assert member_roles({"is_owner": True, "roles": ["support"]}) == ALL_ROLES
    assert member_roles({"is_owner": False, "roles": ["support", "extra"]}) == ("support",)
    assert member_roles({"is_owner": False, "roles": []}) == ()


def test_mcp_token_boundary(monkeypatch):
    private, jwk = _generate_rsa_keypair()
    issuer = "https://clerk.example.test"
    resource = "https://api.example.test/mcp"
    verifier = ClerkVerifier(issuer=issuer)
    monkeypatch.setattr(verifier, "_fetch_jwks", lambda: {"key": RSAAlgorithm.from_jwk(jwk)})

    def signed(aud, typ="at+jwt"):
        return jwt.encode({"sub":"user_test","iss":issuer,"exp":int(time.time())+60,"aud":aud},
                          private,algorithm="RS256",headers={"kid":"key","typ":typ})

    assert verifier.verify(signed(resource),resource=resource).user_id=="user_test"
    for token in [signed("other"), signed([resource,"other"]), signed(resource,"JWT")]:
        with pytest.raises(AuthError):
            verifier.verify(token,resource=resource)
    with pytest.raises(AuthError):
        verifier.verify(signed(resource))
