"""SQLite (local) and Google Cloud Firestore (cloud) metadata repositories."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class PhotoRecord:
    """Internal photo metadata persisted in SQLite or Cloud Firestore."""

    id: str
    owner_id: str
    owner_email: str
    title: str
    album: str
    original_name: str
    s3_key: str
    thumbnail_key: str | None
    file_type: str
    mime_type: str
    size_bytes: int
    width: int | None
    height: int | None
    sha256: str | None
    status: str
    error_reason: str | None
    uploaded_at: str
    processed_at: str | None = None


class SQLitePhotoRepository:
    """Local SQLite persistence for CloudFrame photo metadata."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path

    def _connect(self) -> sqlite3.Connection:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.database_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        """Create tables and indexes if missing."""
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS photos (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    owner_email TEXT NOT NULL,
                    title TEXT NOT NULL,
                    album TEXT NOT NULL,
                    original_name TEXT NOT NULL,
                    s3_key TEXT NOT NULL UNIQUE,
                    thumbnail_key TEXT,
                    file_type TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    width INTEGER,
                    height INTEGER,
                    sha256 TEXT,
                    status TEXT NOT NULL,
                    error_reason TEXT,
                    uploaded_at TEXT NOT NULL,
                    processed_at TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_photos_owner_uploaded
                ON photos (owner_id, uploaded_at DESC)
                """
            )
            conn.commit()

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> PhotoRecord:
        return PhotoRecord(
            id=row["id"],
            owner_id=row["owner_id"],
            owner_email=row["owner_email"],
            title=row["title"],
            album=row["album"],
            original_name=row["original_name"],
            s3_key=row["s3_key"],
            thumbnail_key=row["thumbnail_key"],
            file_type=row["file_type"],
            mime_type=row["mime_type"],
            size_bytes=row["size_bytes"],
            width=row["width"],
            height=row["height"],
            sha256=row["sha256"],
            status=row["status"],
            error_reason=row["error_reason"],
            uploaded_at=row["uploaded_at"],
            processed_at=row["processed_at"],
        )

    def create(self, record: PhotoRecord) -> PhotoRecord:
        """Insert a new photo metadata record."""
        with closing(self._connect()) as conn:
            conn.execute(
                """
                INSERT INTO photos (
                    id, owner_id, owner_email, title, album, original_name,
                    s3_key, thumbnail_key, file_type, mime_type, size_bytes,
                    width, height, sha256, status, error_reason,
                    uploaded_at, processed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.owner_id,
                    record.owner_email,
                    record.title,
                    record.album,
                    record.original_name,
                    record.s3_key,
                    record.thumbnail_key,
                    record.file_type,
                    record.mime_type,
                    record.size_bytes,
                    record.width,
                    record.height,
                    record.sha256,
                    record.status,
                    record.error_reason,
                    record.uploaded_at,
                    record.processed_at,
                ),
            )
            conn.commit()
        return record

    def list_by_owner(
        self, owner_id: str, album: str | None = None
    ) -> list[PhotoRecord]:
        """Return photos owned by a user, optionally filtered by album."""
        with closing(self._connect()) as conn:
            if album and album != "All":
                rows = conn.execute(
                    """
                    SELECT * FROM photos
                    WHERE owner_id = ? AND album = ?
                    ORDER BY uploaded_at DESC
                    """,
                    (owner_id, album),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM photos
                    WHERE owner_id = ?
                    ORDER BY uploaded_at DESC
                    """,
                    (owner_id,),
                ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def get_by_id(self, photo_id: str) -> PhotoRecord | None:
        """Look up a photo record by ID."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM photos WHERE id = ?",
                (photo_id,),
            ).fetchone()
        return self._row_to_record(row) if row is not None else None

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
        """Update processing fields after thumbnail generation or rejection."""
        with closing(self._connect()) as conn:
            if size_bytes is not None:
                conn.execute(
                    """
                    UPDATE photos
                    SET status = ?, thumbnail_key = ?, width = ?, height = ?,
                        sha256 = ?, size_bytes = ?, error_reason = ?, processed_at = ?
                    WHERE id = ?
                    """,
                    (
                        status,
                        thumbnail_key,
                        width,
                        height,
                        sha256,
                        size_bytes,
                        error_reason,
                        processed_at,
                        photo_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE photos
                    SET status = ?, thumbnail_key = ?, width = ?, height = ?,
                        sha256 = ?, error_reason = ?, processed_at = ?
                    WHERE id = ?
                    """,
                    (
                        status,
                        thumbnail_key,
                        width,
                        height,
                        sha256,
                        error_reason,
                        processed_at,
                        photo_id,
                    ),
                )
            conn.commit()
        return self.get_by_id(photo_id)

    def delete(self, photo_id: str) -> None:
        """Remove a photo metadata row."""
        with closing(self._connect()) as conn:
            conn.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
            conn.commit()


class FirestorePhotoRepository:
    """Google Cloud Firestore persistence for CloudFrame photo metadata."""

    def __init__(
        self,
        project_id: str,
        collection_name: str = "photos",
        client: Any | None = None,
    ) -> None:
        self.project_id = project_id
        self.collection_name = collection_name
        self._client = client

    def _get_client(self) -> Any:
        if self._client is None:
            from google.cloud import firestore  # Lazy import so local mode needs no GCP SDK.

            self._client = firestore.Client(project=self.project_id or None)
        return self._client

    def _collection(self) -> Any:
        return self._get_client().collection(self.collection_name)

    def init_db(self) -> None:
        """No-op in cloud mode because Terraform provisions Firestore."""

    @staticmethod
    def _dict_to_record(doc_id: str, data: dict[str, Any]) -> PhotoRecord:
        return PhotoRecord(
            id=str(data.get("id") or doc_id),
            owner_id=str(data.get("owner_id", "")),
            owner_email=str(data.get("owner_email", "")),
            title=str(data.get("title", "")),
            album=str(data.get("album", "Other")),
            original_name=str(data.get("original_name", "")),
            s3_key=str(data.get("s3_key", "")),
            thumbnail_key=data.get("thumbnail_key"),
            file_type=str(data.get("file_type", "")),
            mime_type=str(data.get("mime_type", "")),
            size_bytes=int(data.get("size_bytes", 0)),
            width=data.get("width"),
            height=data.get("height"),
            sha256=data.get("sha256"),
            status=str(data.get("status", "PROCESSING")),
            error_reason=data.get("error_reason"),
            uploaded_at=str(data.get("uploaded_at", "")),
            processed_at=data.get("processed_at"),
        )

    def create(self, record: PhotoRecord) -> PhotoRecord:
        """Create a photo document in Firestore keyed by photo ID."""
        doc = {
            "id": record.id,
            "owner_id": record.owner_id,
            "owner_email": record.owner_email,
            "title": record.title,
            "album": record.album,
            "original_name": record.original_name,
            "s3_key": record.s3_key,
            "thumbnail_key": record.thumbnail_key,
            "file_type": record.file_type,
            "mime_type": record.mime_type,
            "size_bytes": record.size_bytes,
            "width": record.width,
            "height": record.height,
            "sha256": record.sha256,
            "status": record.status,
            "error_reason": record.error_reason,
            "uploaded_at": record.uploaded_at,
            "processed_at": record.processed_at,
        }
        self._collection().document(record.id).set(doc)
        return record

    def list_by_owner(
        self, owner_id: str, album: str | None = None
    ) -> list[PhotoRecord]:
        """Query all photos for an owner and sort newest-first in memory."""
        from google.cloud.firestore_v1.base_query import FieldFilter

        snapshots = (
            self._collection()
            .where(filter=FieldFilter("owner_id", "==", owner_id))
            .stream()
        )
        records = [
            self._dict_to_record(snap.id, snap.to_dict() or {})
            for snap in snapshots
        ]
        if album and album != "All":
            records = [r for r in records if r.album == album]
        records.sort(key=lambda r: r.uploaded_at, reverse=True)
        return records

    def get_by_id(self, photo_id: str) -> PhotoRecord | None:
        """Fetch a single Firestore document by photo ID."""
        snap = self._collection().document(photo_id).get()
        if not snap.exists:
            return None
        return self._dict_to_record(snap.id, snap.to_dict() or {})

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
        """Update processing state on a Firestore photo document."""
        doc_ref = self._collection().document(photo_id)
        snap = doc_ref.get()
        if not snap.exists:
            return None
        updates: dict[str, Any] = {
            "status": status,
            "thumbnail_key": thumbnail_key,
            "width": width,
            "height": height,
            "sha256": sha256,
            "error_reason": error_reason,
            "processed_at": processed_at,
        }
        if size_bytes is not None:
            updates["size_bytes"] = size_bytes
        doc_ref.update(updates)
        return self.get_by_id(photo_id)

    def delete(self, photo_id: str) -> None:
        """Delete a photo document from Firestore."""
        self._collection().document(photo_id).delete()
