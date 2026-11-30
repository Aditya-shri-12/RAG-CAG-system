"""SQLite (WAL) + NumPy implementation of CacheStore for zero-infra dev and CI."""

import asyncio
import json
import sqlite3
from pathlib import Path

from veritasroute.cache.embedder import cosine_similarity
from veritasroute.domain.models import CacheEntry, CacheStatus, ShadowComparison, TraceSpan


class SQLiteCacheStore:
    """Local file/in-memory cache store with O(1) reverse doc_id -> entry_id invalidation."""

    def __init__(self, db_path: str = "data/veritasroute.db") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = asyncio.Lock()
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
        if self.db_path != ":memory:":
            cur.execute("PRAGMA journal_mode=WAL;")
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS cache_entries (
                entry_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain TEXT NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                hit_count INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_entries_tenant_domain
                ON cache_entries (tenant_id, domain, status);

            CREATE TABLE IF NOT EXISTS reverse_doc_index (
                tenant_id TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                entry_id TEXT NOT NULL,
                PRIMARY KEY (tenant_id, doc_id, entry_id)
            );
            CREATE INDEX IF NOT EXISTS idx_rev_doc
                ON reverse_doc_index (tenant_id, doc_id);

            CREATE TABLE IF NOT EXISTS doc_versions (
                tenant_id TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                version_hash TEXT NOT NULL,
                PRIMARY KEY (tenant_id, doc_id)
            );

            CREATE TABLE IF NOT EXISTS domain_registry (
                tenant_id TEXT NOT NULL,
                domain TEXT NOT NULL,
                strict_webhook_versioned INTEGER NOT NULL,
                domain_version_stamp TEXT NOT NULL,
                PRIMARY KEY (tenant_id, domain)
            );

            CREATE TABLE IF NOT EXISTS traces (
                request_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS shadow_logs (
                request_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    async def ping(self) -> bool:
        async with self._lock:
            row = self._conn.execute("SELECT 1").fetchone()
            return row is not None

    async def store_entry(self, entry: CacheEntry) -> None:
        payload = entry.model_dump_json()
        async with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO cache_entries
                    (entry_id, tenant_id, domain, status, payload_json, hit_count)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.entry_id,
                    entry.tenant_id,
                    entry.domain,
                    entry.status.value,
                    payload,
                    entry.hit_count,
                ),
            )
            doc_ids = {src.doc_id for src in entry.cited_sources}
            for doc_id in doc_ids:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO reverse_doc_index (tenant_id, doc_id, entry_id)
                    VALUES (?, ?, ?)
                    """,
                    (entry.tenant_id, doc_id, entry.entry_id),
                )
            self._conn.commit()

    async def search_candidates(
        self,
        tenant_id: str,
        domain: str,
        query_embedding: list[float],
        top_k: int = 5,
        include_invalidated: bool = False,
    ) -> list[tuple[CacheEntry, float]]:
        async with self._lock:
            if include_invalidated:
                rows = self._conn.execute(
                    """
                    SELECT payload_json, status, hit_count FROM cache_entries
                    WHERE tenant_id = ? AND domain = ?
                    """,
                    (tenant_id, domain),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT payload_json, status, hit_count FROM cache_entries
                    WHERE tenant_id = ? AND domain = ? AND status = ?
                    """,
                    (tenant_id, domain, CacheStatus.ACTIVE.value),
                ).fetchall()

        scored: list[tuple[CacheEntry, float]] = []
        for row in rows:
            entry = CacheEntry.model_validate_json(row["payload_json"])
            entry.status = CacheStatus(row["status"])
            entry.hit_count = int(row["hit_count"])
            sim = cosine_similarity(query_embedding, entry.query_embedding)
            scored.append((entry, sim))

        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]

    async def invalidate_by_doc(self, tenant_id: str, doc_id: str) -> list[str]:
        async with self._lock:
            rows = self._conn.execute(
                """
                SELECT entry_id FROM reverse_doc_index
                WHERE tenant_id = ? AND doc_id = ?
                """,
                (tenant_id, doc_id),
            ).fetchall()
            entry_ids = [str(row["entry_id"]) for row in rows]
            if not entry_ids:
                return []

            placeholders = ",".join("?" for _ in entry_ids)
            self._conn.execute(
                f"""
                UPDATE cache_entries
                SET status = ?
                WHERE entry_id IN ({placeholders})
                """,
                (CacheStatus.INVALIDATED.value, *entry_ids),
            )
            for eid in entry_ids:
                row = self._conn.execute(
                    "SELECT payload_json FROM cache_entries WHERE entry_id = ?",
                    (eid,),
                ).fetchone()
                if row is not None:
                    data = json.loads(row["payload_json"])
                    data["status"] = CacheStatus.INVALIDATED.value
                    self._conn.execute(
                        "UPDATE cache_entries SET payload_json = ? WHERE entry_id = ?",
                        (json.dumps(data), eid),
                    )
            self._conn.commit()
            return entry_ids

    async def increment_hit(self, entry_id: str) -> None:
        async with self._lock:
            self._conn.execute(
                "UPDATE cache_entries SET hit_count = hit_count + 1 WHERE entry_id = ?",
                (entry_id,),
            )
            self._conn.commit()

    async def get_doc_version(self, tenant_id: str, doc_id: str) -> str | None:
        async with self._lock:
            row = self._conn.execute(
                "SELECT version_hash FROM doc_versions WHERE tenant_id = ? AND doc_id = ?",
                (tenant_id, doc_id),
            ).fetchone()
            return str(row["version_hash"]) if row is not None else None

    async def set_doc_version(self, tenant_id: str, doc_id: str, version_hash: str) -> None:
        async with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO doc_versions (tenant_id, doc_id, version_hash)
                VALUES (?, ?, ?)
                """,
                (tenant_id, doc_id, version_hash),
            )
            self._conn.commit()

    async def register_domain(
        self,
        tenant_id: str,
        domain: str,
        strict_webhook_versioned: bool,
        domain_version_stamp: str,
    ) -> None:
        async with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO domain_registry
                    (tenant_id, domain, strict_webhook_versioned, domain_version_stamp)
                VALUES (?, ?, ?, ?)
                """,
                (tenant_id, domain, 1 if strict_webhook_versioned else 0, domain_version_stamp),
            )
            self._conn.commit()

    async def get_domain_config(self, tenant_id: str, domain: str) -> tuple[bool, str]:
        async with self._lock:
            row = self._conn.execute(
                """
                SELECT strict_webhook_versioned, domain_version_stamp FROM domain_registry
                WHERE tenant_id = ? AND domain = ?
                """,
                (tenant_id, domain),
            ).fetchone()
            if row is None:
                return False, ""
            return bool(row["strict_webhook_versioned"]), str(row["domain_version_stamp"])

    async def log_trace(self, span: TraceSpan) -> None:
        async with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO traces (request_id, tenant_id, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (span.request_id, span.tenant_id, span.model_dump_json(), span.created_at.isoformat()),
            )
            self._conn.commit()

    async def log_shadow(self, comparison: ShadowComparison) -> None:
        async with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO shadow_logs (request_id, tenant_id, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    comparison.request_id,
                    comparison.tenant_id,
                    comparison.model_dump_json(),
                    comparison.created_at.isoformat(),
                ),
            )
            self._conn.commit()

    async def list_shadows(
        self, tenant_id: str = "default", limit: int = 200
    ) -> list[ShadowComparison]:
        async with self._lock:
            rows = self._conn.execute(
                """
                SELECT payload_json FROM shadow_logs
                WHERE tenant_id = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (tenant_id, limit),
            ).fetchall()
        return [ShadowComparison.model_validate_json(r["payload_json"]) for r in rows]

    async def list_traces(self, tenant_id: str = "default", limit: int = 200) -> list[TraceSpan]:
        async with self._lock:
            rows = self._conn.execute(
                """
                SELECT payload_json FROM traces
                WHERE tenant_id = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (tenant_id, limit),
            ).fetchall()
        return [TraceSpan.model_validate_json(r["payload_json"]) for r in rows]

    async def clear_all(self) -> None:
        async with self._lock:
            self._conn.executescript(
                """
                DELETE FROM cache_entries;
                DELETE FROM reverse_doc_index;
                DELETE FROM doc_versions;
                DELETE FROM domain_registry;
                DELETE FROM traces;
                DELETE FROM shadow_logs;
                """
            )
            self._conn.commit()
