"""Automated test suite for CloudFrame (local Pillow/SQLite, Entra RS256 JWT, GCP Secret Manager, AWS S3 Lambda + HMAC callback)."""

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
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from PIL import Image

from app.auth import EntraJWTVerifier
from app.config import Settings
from app.main import create_app
from app.repository import PhotoRecord
from app.secrets import RuntimeSecrets, SecretManagerProvider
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


class FakeFirestoreRepo:
    """In-memory stand-in for FirestorePhotoRepository."""

    def __init__(self) -> None:
        self.docs: dict[str, PhotoRecord] = {}

    def init_db(self) -> None:
        pass

    def create(self, record: PhotoRecord) -> PhotoRecord:
        self.docs[record.id] = record
        return record

    def list_by_owner(self, owner_id: str, album: str | None = None) -> list[PhotoRecord]:
        items = [r for r in self.docs.values() if r.owner_id == owner_id]
        if album and album != "All":
            items = [r for r in items if r.album == album]
        items.sort(key=lambda r: r.uploaded_at, reverse=True)
        return items

    def get_by_id(self, photo_id: str) -> PhotoRecord | None:
        return self.docs.get(photo_id)

    def update_processed(
        self,
        photo_id: str,
        status: str,
        thumbnail_key: str | None,
        width: int | None,
        height: int | None,
        sha256: str | None,
        size_bytes: int | None,
        error_reason: str | None,
        processed_at: str | None,
    ) -> PhotoRecord | None:
        existing = self.docs.get(photo_id)
        if existing is None:
            return None
        updated = PhotoRecord(
            id=existing.id,
            owner_id=existing.owner_id,
            owner_email=existing.owner_email,
            title=existing.title,
            album=existing.album,
            original_name=existing.original_name,
            s3_key=existing.s3_key,
            thumbnail_key=thumbnail_key,
            file_type=existing.file_type,
            mime_type=existing.mime_type,
            size_bytes=size_bytes if size_bytes is not None else existing.size_bytes,
            width=width,
            height=height,
            sha256=sha256,
            status=status,
            error_reason=error_reason,
            uploaded_at=existing.uploaded_at,
            processed_at=processed_at,
        )
        self.docs[photo_id] = updated
        return updated

    def delete(self, photo_id: str) -> None:
        self.docs.pop(photo_id, None)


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

            # Verify generated JPEG thumbnail is a real resized image
            thumb_res = self.client.get(item["thumbnail_url"])
            self.assertEqual(thumb_res.status_code, 200)
            self.assertEqual(thumb_res.headers["content-type"], "image/jpeg")
            with Image.open(io.BytesIO(thumb_res.content)) as thumb_img:
                self.assertEqual(thumb_img.format, "JPEG")
                self.assertLessEqual(max(thumb_img.size), 480)

            # Verify original download matches byte-for-byte
            dl_res = self.client.get(item["download_url"])
            self.assertEqual(dl_res.status_code, 200)
            self.assertEqual(dl_res.content, payload)

        # Album filter
        travel = self.client.get("/api/photos?album=Travel")
        self.assertEqual(travel.status_code, 200)
        self.assertEqual(travel.json()["total"], 1)
        self.assertEqual(travel.json()["photos"][0]["title"], "Sunset")

        # Delete first photo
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


class EntraJWTAndSecretManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public_key = self.private_key.public_key()
        self.tenant_id = "11111111-1111-1111-1111-111111111111"
        self.client_id = "22222222-2222-2222-2222-222222222222"

        payload_bytes = json.dumps(
            {
                "entra_tenant_id": self.tenant_id,
                "entra_client_id": self.client_id,
                "entra_api_audience": f"api://{self.client_id}",
                "aws_access_key_id": "AKIA_TEST",
                "aws_secret_access_key": "SECRET_TEST",
                "webhook_secret": "super-webhook-secret",
            }
        ).encode("utf-8")

        self.sm_client = MagicMock()
        self.sm_client.access_secret_version.return_value = SimpleNamespace(
            payload=SimpleNamespace(data=payload_bytes)
        )
        self.secret_provider = SecretManagerProvider(
            secret_name="projects/demo/secrets/cloudframe/versions/latest",
            cache_ttl_seconds=300,
            client=self.sm_client,
        )

        fake_jwks = MagicMock()
        fake_jwks.get_signing_key_from_jwt.return_value = SimpleNamespace(
            key=self.public_key
        )
        self.verifier = EntraJWTVerifier(
            secret_provider=self.secret_provider,
            jwks_client_factory=lambda _url: fake_jwks,
        )

    def _make_token(
        self,
        oid: str = "user-1",
        email: str = "user1@uni.edu",
        exp_minutes: int = 30,
        aud: str | None = None,
        signing_key=None,
    ) -> str:
        now = datetime.now(timezone.utc)
        claims = {
            "oid": oid,
            "preferred_username": email,
            "name": f"User {oid}",
            "iss": f"https://login.microsoftonline.com/{self.tenant_id}/v2.0",
            "aud": aud or self.client_id,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=exp_minutes)).timestamp()),
        }
        return jwt.encode(claims, signing_key or self.private_key, algorithm="RS256")

    def test_gcp_secret_manager_caches_secrets(self) -> None:
        s1 = self.secret_provider.get_secrets()
        s2 = self.secret_provider.get_secrets()
        self.assertEqual(s1.entra_tenant_id, self.tenant_id)
        self.assertEqual(s2.webhook_secret, "super-webhook-secret")
        self.sm_client.access_secret_version.assert_called_once()

    def test_entra_jwt_enforcement_and_owner_isolation(self) -> None:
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
                secret_provider=self.secret_provider,
                verifier=self.verifier,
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

                tok_a = self._make_token(oid="alice", email="alice@uni.edu")
                tok_b = self._make_token(oid="bob", email="bob@uni.edu")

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
                    headers={"Authorization": f"Bearer {tok_b}"},
                )
                self.assertEqual(del_b.status_code, 404)


