import re
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from app.core.security import create_signed_token, verify_signed_token

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """Strip directory parts and unsafe characters from a user-provided filename."""
    leaf = Path(filename).name.strip() or "upload"
    cleaned = _SAFE_FILENAME_RE.sub("_", leaf).strip("._")
    return cleaned[:120] or "upload"


class StorageAdapter(Protocol):
    """Interface for private object storage and short-lived download URLs."""

    def put_bytes(self, storage_key: str, content: bytes) -> None: ...

    def get_bytes(self, storage_key: str) -> bytes: ...

    def delete(self, storage_key: str) -> None: ...

    def build_storage_key(self, project_id: str, file_id: str, original_filename: str) -> str: ...

    def create_signed_download_token(
        self, file_id: str, storage_key: str, secret_key: str, ttl_seconds: int
    ) -> str: ...

    def verify_signed_download_token(
        self, token: str, file_id: str, secret_key: str
    ) -> str | None: ...


class LocalPrivateStorageAdapter:
    """Local filesystem adapter implementing private object storage semantics."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, storage_key: str) -> Path:
        target = (self.base_dir / storage_key).resolve()
        if not target.is_relative_to(self.base_dir):
            raise ValueError("Invalid storage key path traversal attempt.")
        return target

    def build_storage_key(self, project_id: str, file_id: str, original_filename: str) -> str:
        safe_name = sanitize_filename(original_filename)
        nonce = uuid4().hex[:8]
        return f"projects/{project_id}/{file_id}/{nonce}_{safe_name}"

    def put_bytes(self, storage_key: str, content: bytes) -> None:
        target = self._resolve_key(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def get_bytes(self, storage_key: str) -> bytes:
        target = self._resolve_key(storage_key)
        if not target.is_file():
            raise FileNotFoundError("Stored file not found.")
        return target.read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self._resolve_key(storage_key)
        if target.is_file():
            target.unlink()

    def create_signed_download_token(
        self, file_id: str, storage_key: str, secret_key: str, ttl_seconds: int
    ) -> str:
        return create_signed_token(
            {"purpose": "file_download", "file_id": file_id, "storage_key": storage_key},
            secret_key=secret_key,
            ttl_seconds=ttl_seconds,
        )

    def verify_signed_download_token(self, token: str, file_id: str, secret_key: str) -> str | None:
        payload = verify_signed_token(
            token, secret_key=secret_key, expected_purpose="file_download"
        )
        if payload is None or payload.get("file_id") != file_id:
            return None
        storage_key = payload.get("storage_key")
        return storage_key if isinstance(storage_key, str) else None
