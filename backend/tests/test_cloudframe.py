"""Automated test suite for CloudFrame (local Pillow/SQLite, Entra RS256 JWT, AWS Secrets Manager, Firestore REST & S3 Lambda)."""

from __future__ import annotations

import hashlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from PIL import Image

from app.auth import PERSONAL_MSA_TENANT_ID, EntraJWTVerifier
from app.config import Settings
from app.firestore_rest import FirestoreRestClient, encode_fields
from app.main import create_app
from app.repository import FirestorePhotoRepository, PhotoRecord
from app.secrets import AWSSecretsProvider, RuntimeSecrets
from app.storage import S3PhotoStorage
from processor.handler import process_s3_event


def make_image_bytes(fmt: str, width: int = 800, height: int = 600) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color=(79, 70, 229))
    img.save(buf, format=fmt)
    return buf.getvalue()


SAMPLE_JPG = make_image_bytes("JPEG", 640, 480)
SAMPLE_PNG = make_image_bytes("PNG", 800, 600)
SAMPLE_WEBP = make_image_bytes("WEBP", 300, 200)


class InMemoryFirestoreServer:
    """Simulates Google OAuth2 token endpoint + Firestore v1 REST endpoints."""

    def __init__(self, project_id: str, expected_sa_public_key) -> None:
        self.project_id = project_id
        self.expected_sa_public_key = expected_sa_public_key
        self.docs: dict[str, dict] = {}

    def handle_request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]:
        if url == "https://oauth2.googleapis.com/token" and method == "POST":
            assert body is not None
            form_text = body.decode("utf-8")
            assertion = form_text.split("assertion=")[1]
            decoded = jwt.decode(
                assertion,
                self.expected_sa_public_key,
                algorithms=["RS256"],
                audience="https://oauth2.googleapis.com/token",
            )
            assert decoded["scope"] == "https://www.googleapis.com/auth/datastore"
            return 200, json.dumps(
                {"access_token": "mock-google-access-token", "expires_in": 3600}
            ).encode("utf-8")

        assert headers.get("Authorization") == "Bearer mock-google-access-token"
        base = f"https://firestore.googleapis.com/v1/projects/{self.project_id}/databases/(default)/documents"

        if url == f"{base}:runQuery" and method == "POST":
            assert body is not None
            query = json.loads(body.decode("utf-8"))["structuredQuery"]
            owner_val = query["where"]["fieldFilter"]["value"]["stringValue"]
            rows = []
            for doc_id, fields in self.docs.items():
                if fields.get("owner_id", {}).get("stringValue") == owner_val:
                    rows.append(
                        {
                            "document": {
                                "name": f"projects/{self.project_id}/databases/(default)/documents/photos/{doc_id}",
                                "fields": fields,
                            }
                        }
                    )
            return 200, json.dumps(rows).encode("utf-8")

        prefix = f"{base}/photos/"
        assert url.startswith(prefix), f"Unexpected URL: {url}"
        doc_part = url[len(prefix) :].split("?", 1)[0]

        if method == "GET":
            if doc_part not in self.docs:
                return 404, b'{"error":{"code":404}}'
            return 200, json.dumps(
                {
                    "name": f"projects/{self.project_id}/databases/(default)/documents/photos/{doc_part}",
                    "fields": self.docs[doc_part],
                }
            ).encode("utf-8")

        if method == "PATCH":
            assert body is not None
            incoming = json.loads(body.decode("utf-8"))["fields"]
            if "?" in url and "updateMask.fieldPaths=" in url:
                existing = dict(self.docs.get(doc_part, {}))
                existing.update(incoming)
                self.docs[doc_part] = existing
            else:
                self.docs[doc_part] = dict(incoming)
            return 200, json.dumps(
                {
                    "name": f"projects/{self.project_id}/databases/(default)/documents/photos/{doc_part}",
                    "fields": self.docs[doc_part],
                }
            ).encode("utf-8")

        if method == "DELETE":
            self.docs.pop(doc_part, None)
            return 200, b"{}"

        raise AssertionError(f"Unhandled {method} {url}")


class CloudFrameLocalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.settings = Settings(
            mode="local",
            storage_dir=root / "storage",
            database_path=root / "data" / "cloudframe.db",
        )
        object.__setattr__(self.settings, "auth_enabled", False)
        self.app = create_app(settings=self.settings)
        self.client_ctx = TestClient(self.app)
        self.client = self.client_ctx.__enter__()

    def tearDown(self) -> None:
        self.client_ctx.__exit__(None, None, None)
        self.tmp.cleanup()

    def test_health_upload_thumbnail_filter_download_delete(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(
            health.json(),
            {
                "status": "ok",
                "service": "cloudframe",
                "mode": "local",
                "auth_enabled": False,
            },
        )

        uploads = [
            ("sunset.jpg", "image/jpeg", SAMPLE_JPG, "Sunset", "Travel", 640, 480),
            ("leaf.png", "image/png", SAMPLE_PNG, "Green Leaf", "Nature", 800, 600),
            ("tower.webp", "image/webp", SAMPLE_WEBP, "Clock Tower", "Campus", 300, 200),
        ]

        created_ids: list[str] = []
        for fname, mime, payload, title, album, w, h in uploads:
            res = self.client.post(
                "/api/photos",
                data={"title": title, "album": album},
                files={"file": (fname, io.BytesIO(payload), mime)},
            )
            self.assertEqual(res.status_code, 201, res.text)
            item = res.json()
            created_ids.append(item["id"])
            self.assertEqual(item["title"], title)
            self.assertEqual(item["album"], album)
            self.assertEqual(item["status"], "READY")
            self.assertEqual(item["width"], w)
            self.assertEqual(item["height"], h)
            self.assertEqual(item["sha256"], hashlib.sha256(payload).hexdigest())

            thumb_res = self.client.get(item["thumbnail_url"])
            self.assertEqual(thumb_res.status_code, 200)
            self.assertEqual(thumb_res.headers["content-type"], "image/jpeg")
            with Image.open(io.BytesIO(thumb_res.content)) as thumb_img:
                self.assertEqual(thumb_img.format, "JPEG")
                self.assertLessEqual(max(thumb_img.size), 480)

            dl_res = self.client.get(item["download_url"])
            self.assertEqual(dl_res.status_code, 200)
            self.assertEqual(dl_res.content, payload)

        travel = self.client.get("/api/photos?album=Travel")
        self.assertEqual(travel.status_code, 200)
        self.assertEqual(travel.json()["total"], 1)
        self.assertEqual(travel.json()["photos"][0]["title"], "Sunset")

        del_res = self.client.delete(f"/api/photos/{created_ids[0]}")
        self.assertEqual(del_res.status_code, 204)
        remaining = self.client.get("/api/photos")
        self.assertEqual(remaining.json()["total"], 2)

    def test_local_validation_errors(self) -> None:
        bad_ext = self.client.post(
            "/api/photos",
            data={"title": "Bad", "album": "Other"},
            files={"file": ("doc.pdf", io.BytesIO(b"%PDF-1.4"), "application/pdf")},
        )
        self.assertEqual(bad_ext.status_code, 400)

        spoofed = self.client.post(
            "/api/photos",
            data={"title": "Fake", "album": "Other"},
            files={"file": ("fake.jpg", io.BytesIO(b"not-a-jpeg"), "image/jpeg")},
        )
        self.assertEqual(spoofed.status_code, 400)

        oversized = b"\xff\xd8\xff\xe0" + (b"0" * (10 * 1024 * 1024 + 512))
        too_big = self.client.post(
            "/api/photos",
            data={"title": "Huge", "album": "Other"},
            files={"file": ("huge.jpg", io.BytesIO(oversized), "image/jpeg")},
        )
        self.assertEqual(too_big.status_code, 413)


class EntraJWTAndAWSSecretsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public_key = self.private_key.public_key()
        self.client_id = "22222222-2222-2222-2222-222222222222"

    def _build_verifier(self, tenant_cfg: str) -> tuple[AWSSecretsProvider, EntraJWTVerifier, MagicMock]:
        sm_client = MagicMock()
        sm_client.get_secret_value.return_value = {
            "SecretString": json.dumps(
                {
                    "entra_tenant_id": tenant_cfg,
                    "entra_client_id": self.client_id,
                    "entra_api_audience": f"api://{self.client_id}",
                    "gcp_project_id": "cloudframe-demo",
                    "gcp_service_account_json": "{}",
                }
            )
        }
        provider = AWSSecretsProvider(
            secret_arn="arn:aws:secretsmanager:eu-central-1:123:secret:cloudframe",
            region_name="eu-central-1",
            cache_ttl_seconds=300,
            client=sm_client,
        )
        fake_jwks = MagicMock()
        fake_jwks.get_signing_key_from_jwt.return_value = SimpleNamespace(
            key=self.public_key
        )
        verifier = EntraJWTVerifier(
            secret_provider=provider,
            jwks_client_factory=lambda _url: fake_jwks,
        )
        return provider, verifier, sm_client

    def _make_token(
        self,
        oid: str = "user-1",
        email: str = "user1@outlook.com",
        tid: str = PERSONAL_MSA_TENANT_ID,
        exp_minutes: int = 30,
        aud: str | None = None,
        signing_key=None,
    ) -> str:
        now = datetime.now(timezone.utc)
        claims = {
            "oid": oid,
            "tid": tid,
            "preferred_username": email,
            "name": f"User {oid}",
            "iss": f"https://login.microsoftonline.com/{tid}/v2.0",
            "aud": aud or self.client_id,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=exp_minutes)).timestamp()),
        }
        return jwt.encode(claims, signing_key or self.private_key, algorithm="RS256")

    def test_aws_secrets_manager_caches_value(self) -> None:
        provider, _, sm_client = self._build_verifier("consumers")
        s1 = provider.get_secrets()
        s2 = provider.get_secrets()
        self.assertEqual(s1.entra_tenant_id, "consumers")
        self.assertEqual(s2.gcp_project_id, "cloudframe-demo")
        sm_client.get_secret_value.assert_called_once()

    def test_entra_consumers_and_org_jwt_validation_and_isolation(self) -> None:
        provider, verifier, _ = self._build_verifier("consumers")
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            settings = Settings(
                mode="local",
                storage_dir=root / "storage",
                database_path=root / "data" / "auth.db",
            )
            object.__setattr__(settings, "auth_enabled", True)
            app = create_app(
                settings=settings,
                secret_provider=provider,
                verifier=verifier,
            )

            with TestClient(app) as client:
                self.assertEqual(client.get("/api/health").status_code, 200)
                self.assertEqual(client.get("/api/photos").status_code, 401)

                expired = self._make_token(exp_minutes=-5)
                self.assertEqual(
                    client.get(
                        "/api/photos", headers={"Authorization": f"Bearer {expired}"}
                    ).status_code,
                    401,
                )

                wrong_aud = self._make_token(aud="other-app")
                self.assertEqual(
                    client.get(
                        "/api/photos", headers={"Authorization": f"Bearer {wrong_aud}"}
                    ).status_code,
                    401,
                )

                bad_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
                tampered = self._make_token(signing_key=bad_key)
                self.assertEqual(
                    client.get(
                        "/api/photos", headers={"Authorization": f"Bearer {tampered}"}
                    ).status_code,
                    401,
                )

                # Non-MSA tenant rejected when configured with "consumers"
                org_token = self._make_token(tid="33333333-3333-3333-3333-333333333333")
                self.assertEqual(
                    client.get(
                        "/api/photos", headers={"Authorization": f"Bearer {org_token}"}
                    ).status_code,
                    401,
                )

                tok_a = self._make_token(oid="alice", email="alice@outlook.com")
                tok_b = self._make_token(oid="bob", email="bob@outlook.com")

                up_a = client.post(
                    "/api/photos",
                    headers={"Authorization": f"Bearer {tok_a}"},
                    data={"title": "Alice Photo", "album": "Travel"},
                    files={"file": ("alice.png", io.BytesIO(SAMPLE_PNG), "image/png")},
                )
                self.assertEqual(up_a.status_code, 201)
                photo_id = up_a.json()["id"]

                list_b = client.get(
                    "/api/photos", headers={"Authorization": f"Bearer {tok_b}"}
                )
                self.assertEqual(list_b.status_code, 200)
                self.assertEqual(list_b.json()["total"], 0)

                del_b = client.delete(
                    f"/api/photos/{photo_id}",
                    headers={"Authorization": f"Bearer {tok_b}"}
                )
                self.assertEqual(del_b.status_code, 404)


