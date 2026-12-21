import time
from typing import Any

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from app.core.exceptions import AppError
from app.storage.base import StorageProvider, StoredObject, compute_sha256


class S3StorageProvider(StorageProvider):
    """Amazon S3 and MinIO compatible object storage provider."""

    provider_name = "s3"

    def __init__(
        self,
        bucket_name: str,
        region: str = "us-east-1",
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        sse_mode: str = "AES256",
    ) -> None:
        self.bucket_name = bucket_name
        self.sse_mode = sse_mode
        self._client = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=endpoint_url or None,
            aws_access_key_id=access_key_id or None,
            aws_secret_access_key=secret_access_key or None,
            config=BotoConfig(
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        )

    def _retry(self, fn: Any, *args: Any, **kwargs: Any) -> Any:
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                return fn(*args, **kwargs)
            except (BotoCoreError, ClientError) as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(0.3 * (2**attempt))
        raise AppError(
            "STORAGE_ERROR",
            f"Object storage operation failed: {last_exc}",
            status_code=502,
        )

    def put_bytes(self, object_key: str, data: bytes, content_type: str) -> StoredObject:
        checksum = compute_sha256(data)
        put_kwargs: dict[str, Any] = {
            "Bucket": self.bucket_name,
            "Key": object_key,
            "Body": data,
            "ContentType": content_type,
            "Metadata": {"sha256": checksum},
        }
        if self.sse_mode and self.sse_mode.lower() != "none":
            put_kwargs["ServerSideEncryption"] = self.sse_mode

        self._retry(self._client.put_object, **put_kwargs)
        return StoredObject(
            provider=self.provider_name,
            bucket=self.bucket_name,
            object_key=object_key,
            size_bytes=len(data),
            sha256_checksum=checksum,
            content_type=content_type,
        )

    def get_bytes(self, object_key: str, expected_sha256: str | None = None) -> bytes:
        response = self._retry(self._client.get_object, Bucket=self.bucket_name, Key=object_key)
        data = response["Body"].read()
        if expected_sha256 and compute_sha256(data) != expected_sha256:
            raise AppError(
                "STORAGE_INTEGRITY_ERROR",
                "Stored file integrity checksum mismatch.",
                status_code=500,
            )
        return data

    def delete_object(self, object_key: str) -> None:
        self._retry(self._client.delete_object, Bucket=self.bucket_name, Key=object_key)

    def exists(self, object_key: str) -> bool:
        try:
            self._client.head_object(Bucket=self.bucket_name, Key=object_key)
            return True
        except ClientError:
            return False

    def generate_presigned_url(
        self, object_key: str, download_filename: str, expires_in_seconds: int = 300
    ) -> str | None:
        return self._retry(
            self._client.generate_presigned_url,
            "get_object",
            Params={
                "Bucket": self.bucket_name,
                "Key": object_key,
                "ResponseContentDisposition": f'attachment; filename="{download_filename}"',
            },
            ExpiresIn=expires_in_seconds,
        )

    def list_keys(self, prefix: str) -> list[str]:
        keys: list[str] = []
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket_name, Prefix=prefix):
            for item in page.get("Contents", []):
                keys.append(item["Key"])
        return keys