class CrossCloudS3LambdaAndWebhookTests(unittest.TestCase):
    def test_presign_s3_lambda_thumbnailer_and_signed_gcp_callback(self) -> None:
        webhook_secret = "cross-cloud-hmac-secret-123"
        secret_provider = SecretManagerProvider(
            secret_name="",
            fallback=RuntimeSecrets(webhook_secret=webhook_secret),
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
            secret_provider=secret_provider,
            client=fake_s3,
        )
        repo = FakeFirestoreRepo()
        app = create_app(
            settings=settings,
            storage=storage,
            repository=repo,
            secret_provider=secret_provider,
        )

        with TestClient(app) as client:
            # 1. Browser requests presigned S3 upload URL from GCP Cloud Run API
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
            s3_key = repo.docs[photo_id].s3_key

            # 2. Invalid HMAC signature on internal webhook is rejected with 401
            bad_sig = client.post(
                "/api/internal/photo-processed",
                headers={"X-CloudFrame-Signature": "sha256=deadbeef"},
                json={"photo_id": photo_id, "status": "READY"},
            )
            self.assertEqual(bad_sig.status_code, 401)

            # 3. Simulate AWS S3 ObjectCreated triggering processor Lambda, which
            # creates a JPEG thumbnail in S3 and calls back FastAPI with valid HMAC.
            lambda_s3 = MagicMock()
            lambda_s3.get_object.return_value = {"Body": io.BytesIO(SAMPLE_PNG)}
            lambda_secrets = MagicMock()
            lambda_secrets.get_secret_value.return_value = {
                "SecretString": json.dumps({"webhook_secret": webhook_secret})
            }

            def forward_to_fastapi(_url: str, body: bytes, headers: dict[str, str]) -> int:
                resp = client.post(
                    "/api/internal/photo-processed",
                    content=body,
                    headers=headers,
                )
                return resp.status_code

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
                secrets_client=lambda_secrets,
                http_poster=forward_to_fastapi,
                callback_url="https://api.example.run.app/api/internal/photo-processed",
                secret_arn="arn:aws:secretsmanager:eu-central-1:123:secret:webhook",
            )
            self.assertEqual(results[0]["status"], "READY")
            lambda_s3.put_object.assert_called_once()
            put_kwargs = lambda_s3.put_object.call_args.kwargs
            self.assertEqual(put_kwargs["Key"], f"thumbnails/{photo_id}.jpg")
            self.assertEqual(put_kwargs["ContentType"], "image/jpeg")

            # Verify Firestore repo now reflects READY with dimensions & thumbnail URL
            listing = client.get("/api/photos")
            self.assertEqual(listing.status_code, 200)
            item = listing.json()["photos"][0]
            self.assertEqual(item["status"], "READY")
            self.assertEqual(item["width"], 800)
            self.assertEqual(item["height"], 600)
            self.assertIn(f"thumbnails/{photo_id}.jpg", item["thumbnail_url"])

            # 4. Corrupted image uploaded directly to S3 is deleted and marked REJECTED
            bad_id = "88888888-8888-4888-8888-888888888888"
            repo.create(
                PhotoRecord(
                    id=bad_id,
                    owner_id="local-dev-user",
                    owner_email="local@cloudframe.dev",
                    title="Corrupt",
                    album="Other",
                    original_name="bad.jpg",
                    s3_key=f"originals/{bad_id}.jpg",
                    thumbnail_key=None,
                    file_type="JPG",
                    mime_type="image/jpeg",
                    size_bytes=10,
                    width=None,
                    height=None,
                    sha256=None,
                    status="PROCESSING",
                    error_reason=None,
                    uploaded_at="2026-12-11T00:00:00Z",
                )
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
                secrets_client=lambda_secrets,
                http_poster=forward_to_fastapi,
                callback_url="https://api.example.run.app/api/internal/photo-processed",
                secret_arn="arn:aws:secretsmanager:eu-central-1:123:secret:webhook",
            )
            self.assertEqual(corrupt_res[0]["status"], "REJECTED")
            corrupt_s3.delete_object.assert_called_once_with(
                Bucket="cloudframe-prod-media", Key=f"originals/{bad_id}.jpg"
            )
            self.assertEqual(repo.docs[bad_id].status, "REJECTED")


if __name__ == "__main__":
    unittest.main()
