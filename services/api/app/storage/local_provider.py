from pathlib import Path

from app.core.exceptions import AppError
from app.storage.base import StorageProvider, StoredObject, compute_sha256


class LocalFilesystemStorageProvider(StorageProvider):
    """Local private filesystem storage provider implementing the S3 key layout for dev/test."""

    provider_name = "local"

    def __init__(self, root_path: str, bucket_name: str = "resumepilot-local") -> None:
        self.root = Path(root_path).resolve()
        self.bucket_name = bucket_name
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_path(self, object_key: str) -> Path:
        clean_key = object_key.lstrip("/").replace("\\", "/")
        candidate = (self.root / clean_key).resolve()
        if not str(candidate).startswith(str(self.root)):
            raise AppError("INVALID_STORAGE_KEY", "Path traversal detected.", status_code=400)
        return candidate

    def put_bytes(self, object_key: str, data: bytes, content_type: str) -> StoredObject:
        target = self._resolve_path(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return StoredObject(
            provider=self.provider_name,
            bucket=self.bucket_name,
            object_key=object_key,
            size_bytes=len(data),
            sha256_checksum=compute_sha256(data),
            content_type=content_type,
        )

    def get_bytes(self, object_key: str, expected_sha256: str | None = None) -> bytes:
        target = self._resolve_path(object_key)
        if not target.exists():
            raise AppError("STORAGE_OBJECT_NOT_FOUND", "Stored asset not found.", status_code=404)
        data = target.read_bytes()
        if expected_sha256 and compute_sha256(data) != expected_sha256:
            raise AppError(
                "STORAGE_INTEGRITY_ERROR",
                "Stored file integrity checksum mismatch.",
                status_code=500,
            )
        return data

    def delete_object(self, object_key: str) -> None:
        target = self._resolve_path(object_key)
        if target.exists():
            target.unlink()

    def exists(self, object_key: str) -> bool:
        return self._resolve_path(object_key).exists()

    def generate_presigned_url(
        self, object_key: str, download_filename: str, expires_in_seconds: int = 300
    ) -> str | None:
        # Local provider streams through authenticated FastAPI endpoints.
        return None

    def list_keys(self, prefix: str) -> list[str]:
        base = self._resolve_path(prefix) if prefix else self.root
        if not base.exists():
            return []
        keys: list[str] = []
        for path in base.rglob("*"):
            if path.is_file():
                keys.append(path.relative_to(self.root).as_posix())
        return keys
