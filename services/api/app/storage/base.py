import hashlib
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class StoredObject:
    provider: str
    bucket: str
    object_key: str
    size_bytes: int
    sha256_checksum: str
    content_type: str


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class StorageKeyBuilder:
    """Canonical immutable UUID-based cloud storage key hierarchy."""

    @staticmethod
    def primary_resume_original(
        account_id: uuid.UUID,
        profile_id: uuid.UUID,
        resume_version_id: uuid.UUID,
        ext: str,
    ) -> str:
        clean_ext = ext.lstrip(".").lower()
        return (
            f"accounts/{account_id}/profiles/{profile_id}/"
            f"primary-resumes/{resume_version_id}/original.{clean_ext}"
        )

    @staticmethod
    def primary_resume_structured(
        account_id: uuid.UUID,
        profile_id: uuid.UUID,
        resume_version_id: uuid.UUID,
    ) -> str:
        return (
            f"accounts/{account_id}/profiles/{profile_id}/"
            f"primary-resumes/{resume_version_id}/structured.json"
        )

    @staticmethod
    def application_job_description(
        account_id: uuid.UUID,
        profile_id: uuid.UUID,
        application_id: uuid.UUID,
    ) -> str:
        return (
            f"accounts/{account_id}/profiles/{profile_id}/"
            f"applications/{application_id}/job-description.json"
        )

    @staticmethod
    def tailored_resume_pdf(
        account_id: uuid.UUID,
        profile_id: uuid.UUID,
        application_id: uuid.UUID,
        tailored_resume_id: uuid.UUID,
        version_number: int = 1,
    ) -> str:
        suffix = "" if version_number == 1 else f"_v{version_number:02d}"
        return (
            f"accounts/{account_id}/profiles/{profile_id}/"
            f"applications/{application_id}/resumes/{tailored_resume_id}/resume{suffix}.pdf"
        )

    @staticmethod
    def tailored_resume_json(
        account_id: uuid.UUID,
        profile_id: uuid.UUID,
        application_id: uuid.UUID,
        tailored_resume_id: uuid.UUID,
        version_number: int = 1,
    ) -> str:
        suffix = "" if version_number == 1 else f"_v{version_number:02d}"
        return (
            f"accounts/{account_id}/profiles/{profile_id}/"
            f"applications/{application_id}/resumes/{tailored_resume_id}/resume{suffix}.json"
        )

    @staticmethod
    def generation_report_json(
        account_id: uuid.UUID,
        profile_id: uuid.UUID,
        application_id: uuid.UUID,
        tailored_resume_id: uuid.UUID,
        version_number: int = 1,
    ) -> str:
        suffix = "" if version_number == 1 else f"_v{version_number:02d}"
        return (
            f"accounts/{account_id}/profiles/{profile_id}/"
            f"applications/{application_id}/resumes/{tailored_resume_id}/generation-report{suffix}.json"
        )


class StorageProvider(ABC):
    provider_name: str
    bucket_name: str

    @abstractmethod
    def put_bytes(self, object_key: str, data: bytes, content_type: str) -> StoredObject:
        raise NotImplementedError

    @abstractmethod
    def get_bytes(self, object_key: str, expected_sha256: str | None = None) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def delete_object(self, object_key: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def exists(self, object_key: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def generate_presigned_url(
        self, object_key: str, download_filename: str, expires_in_seconds: int = 300
    ) -> str | None:
        raise NotImplementedError

    @abstractmethod
    def list_keys(self, prefix: str) -> list[str]:
        raise NotImplementedError
