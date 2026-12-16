"""Rust-backed async S3 DocumentStore via obstore (RustFS locally, Amazon S3 on AWS)."""

from __future__ import annotations

import obstore
from obstore.store import S3Store


class ObstoreDocumentStore:
    """Implements DocumentStore over S3-compatible object storage using obstore."""

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str | None,
        region: str,
        access_key: str,
        secret_key: str,
    ) -> None:
        allow_http = bool(endpoint_url and endpoint_url.startswith("http://"))
        if endpoint_url:
            self._store = S3Store(
                bucket,
                endpoint=endpoint_url,
                region=region,
                access_key_id=access_key,
                secret_access_key=secret_key,
                allow_http=allow_http,
            )
        else:
            self._store = S3Store(
                bucket,
                region=region,
                access_key_id=access_key,
                secret_access_key=secret_key,
            )

    async def put_bytes(self, key: str, data: bytes, *, content_type: str) -> None:
        await obstore.put_async(
            self._store,
            key,
            data,
            attributes={"Content-Type": content_type},
        )

    async def get_bytes(self, key: str) -> bytes:
        try:
            result = await obstore.get_async(self._store, key)
            return bytes(await result.bytes_async())
        except FileNotFoundError as exc:
            msg = f"Document object '{key}' not found."
            raise FileNotFoundError(msg) from exc

    async def exists(self, key: str) -> bool:
        try:
            await obstore.head_async(self._store, key)
        except FileNotFoundError:
            return False
        return True
