"""Microsoft Entra ID JWT authentication and HMAC webhook verification."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from typing import Any, Callable

import jwt
from fastapi import Header, HTTPException, status

from .secrets import SecretManagerProvider


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified user identity extracted from an Entra ID JWT or local dev bypass."""

    user_id: str
    email: str
    name: str


LOCAL_DEV_USER = AuthenticatedUser(
    user_id="local-dev-user",
    email="local@cloudframe.dev",
    name="Local Photographer",
)


def compute_webhook_signature(body: bytes, secret: str) -> str:
    """Compute SHA-256 HMAC header value for AWS->GCP internal callbacks."""
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_webhook_signature(
    body: bytes,
    signature_header: str | None,
    secret: str,
) -> bool:
    """Constant-time verification of X-CloudFrame-Signature header."""
    if not signature_header or not secret:
        return False
    expected = compute_webhook_signature(body, secret)
    return hmac.compare_digest(signature_header.strip(), expected)


class EntraJWTVerifier:
    """Validates Microsoft Entra ID RS256 JWT tokens against tenant JWKS."""

    def __init__(
        self,
        secret_provider: SecretManagerProvider,
        jwks_client_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self.secret_provider = secret_provider
        self._jwks_client_factory = jwks_client_factory or (
            lambda url: jwt.PyJWKClient(url, cache_keys=True)
        )
        self._jwks_clients: dict[str, Any] = {}

    def _get_jwks_client(self, tenant_id: str) -> Any:
        if tenant_id not in self._jwks_clients:
            jwks_url = f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
            self._jwks_clients[tenant_id] = self._jwks_client_factory(jwks_url)
        return self._jwks_clients[tenant_id]

    def verify_token(self, token: str) -> AuthenticatedUser:
        """Validate token signature, issuer, audience, and expiration."""
        secrets = self.secret_provider.get_secrets()
        if not secrets.entra_tenant_id or not secrets.entra_client_id:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication is enabled but Entra ID configuration is missing.",
            )

        valid_issuers = [
            f"https://login.microsoftonline.com/{secrets.entra_tenant_id}/v2.0",
            f"https://sts.windows.net/{secrets.entra_tenant_id}/",
        ]
        valid_audiences = [secrets.entra_client_id, f"api://{secrets.entra_client_id}"]
        if secrets.entra_api_audience:
            valid_audiences.append(secrets.entra_api_audience)

        try:
            jwks_client = self._get_jwks_client(secrets.entra_tenant_id)
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=valid_audiences,
                issuer=valid_issuers,
                options={"require": ["exp", "iss", "aud"]},
            )
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

        user_id = str(claims.get("oid") or claims.get("sub") or "").strip()
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token is missing user identifier.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        email = str(
            claims.get("preferred_username")
            or claims.get("email")
            or claims.get("upn")
            or ""
        ).strip()
        name = str(claims.get("name") or email or "CloudFrame User").strip()
        return AuthenticatedUser(user_id=user_id, email=email, name=name)


def build_auth_dependency(
    auth_enabled: bool,
    verifier: EntraJWTVerifier | None,
) -> Callable[..., AuthenticatedUser]:
    """Build a FastAPI dependency that resolves the current authenticated user."""

    def get_current_user(
        authorization: str | None = Header(default=None),
    ) -> AuthenticatedUser:
        if not auth_enabled:
            return LOCAL_DEV_USER

        if verifier is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication verifier is not configured.",
            )

        if not authorization:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authorization header is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authorization header must use Bearer scheme.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return verifier.verify_token(token.strip())

    return get_current_user
