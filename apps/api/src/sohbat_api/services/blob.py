"""Object storage for recordings and async answers: S3/MinIO, or memory in tests and demos.

Keys are ``<tenant>/<kind>/<session>/<name>``; the bucket encrypts server side. Playback is a
presigned URL that lives five minutes (spec §10.9); nothing is public.
"""

import re
from typing import Protocol

import anyio
import structlog

from sohbat_api.settings import Settings

log = structlog.get_logger()
_SAFE = re.compile(r"[^a-zA-Z0-9._/-]")


def key_for(tenant_id: str, kind: str, session_id: str, name: str) -> str:
    return _SAFE.sub("_", f"{tenant_id}/{kind}/{session_id}/{name}")


class BlobStore(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...
    async def delete_prefix(self, prefix: str) -> int: ...
    async def exists(self, key: str) -> bool: ...
    async def url(self, key: str, *, seconds: int, start_s: float = 0.0) -> str: ...
    async def count_prefix(self, prefix: str) -> int: ...


class MemoryBlobStore:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    async def get(self, key: str) -> bytes:
        return self.objects[key][0]

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    async def delete_prefix(self, prefix: str) -> int:
        keys = [k for k in self.objects if k.startswith(prefix)]
        for k in keys:
            del self.objects[k]
        return len(keys)

    async def exists(self, key: str) -> bool:
        return key in self.objects

    async def count_prefix(self, prefix: str) -> int:
        return sum(1 for k in self.objects if k.startswith(prefix))

    async def url(self, key: str, *, seconds: int, start_s: float = 0.0) -> str:
        return f"memory://{key}?ttl={seconds}#t={start_s:.1f}"


class S3BlobStore:
    """boto3 in a worker thread (the SDK is blocking)."""

    def __init__(self, settings: Settings) -> None:
        import boto3  # local import: the SDK is only needed when S3 is configured
        from botocore.config import Config

        self._bucket = settings.s3_bucket
        self._sse = settings.s3_server_side_encryption
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        extra = {"ServerSideEncryption": self._sse} if self._sse else {}
        await anyio.to_thread.run_sync(
            lambda: self._client.put_object(
                Bucket=self._bucket, Key=key, Body=data, ContentType=content_type, **extra
            )
        )

    async def get(self, key: str) -> bytes:
        def read() -> bytes:
            body: bytes = self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()
            return body

        return await anyio.to_thread.run_sync(read)

    async def delete(self, key: str) -> None:
        await anyio.to_thread.run_sync(
            lambda: self._client.delete_object(Bucket=self._bucket, Key=key)
        )

    def _keys(self, prefix: str) -> list[str]:
        out: list[str] = []
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self._bucket, Prefix=prefix):
            out.extend(o["Key"] for o in page.get("Contents", []))
        return out

    async def delete_prefix(self, prefix: str) -> int:
        def run() -> int:
            keys = self._keys(prefix)
            for chunk in range(0, len(keys), 500):
                self._client.delete_objects(
                    Bucket=self._bucket,
                    Delete={"Objects": [{"Key": k} for k in keys[chunk : chunk + 500]]},
                )
            return len(keys)

        return await anyio.to_thread.run_sync(run)

    async def count_prefix(self, prefix: str) -> int:
        return len(await anyio.to_thread.run_sync(lambda: self._keys(prefix)))

    async def exists(self, key: str) -> bool:
        def head() -> bool:
            try:
                self._client.head_object(Bucket=self._bucket, Key=key)
            except Exception:
                return False
            return True

        return await anyio.to_thread.run_sync(head)

    async def url(self, key: str, *, seconds: int, start_s: float = 0.0) -> str:
        def sign() -> str:
            return str(
                self._client.generate_presigned_url(
                    "get_object",
                    Params={
                        "Bucket": self._bucket,
                        "Key": key,
                        "ResponseContentDisposition": "inline",  # play, do not download
                    },
                    ExpiresIn=seconds,
                )
            )

        return await anyio.to_thread.run_sync(sign) + f"#t={start_s:.1f}"


def build_blob_store(settings: Settings) -> BlobStore:
    if settings.s3_endpoint and settings.s3_access_key:
        return S3BlobStore(settings)
    return MemoryBlobStore()


async def ensure_bucket(settings: Settings) -> None:
    """Create the bucket on a local MinIO (a no-op when it exists or S3 is not configured)."""
    if not (settings.s3_endpoint and settings.s3_access_key):
        return
    store = S3BlobStore(settings)

    def make() -> None:
        try:
            store._client.head_bucket(Bucket=settings.s3_bucket)
        except Exception:
            store._client.create_bucket(Bucket=settings.s3_bucket)

    await anyio.to_thread.run_sync(make)
