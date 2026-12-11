"""Lightweight Google Cloud Firestore REST v1 client using Service Account JWT auth."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

import jwt

HttpRequestFn = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


def _default_http_request(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None = None,
) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return int(resp.status), resp.read()
    except urllib.error.HTTPError as err:
        return int(err.code), err.read()


def encode_firestore_value(value: Any) -> dict[str, Any]:
    """Convert a Python primitive into a Firestore REST Value object."""
    if value is None:
        return {"nullValue": None}
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    return {"stringValue": str(value)}


def decode_firestore_value(val: dict[str, Any]) -> Any:
    """Convert a Firestore REST Value object back into a Python primitive."""
    if "nullValue" in val:
        return None
    if "booleanValue" in val:
        return bool(val["booleanValue"])
    if "integerValue" in val:
        return int(val["integerValue"])
    if "doubleValue" in val:
        return float(val["doubleValue"])
    if "stringValue" in val:
        return str(val["stringValue"])
    return None


def encode_fields(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Serialize a Python dict into Firestore document fields."""
    return {k: encode_firestore_value(v) for k, v in data.items()}


def decode_document(doc: dict[str, Any]) -> dict[str, Any]:
    """Deserialize a Firestore REST Document response into a flat Python dict."""
    raw_fields = doc.get("fields", {})
    decoded = {k: decode_firestore_value(v) for k, v in raw_fields.items()}
    name = str(doc.get("name", ""))
    if name and not decoded.get("id"):
        decoded["id"] = name.rsplit("/", 1)[-1]
    return decoded


class FirestoreRestClient:
    """Cross-cloud Firestore client for AWS Lambda (no grpcio dependency)."""

    def __init__(
        self,
        project_id: str,
        service_account_json: str,
        collection_name: str = "photos",
        http_request: HttpRequestFn | None = None,
    ) -> None:
        self.project_id = project_id
        self.service_account_json = service_account_json
        self.collection_name = collection_name
        self._http_request = http_request or _default_http_request
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0

    def _get_access_token(self) -> str:
        now = time.time()
        if self._access_token and now < self._token_expires_at:
            return self._access_token

        sa = json.loads(self.service_account_json)
        client_email = sa["client_email"]
        private_key = sa["private_key"]
        token_uri = sa.get("token_uri", "https://oauth2.googleapis.com/token")

        iat = int(now)
        assertion = jwt.encode(
            {
                "iss": client_email,
                "scope": "https://www.googleapis.com/auth/datastore",
                "aud": token_uri,
                "iat": iat,
                "exp": iat + 3600,
            },
            private_key,
            algorithm="RS256",
        )
        form = urllib.parse.urlencode(
            {
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            }
        ).encode("utf-8")

        status_code, resp_bytes = self._http_request(
            "POST",
            token_uri,
            {"Content-Type": "application/x-www-form-urlencoded"},
            form,
        )
        if status_code >= 300:
            raise RuntimeError(
                f"Failed to obtain Google OAuth token ({status_code}): {resp_bytes.decode('utf-8', 'replace')}"
            )

        token_payload = json.loads(resp_bytes.decode("utf-8"))
        self._access_token = str(token_payload["access_token"])
        expires_in = int(token_payload.get("expires_in", 3600))
        self._token_expires_at = now + max(60, expires_in - 300)
        return self._access_token

    def _auth_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._get_access_token()}",
            "Content-Type": "application/json",
        }

    def _base_docs_url(self) -> str:
        return (
            f"https://firestore.googleapis.com/v1/projects/{self.project_id}"
            f"/databases/(default)/documents"
        )

    def set_document(self, doc_id: str, data: dict[str, Any]) -> dict[str, Any]:
        """Create or overwrite a Firestore document at collection/doc_id."""
        url = f"{self._base_docs_url()}/{self.collection_name}/{urllib.parse.quote(doc_id, safe='')}"
        body = json.dumps({"fields": encode_fields(data)}).encode("utf-8")
        status_code, resp = self._http_request("PATCH", url, self._auth_headers(), body)
        if status_code >= 300:
            raise RuntimeError(f"Firestore set_document failed ({status_code}): {resp!r}")
        return decode_document(json.loads(resp.decode("utf-8")))

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        """Fetch a single Firestore document by ID, or None if not found."""
        url = f"{self._base_docs_url()}/{self.collection_name}/{urllib.parse.quote(doc_id, safe='')}"
        status_code, resp = self._http_request("GET", url, self._auth_headers(), None)
        if status_code == 404:
            return None
        if status_code >= 300:
            raise RuntimeError(f"Firestore get_document failed ({status_code}): {resp!r}")
        return decode_document(json.loads(resp.decode("utf-8")))

    def query_by_owner(self, owner_id: str) -> list[dict[str, Any]]:
        """Query documents matching owner_id via Firestore runQuery."""
        url = f"{self._base_docs_url()}:runQuery"
        query_body = {
            "structuredQuery": {
                "from": [{"collectionId": self.collection_name}],
                "where": {
                    "fieldFilter": {
                        "field": {"fieldPath": "owner_id"},
                        "op": "EQUAL",
                        "value": {"stringValue": owner_id},
                    }
                },
            }
        }
        status_code, resp = self._http_request(
            "POST",
            url,
            self._auth_headers(),
            json.dumps(query_body).encode("utf-8"),
        )
        if status_code >= 300:
            raise RuntimeError(f"Firestore query_by_owner failed ({status_code}): {resp!r}")

        rows = json.loads(resp.decode("utf-8"))
        docs: list[dict[str, Any]] = []
        for entry in rows:
            if "document" in entry:
                docs.append(decode_document(entry["document"]))
        return docs

    def patch_document(self, doc_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Partially update specific fields on an existing Firestore document."""
        masks = "&".join(
            f"updateMask.fieldPaths={urllib.parse.quote(k, safe='')}"
            for k in updates.keys()
        )
        url = (
            f"{self._base_docs_url()}/{self.collection_name}/"
            f"{urllib.parse.quote(doc_id, safe='')}?{masks}"
        )
        body = json.dumps({"fields": encode_fields(updates)}).encode("utf-8")
        status_code, resp = self._http_request("PATCH", url, self._auth_headers(), body)
        if status_code >= 300:
            raise RuntimeError(f"Firestore patch_document failed ({status_code}): {resp!r}")
        return decode_document(json.loads(resp.decode("utf-8")))

    def delete_document(self, doc_id: str) -> None:
        """Delete a document from Firestore."""
        url = f"{self._base_docs_url()}/{self.collection_name}/{urllib.parse.quote(doc_id, safe='')}"
        status_code, resp = self._http_request("DELETE", url, self._auth_headers(), None)
        if status_code not in {200, 204, 404}:
            raise RuntimeError(f"Firestore delete_document failed ({status_code}): {resp!r}")
