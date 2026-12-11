"""GCP Secret Manager provider for Entra ID, AWS S3 signer keys, and webhook secret."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RuntimeSecrets:
    """Runtime secret bundle fetched from GCP Secret Manager."""

    entra_tenant_id: str = ""
    entra_client_id: str = ""
    entra_api_audience: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    webhook_secret: str = ""


class SecretManagerProvider:
    """Loads and caches secrets from GCP Secret Manager with local env fallback."""

    def __init__(
        self,
        secret_name: str,
        fallback: RuntimeSecrets | None = None,
        cache_ttl_seconds: int = 300,
        client: Any | None = None,
    ) -> None:
        self.secret_name = secret_name
        self.fallback = fallback or RuntimeSecrets()
        self.cache_ttl_seconds = cache_ttl_seconds
        self._client = client
        self._cached: RuntimeSecrets | None = None
        self._expires_at: float = 0.0

    def _get_client(self) -> Any:
        if self._client is None:
            from google.cloud import secretmanager  # Lazy import for local mode.

            self._client = secretmanager.SecretManagerServiceClient()
        return self._client

    def get_secrets(self) -> RuntimeSecrets:
        """Return cached RuntimeSecrets or fetch the latest version from Secret Manager."""
        now = time.monotonic()
        if self._cached is not None and now < self._expires_at:
            return self._cached

        if self.secret_name:
            response = self._get_client().access_secret_version(
                request={"name": self.secret_name}
            )
            payload = json.loads(response.payload.data.decode("utf-8"))
            secrets = RuntimeSecrets(
                entra_tenant_id=str(payload.get("entra_tenant_id", "")).strip(),
                entra_client_id=str(payload.get("entra_client_id", "")).strip(),
                entra_api_audience=str(payload.get("entra_api_audience", "")).strip(),
                aws_access_key_id=str(payload.get("aws_access_key_id", "")).strip(),
                aws_secret_access_key=str(payload.get("aws_secret_access_key", "")).strip(),
                webhook_secret=str(payload.get("webhook_secret", "")).strip(),
            )
        else:
            secrets = self.fallback

        self._cached = secrets
        self._expires_at = now + self.cache_ttl_seconds
        return secrets
