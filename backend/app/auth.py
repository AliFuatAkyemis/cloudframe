"""Microsoft Entra ID JWT authentication supporting organizational and personal accounts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import jwt
from fastapi import Header, HTTPException, status

from .secrets import AWSSecretsProvider

PERSONAL_MSA_TENANT_ID = "9188040d-6c67-4c5b-b112-36a304b66dad"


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


class EntraJWTVerifier:
    """Validates Microsoft Entra ID RS256 JWT tokens against tenant JWKS."""

    def __init__(
        self,
        secret_provider: AWSSecretsProvider,
        jwks_client_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self.secret_provider = secret_provider
        self._jwks_client_factory = jwks_client_factory or (
            lambda url: jwt.PyJWKClient(url, cache_keys=True)
        )
        self._jwks_clients: dict[str, Any] = {}

    def _get_jwks_client(self, authority_tenant: str) -> Any:
        if authority_tenant not in self._jwks_clients:
            jwks_url = (
                f"https://login.microsoftonline.com/{authority_tenant}/discovery/v2.0/keys"
            )
            self._jwks_clients[authority_tenant] = self._jwks_client_factory(jwks_url)
        return self._jwks_clients[authority_tenant]

    def verify_token(self, token: str) -> AuthenticatedUser:
        """Validate token signature, issuer, audience, and expiration."""
        secrets = self.secret_provider.get_secrets()
        tenant_cfg = (secrets.entra_tenant_id or "").strip()
        if not tenant_cfg or not secrets.entra_client_id:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication is enabled but Entra ID configuration is missing.",
            )

        valid_audiences = [secrets.entra_client_id, f"api://{secrets.entra_client_id}"]
        if secrets.entra_api_audience:
            valid_audiences.append(secrets.entra_api_audience)

        normalized_tenant = tenant_cfg.lower()
        is_multi_or_msa = normalized_tenant in {"common", "consumers", "organizations"}

        try:
            jwks_client = self._get_jwks_client(tenant_cfg)
            signing_key = jwks_client.get_signing_key_from_jwt(token)

            if is_multi_or_msa:
                claims = jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["RS256"],
                    audience=valid_audiences,
                    options={"require": ["exp", "iss", "aud"]},
                )
                tid = str(claims.get("tid") or "").strip().lower()
                iss = str(claims.get("iss") or "").strip()
                if not tid:
                    raise jwt.InvalidIssuerError("Token missing tid claim.")
                if normalized_tenant == "consumers" and tid != PERSONAL_MSA_TENANT_ID:
                    raise jwt.InvalidIssuerError("Token tenant is not personal MSA.")
                if normalized_tenant == "organizations" and tid == PERSONAL_MSA_TENANT_ID:
                    raise jwt.InvalidIssuerError("Personal MSA rejected for organizations.")
                allowed_iss = {
                    f"https://login.microsoftonline.com/{tid}/v2.0",
                    f"https://sts.windows.net/{tid}/",
                }
                if iss not in allowed_iss:
                    raise jwt.InvalidIssuerError("Issuer does not match token tenant.")
            else:
                valid_issuers = [
                    f"https://login.microsoftonline.com/{tenant_cfg}/v2.0",
                    f"https://sts.windows.net/{tenant_cfg}/",
                ]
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
