from functools import lru_cache

from app.core.config import get_settings
from app.storage.base import StorageProvider
from app.storage.local_provider import LocalFilesystemStorageProvider
from app.storage.s3_provider import S3StorageProvider


@lru_cache
def get_storage_provider() -> StorageProvider:
    settings = get_settings()
    if settings.storage_provider == "s3":
        return S3StorageProvider(
            bucket_name=settings.s3_bucket_name,
            region=settings.s3_region,
            endpoint_url=settings.s3_endpoint_url,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
            sse_mode=settings.s3_sse_mode,
        )
    return LocalFilesystemStorageProvider(
        root_path=settings.local_storage_path,
        bucket_name=settings.s3_bucket_name,
    )
