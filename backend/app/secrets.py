"""AWS Secrets Manager provider for Entra ID and GCP Firestore credentials."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RuntimeSecrets:
    """Runtime secret bundle stored in AWS Secrets Manager."""

    entra_tenant_id: str = ""
    entra_client_id: str = ""
    entra_api_audience: str = ""
    gcp_project_id: str = ""
    gcp_service_account_json: str = ""


class AWSSecretsProvider:
    """Loads and caches runtime secrets from AWS Secrets Manager with env fallback."""

    def __init__(
        self,
        secret_arn: str,
        region_name: str,
        fallback: RuntimeSecrets | None = None,
        cache_ttl_seconds: int = 300,
        client: Any | None = None,
    ) -> None:
        self.secret_arn = secret_arn
        self.region_name = region_name
        self.fallback = fallback or RuntimeSecrets()
        self.cache_ttl_seconds = cache_ttl_seconds
        self._client = client
        self._cached: RuntimeSecrets | None = None
        self._expires_at: float = 0.0

    def _get_client(self) -> Any:
        if self._client is None:
            import boto3  # Lazy import so local mode needs no boto3.

            self._client = boto3.client("secretsmanager", region_name=self.region_name)
        return self._client

    def get_secrets(self) -> RuntimeSecrets:
        """Return cached RuntimeSecrets or fetch from AWS Secrets Manager."""
        now = time.monotonic()
        if self._cached is not None and now < self._expires_at:
            return self._cached

        if self.secret_arn:
            response = self._get_client().get_secret_value(SecretId=self.secret_arn)
            payload = json.loads(response.get("SecretString") or "{}")
            sa_raw = payload.get("gcp_service_account_json", "")
            if isinstance(sa_raw, dict):
                sa_json = json.dumps(sa_raw)
            else:
                sa_json = str(sa_raw).strip()

            secrets = RuntimeSecrets(
                entra_tenant_id=str(payload.get("entra_tenant_id", "")).strip(),
                entra_client_id=str(payload.get("entra_client_id", "")).strip(),
                entra_api_audience=str(payload.get("entra_api_audience", "")).strip(),
                gcp_project_id=str(payload.get("gcp_project_id", "")).strip(),
                gcp_service_account_json=sa_json,
            )
        else:
            secrets = self.fallback

        self._cached = secrets
        self._expires_at = now + self.cache_ttl_seconds
        return secrets
