"""Persistence adapters for PostgreSQL 16 (RLS) and S3/RustFS object storage."""

from salomon_api.storage.in_memory_fii_repo import InMemoryDocumentStore, InMemoryFIIAuditRepository
from salomon_api.storage.postgres_fii_repo import PostgresFIIAuditRepository
from salomon_api.storage.s3_store import ObstoreDocumentStore

__all__ = [
    "InMemoryDocumentStore",
    "InMemoryFIIAuditRepository",
    "ObstoreDocumentStore",
    "PostgresFIIAuditRepository",
]