class CrossCloudAWSLambdaToFirestoreTests(unittest.TestCase):
    def test_presign_s3_lambda_updates_firestore_directly(self) -> None:
        sa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        sa_pem = sa_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("utf-8")
        sa_json = json.dumps(
            {
                "client_email": "cloudframe-aws-firestore@cloudframe-demo.iam.gserviceaccount.com",
                "private_key": sa_pem,
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        )

        fake_firestore_server = InMemoryFirestoreServer(
            project_id="cloudframe-demo",
            expected_sa_public_key=sa_key.public_key(),
        )
        rest_client = FirestoreRestClient(
            project_id="cloudframe-demo",
            service_account_json=sa_json,
            collection_name="photos",
            http_request=fake_firestore_server.handle_request,
        )

        secret_provider = AWSSecretsProvider(
            secret_arn="",
            region_name="eu-central-1",
            fallback=RuntimeSecrets(
                gcp_project_id="cloudframe-demo",
                gcp_service_account_json=sa_json,
            ),
        )
        settings = Settings(
            mode="cloud",
            gcp_project_id="cloudframe-demo",
            aws_region="eu-central-1",
            aws_s3_bucket="cloudframe-prod-media",
        )
        object.__setattr__(settings, "auth_enabled", False)

        fake_s3 = MagicMock()
        fake_s3.generate_presigned_url.side_effect = lambda op, Params, ExpiresIn: (
            f"https://cloudframe-prod-media.s3.amazonaws.com/{op}/{Params['Key']}"
        )
        storage = S3PhotoStorage(
            bucket_name="cloudframe-prod-media",
            region_name="eu-central-1",
            client=fake_s3,
        )
        repo = FirestorePhotoRepository(
            secret_provider=secret_provider,
            collection_name="photos",
            rest_client=rest_client,
        )

        app = create_app(
            settings=settings,
            storage=storage,
            repository=repo,
            secret_provider=secret_provider,
        )

        with TestClient(app) as client:
            # 1. API Lambda writes PROCESSING document into GCP Firestore & returns presigned S3 PUT
            presign = client.post(
                "/api/photos/presign",
                json={
                    "filename": "mountain.png",
                    "content_type": "image/png",
                    "size_bytes": len(SAMPLE_PNG),
                    "title": "Alpine Peak",
                    "album": "Nature",
                },
            )
            self.assertEqual(presign.status_code, 201, presign.text)
            photo_id = presign.json()["photo"]["id"]
            self.assertEqual(presign.json()["photo"]["status"], "PROCESSING")
            s3_key = fake_firestore_server.docs[photo_id]["s3_key"]["stringValue"]

            # 2. S3 ObjectCreated triggers thumbnailer Lambda -> creates JPEG thumb -> patches Firestore
            lambda_s3 = MagicMock()
            lambda_s3.get_object.return_value = {"Body": io.BytesIO(SAMPLE_PNG)}

            results = process_s3_event(
                {
                    "Records": [
                        {
                            "s3": {
                                "bucket": {"name": "cloudframe-prod-media"},
                                "object": {"key": s3_key},
                            }
                        }
                    ]
                },
                s3_client=lambda_s3,
                firestore_client=rest_client,
            )
            self.assertEqual(results[0]["status"], "READY")
            lambda_s3.put_object.assert_called_once()
            put_kwargs = lambda_s3.put_object.call_args.kwargs
            self.assertEqual(put_kwargs["Key"], f"thumbnails/{photo_id}.jpg")
            self.assertEqual(put_kwargs["ContentType"], "image/jpeg")

            # 3. Listing via API Lambda reads READY state & presigned thumbnail URL from Firestore
            listing = client.get("/api/photos")
            self.assertEqual(listing.status_code, 200)
            item = listing.json()["photos"][0]
            self.assertEqual(item["status"], "READY")
            self.assertEqual(item["width"], 800)
            self.assertEqual(item["height"], 600)
            self.assertIn(f"thumbnails/{photo_id}.jpg", item["thumbnail_url"])

            # 4. Corrupted upload into S3 -> thumbnailer deletes object and marks REJECTED in Firestore
            bad_id = "88888888-8888-4888-8888-888888888888"
            fake_firestore_server.docs[bad_id] = encode_fields(
                {
                    "id": bad_id,
                    "owner_id": "local-dev-user",
                    "owner_email": "local@cloudframe.dev",
                    "title": "Corrupt",
                    "album": "Other",
                    "original_name": "bad.jpg",
                    "s3_key": f"originals/{bad_id}.jpg",
                    "thumbnail_key": None,
                    "file_type": "JPG",
                    "mime_type": "image/jpeg",
                    "size_bytes": 10,
                    "width": None,
                    "height": None,
                    "sha256": None,
                    "status": "PROCESSING",
                    "error_reason": None,
                    "uploaded_at": "2026-12-11T00:00:00Z",
                    "processed_at": None,
                }
            )
            corrupt_s3 = MagicMock()
            corrupt_s3.get_object.return_value = {"Body": io.BytesIO(b"corrupt-bytes")}
            corrupt_res = process_s3_event(
                {
                    "Records": [
                        {
                            "s3": {
                                "bucket": {"name": "cloudframe-prod-media"},
                                "object": {"key": f"originals/{bad_id}.jpg"},
                            }
                        }
                    ]
                },
                s3_client=corrupt_s3,
                firestore_client=rest_client,
            )
            self.assertEqual(corrupt_res[0]["status"], "REJECTED")
            corrupt_s3.delete_object.assert_called_once_with(
                Bucket="cloudframe-prod-media", Key=f"originals/{bad_id}.jpg"
            )
            self.assertEqual(
                fake_firestore_server.docs[bad_id]["status"]["stringValue"],
                "REJECTED",
            )

    def test_presigned_download_content_disposition_is_ascii_safe(self) -> None:
        mock_s3 = MagicMock()
        mock_s3.generate_presigned_url.return_value = "https://s3.eu-central-1.amazonaws.com/bucket/originals/1.png?X-Amz-Signature=ok"
        storage = S3PhotoStorage(
            bucket_name="cloudframe-prod-media",
            region_name="eu-central-1",
            client=mock_s3,
        )

        url = storage.generate_presigned_get(
            key="originals/1.png",
            expires_in=900,
            download_filename='Ekran Görüntüsü "Şehir" 2026.png',
            content_type="image/png",
        )
        self.assertTrue(url.startswith("https://s3.eu-central-1.amazonaws.com"))
        params = mock_s3.generate_presigned_url.call_args.kwargs["Params"]
        disposition = params["ResponseContentDisposition"]
        self.assertTrue(disposition.isascii())
        self.assertIn('filename="Ekran Goruntusu _Sehir_ 2026.png"', disposition)
        self.assertIn("filename*=UTF-8''Ekran%20G%C3%B6r%C3%BCnt%C3%BCs%C3%BC%20%22%C5%9Eehir%22%202026.png", disposition)


if __name__ == "__main__":
    unittest.main()
