"""
Thin wrapper around boto3 for S3-compatible object storage (AWS S3 or MinIO
locally). Isolated behind a small interface so the rest of the app never
touches boto3 directly.
"""

import logging
import uuid
from functools import lru_cache

import boto3
from botocore.client import Config as BotoConfig
from botocore.exceptions import ClientError

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


class StorageService:
    def __init__(self) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
            config=BotoConfig(signature_version="s3v4"),
        )
        self._bucket = settings.S3_BUCKET_NAME
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        """Best-effort bucket bootstrap for local dev (MinIO), where the app
        owns the whole account. Against a real provider (AWS S3, Backblaze,
        etc.) the deploy-time bucket is normally pre-created and the app's
        IAM credentials are scoped to that one bucket's objects only, with
        no s3:ListAllMyBuckets or s3:CreateBucket permission -- so a denied
        check here is expected, not fatal. head_bucket confirms the bucket
        itself is reachable with whatever permissions we do have, without
        requiring the account-wide list permission.
        """
        try:
            self._client.head_bucket(Bucket=self._bucket)
            return
        except ClientError as exc:
            status = exc.response.get("Error", {}).get("Code")
            if status not in {"404", "NoSuchBucket"}:
                # Likely a permissions error (403) rather than a missing
                # bucket -- assume it exists and let real operations
                # surface any actual problem.
                logger.warning(
                    "Could not verify S3 bucket %r (%s); assuming it exists.",
                    self._bucket,
                    status,
                )
                return
        try:
            self._client.create_bucket(Bucket=self._bucket)
        except ClientError as exc:
            logger.warning(
                "Could not create S3 bucket %r (%s); assuming an operator "
                "already created it out-of-band.",
                self._bucket,
                exc.response.get("Error", {}).get("Code"),
            )

    def upload_audio(self, file_obj, content_type: str, organization_id: str) -> str:
        """Uploads a file-like object and returns its storage key."""
        key = f"org/{organization_id}/audio/{uuid.uuid4()}"
        self._client.upload_fileobj(
            file_obj, self._bucket, key, ExtraArgs={"ContentType": content_type}
        )
        return key

    def get_content_type(self, key: str) -> str | None:
        """The content type recorded when the object was uploaded."""
        return self._client.head_object(Bucket=self._bucket, Key=key).get("ContentType")

    def get_presigned_url(self, key: str, expires_in: int = 3600) -> str:
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    def download_to_path(self, key: str, dest_path: str) -> None:
        self._client.download_file(self._bucket, key, dest_path)

    def delete_object(self, key: str) -> None:
        """Permanently deletes an object, including every stored version of it.

        A plain S3 `delete_object` on a *versioned* bucket -- which is how
        Backblaze B2 buckets behave by default -- doesn't free any space: it
        only adds a "hide marker" on top, and the original file's bytes stay
        stored (and billed) underneath it. To really reclaim the space, each
        version and marker of this exact key is deleted by its version id.
        If the credentials aren't allowed to list versions (or the bucket
        isn't versioned), this falls back to a plain delete.
        """
        deleted_any = False
        try:
            paginator = self._client.get_paginator("list_object_versions")
            for page in paginator.paginate(Bucket=self._bucket, Prefix=key):
                for entry in [*page.get("Versions", []), *page.get("DeleteMarkers", [])]:
                    if entry["Key"] != key:  # Prefix matching can return longer keys
                        continue
                    params = {"Bucket": self._bucket, "Key": key}
                    version_id = entry.get("VersionId")
                    if version_id and version_id != "null":
                        params["VersionId"] = version_id
                    self._client.delete_object(**params)
                    deleted_any = True
        except ClientError as exc:
            logger.warning(
                "Could not list versions for %r (%s); falling back to a plain delete.",
                key,
                exc.response.get("Error", {}).get("Code"),
            )
        if not deleted_any:
            self._client.delete_object(Bucket=self._bucket, Key=key)


@lru_cache
def get_storage_service() -> StorageService:
    return StorageService()
