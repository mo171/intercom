"""The uploaded files, in MovinDesk's bucket (S3-compatible)."""

from dataclasses import dataclass
from typing import Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import Settings


class FileMissing(Exception):
    """The bucket has no such file."""


class FileTooLarge(Exception):
    """The file is over the limit. It was not downloaded."""


@dataclass(frozen=True)
class StoredFile:
    content: bytes
    etag: str | None


class Files(Protocol):
    def read(self, key: str, max_bytes: int) -> StoredFile: ...


class BucketFiles:
    def __init__(self, client, bucket: str):
        self.client, self.bucket = client, bucket

    @classmethod
    def from_settings(cls, settings: Settings) -> "BucketFiles":
        client = boto3.client(
            "s3", region_name=settings.aws_region, endpoint_url=settings.aws_endpoint_url_s3,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key.get_secret_value(),
            config=Config(s3={"addressing_style": "path"}, connect_timeout=10, read_timeout=30,
                          retries={"max_attempts": 3},
                          response_checksum_validation="when_required"))
        return cls(client, settings.uploads_bucket)

    def read(self, key: str, max_bytes: int) -> StoredFile:
        try:
            found = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                raise FileMissing(key) from error
            raise
        with found["Body"] as body:
            if found.get("ContentLength", 0) > max_bytes:
                raise FileTooLarge(key)
            content = body.read(max_bytes + 1)  # never more than the limit
        if len(content) > max_bytes:
            raise FileTooLarge(key)
        return StoredFile(content, found.get("ETag"))
