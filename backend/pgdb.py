from __future__ import annotations

import copy
import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import asyncpg

logger = logging.getLogger(__name__)


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def _decode_document(value: Any) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        decoded = json.loads(value)
        if isinstance(decoded, dict):
            return decoded
    raise TypeError(f"Unsupported document payload type: {type(value)!r}")


def _get_nested(document: dict, dotted_key: str, default: Any = None) -> Any:
    current = document
    for part in dotted_key.split("."):
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


def _set_nested(document: dict, dotted_key: str, value: Any) -> None:
    current = document
    parts = dotted_key.split(".")
    for part in parts[:-1]:
        next_value = current.get(part)
        if not isinstance(next_value, dict):
            next_value = {}
            current[part] = next_value
        current = next_value
    current[parts[-1]] = _json_safe(value)


def _delete_nested(document: dict, dotted_key: str) -> None:
    current = document
    parts = dotted_key.split(".")
    for part in parts[:-1]:
        current = current.get(part)
        if not isinstance(current, dict):
            return
    if isinstance(current, dict):
        current.pop(parts[-1], None)


def _apply_projection(document: dict | None, projection: dict | None) -> dict | None:
    if document is None or not projection:
        return document

    include_fields = [k for k, v in projection.items() if v and k != "_id"]
    exclude_fields = [k for k, v in projection.items() if not v]

    if include_fields:
        projected = {}
        if projection.get("_id", 1) and "_id" in document:
            projected["_id"] = document["_id"]
        for key in include_fields:
            value = _get_nested(document, key, default=None)
            if value is not None:
                _set_nested(projected, key, copy.deepcopy(value))
        return projected

    projected = copy.deepcopy(document)
    for key in exclude_fields:
        _delete_nested(projected, key)
    return projected


def _apply_update(document: dict, update: dict) -> dict:
    updated = copy.deepcopy(document)
    for key, value in (update.get("$set") or {}).items():
        _set_nested(updated, key, value)
    for key, value in (update.get("$inc") or {}).items():
        current = _get_nested(updated, key, 0) or 0
        _set_nested(updated, key, current + value)
    return updated


def _path_text_expr(field: str) -> tuple[str, str]:
    parts = field.split(".")
    path = "{" + ",".join(parts) + "}"
    return f"document #> '{path}'", f"document #>> '{path}'"


def _normalize_list(values: list[Any]) -> list[str]:
    return [str(v) for v in values]


def _build_filter_sql(query: dict | None, params: list[Any]) -> str:
    if not query:
        return "TRUE"

    clauses: list[str] = []
    for key, value in query.items():
        if key == "$or":
            subclauses = []
            for item in value or []:
                subclauses.append(f"({_build_filter_sql(item, params)})")
            clauses.append("(" + " OR ".join(subclauses or ["FALSE"]) + ")")
            continue
        clauses.append(_build_field_clause(key, value, params))
    return " AND ".join(clauses or ["TRUE"])


def _build_field_clause(field: str, value: Any, params: list[Any]) -> str:
    if field == "_id":
        return _build_id_clause(value, params)

    json_expr, text_expr = _path_text_expr(field)
    exists_expr = (
        f"document ? '{field}'"
        if "." not in field
        else f"{json_expr} IS NOT NULL"
    )

    if isinstance(value, dict):
        subclauses: list[str] = []
        for op, operand in value.items():
            if op == "$in":
                params.append(_normalize_list(list(operand or [])))
                placeholder = f"${len(params)}"
                params.append(_normalize_list(list(operand or [])))
                array_placeholder = f"${len(params)}"
                subclauses.append(
                    "("
                    f"COALESCE({text_expr}, '') = ANY({placeholder}::text[])"
                    " OR "
                    f"({json_expr} IS NOT NULL AND jsonb_typeof({json_expr}) = 'array' "
                    f"AND EXISTS (SELECT 1 FROM unnest({array_placeholder}::text[]) AS v WHERE {json_expr} ? v))"
                    ")"
                )
            elif op == "$ne":
                params.append(str(operand))
                placeholder = f"${len(params)}"
                subclauses.append(f"COALESCE({text_expr}, '') != {placeholder}")
            elif op == "$regex":
                flags = value.get("$options", "")
                params.append(str(operand))
                placeholder = f"${len(params)}"
                regex_operator = "~*" if "i" in flags.lower() else "~"
                subclauses.append(f"COALESCE({text_expr}, '') {regex_operator} {placeholder}")
            elif op == "$options":
                continue
            elif op == "$exists":
                subclauses.append(exists_expr if operand else f"NOT ({exists_expr})")
            else:
                raise ValueError(f"Unsupported query operator: {op}")
        return "(" + " AND ".join(subclauses or ["TRUE"]) + ")"

    params.append(str(value))
    placeholder = f"${len(params)}"
    params.append(str(value))
    array_placeholder = f"${len(params)}"
    return (
        "("
        f"COALESCE({text_expr}, '') = {placeholder}"
        " OR "
        f"({json_expr} IS NOT NULL AND jsonb_typeof({json_expr}) = 'array' AND {json_expr} ? {array_placeholder})"
        ")"
    )


def _build_id_clause(value: Any, params: list[Any]) -> str:
    if isinstance(value, dict):
        subclauses: list[str] = []
        for op, operand in value.items():
            if op == "$in":
                params.append(_normalize_list(list(operand or [])))
                placeholder = f"${len(params)}"
                subclauses.append(f"doc_id = ANY({placeholder}::text[])")
            elif op == "$ne":
                params.append(str(operand))
                placeholder = f"${len(params)}"
                subclauses.append(f"doc_id != {placeholder}")
            else:
                raise ValueError(f"Unsupported _id operator: {op}")
        return "(" + " AND ".join(subclauses or ["TRUE"]) + ")"

    params.append(str(value))
    return f"doc_id = ${len(params)}"


@dataclass
class InsertOneResult:
    inserted_id: str


@dataclass
class UpdateResult:
    matched_count: int
    modified_count: int


@dataclass
class DeleteResult:
    deleted_count: int


class AsyncCursor:
    def __init__(self, collection: "PostgresCollection", query: dict | None, projection: dict | None):
        self.collection = collection
        self.query = query or {}
        self.projection = projection
        self._sort_field: str | None = None
        self._sort_direction = 1
        self._skip = 0
        self._limit: int | None = None

    def sort(self, field: str, direction: int):
        self._sort_field = field
        self._sort_direction = direction
        return self

    def skip(self, value: int):
        self._skip = value
        return self

    def limit(self, value: int):
        self._limit = value
        return self

    async def to_list(self, length: int | None):
        limit = self._limit if self._limit is not None else length
        return await self.collection._find_many(
            self.query,
            projection=self.projection,
            sort_field=self._sort_field,
            sort_direction=self._sort_direction,
            skip=self._skip,
            limit=limit,
        )


class PostgresCollection:
    def __init__(self, database: "PostgresDocumentDB", name: str):
        self.database = database
        self.name = name

    def find(self, query: dict | None = None, projection: dict | None = None) -> AsyncCursor:
        return AsyncCursor(self, query, projection)

    async def find_one(self, query: dict | None = None, projection: dict | None = None) -> dict | None:
        items = await self._find_many(query or {}, projection=projection, limit=1)
        return items[0] if items else None

    async def insert_one(self, document: dict) -> InsertOneResult:
        payload = _json_safe(copy.deepcopy(document))
        doc_id = str(payload.get("_id") or uuid.uuid4())
        payload["_id"] = doc_id
        await self.database.pool.execute(
            """
            INSERT INTO app_documents (collection_name, doc_id, document)
            VALUES ($1, $2, $3::jsonb)
            """,
            self.name,
            doc_id,
            json.dumps(payload),
        )
        return InsertOneResult(inserted_id=doc_id)

    async def insert_many(self, documents: list[dict]) -> None:
        async with self.database.pool.acquire() as conn:
            async with conn.transaction():
                for document in documents:
                    payload = _json_safe(copy.deepcopy(document))
                    doc_id = str(payload.get("_id") or uuid.uuid4())
                    payload["_id"] = doc_id
                    await conn.execute(
                        """
                        INSERT INTO app_documents (collection_name, doc_id, document)
                        VALUES ($1, $2, $3::jsonb)
                        """,
                        self.name,
                        doc_id,
                        json.dumps(payload),
                    )

    async def update_one(self, query: dict, update: dict, upsert: bool = False) -> UpdateResult:
        async with self.database.pool.acquire() as conn:
            async with conn.transaction():
                row = await self._select_one_for_update(conn, query)
                if not row:
                    if upsert:
                        seed = copy.deepcopy(query)
                        if "_id" in seed and isinstance(seed["_id"], dict):
                            seed.pop("_id", None)
                        inserted = _apply_update(seed, update)
                        if "_id" not in inserted:
                            inserted["_id"] = str(uuid.uuid4())
                        await conn.execute(
                            """
                            INSERT INTO app_documents (collection_name, doc_id, document)
                            VALUES ($1, $2, $3::jsonb)
                            """,
                            self.name,
                            str(inserted["_id"]),
                            json.dumps(_json_safe(inserted)),
                        )
                        return UpdateResult(matched_count=1, modified_count=1)
                    return UpdateResult(matched_count=0, modified_count=0)
                updated = _apply_update(_decode_document(row["document"]), update)
                await conn.execute(
                    """
                    UPDATE app_documents
                    SET document = $3::jsonb, updated_at = NOW()
                    WHERE collection_name = $1 AND doc_id = $2
                    """,
                    self.name,
                    row["doc_id"],
                    json.dumps(_json_safe(updated)),
                )
                return UpdateResult(matched_count=1, modified_count=1)

    async def update_many(self, query: dict, update: dict) -> UpdateResult:
        async with self.database.pool.acquire() as conn:
            async with conn.transaction():
                rows = await self._select_for_update(conn, query)
                if not rows:
                    return UpdateResult(matched_count=0, modified_count=0)
                for row in rows:
                    updated = _apply_update(_decode_document(row["document"]), update)
                    await conn.execute(
                        """
                        UPDATE app_documents
                        SET document = $3::jsonb, updated_at = NOW()
                        WHERE collection_name = $1 AND doc_id = $2
                        """,
                        self.name,
                        row["doc_id"],
                        json.dumps(_json_safe(updated)),
                    )
                return UpdateResult(matched_count=len(rows), modified_count=len(rows))

    async def delete_one(self, query: dict) -> DeleteResult:
        async with self.database.pool.acquire() as conn:
            async with conn.transaction():
                row = await self._select_one_for_update(conn, query)
                if not row:
                    return DeleteResult(deleted_count=0)
                await conn.execute(
                    "DELETE FROM app_documents WHERE collection_name = $1 AND doc_id = $2",
                    self.name,
                    row["doc_id"],
                )
                return DeleteResult(deleted_count=1)

    async def count_documents(self, query: dict | None = None) -> int:
        params: list[Any] = [self.name]
        where_sql = _build_filter_sql(query or {}, params)
        row = await self.database.pool.fetchrow(
            f"""
            SELECT COUNT(*) AS count
            FROM app_documents
            WHERE collection_name = $1 AND {where_sql}
            """,
            *params,
        )
        return int(row["count"] if row else 0)

    async def create_index(self, field: str, unique: bool = False) -> None:
        if field == "_id":
            return

        safe_name = f"idx_{self.name}_{field}".replace(".", "_").replace("-", "_")
        unique_sql = "UNIQUE " if unique else ""
        await self.database.pool.execute(
            f"""
            CREATE {unique_sql}INDEX IF NOT EXISTS {safe_name}
            ON app_documents (collection_name, (document ->> '{field}'))
            WHERE collection_name = '{self.name}'
            """
        )

    async def find_one_and_update(self, query: dict, update: dict, return_document: bool = False) -> dict | None:
        async with self.database.pool.acquire() as conn:
            async with conn.transaction():
                row = await self._select_one_for_update(conn, query, skip_locked=True)
                if not row:
                    return None
                original = copy.deepcopy(_decode_document(row["document"]))
                updated = _apply_update(original, update)
                await conn.execute(
                    """
                    UPDATE app_documents
                    SET document = $3::jsonb, updated_at = NOW()
                    WHERE collection_name = $1 AND doc_id = $2
                    """,
                    self.name,
                    row["doc_id"],
                    json.dumps(_json_safe(updated)),
                )
                return _apply_projection(updated if return_document else original, None)

    async def _find_many(
        self,
        query: dict,
        *,
        projection: dict | None = None,
        sort_field: str | None = None,
        sort_direction: int = 1,
        skip: int = 0,
        limit: int | None = None,
    ) -> list[dict]:
        params: list[Any] = [self.name]
        where_sql = _build_filter_sql(query, params)
        order_sql = self._order_by_sql(sort_field, sort_direction)

        sql = f"""
            SELECT doc_id, document
            FROM app_documents
            WHERE collection_name = $1 AND {where_sql}
            {order_sql}
        """
        if skip:
            sql += f" OFFSET {int(skip)}"
        if limit is not None:
            sql += f" LIMIT {int(limit)}"

        rows = await self.database.pool.fetch(sql, *params)
        return [_apply_projection(self._row_to_document(row), projection) for row in rows]

    async def _select_one_for_update(
        self,
        conn: asyncpg.Connection,
        query: dict,
        *,
        skip_locked: bool = False,
    ) -> asyncpg.Record | None:
        rows = await self._select_for_update(conn, query, limit=1, skip_locked=skip_locked)
        return rows[0] if rows else None

    async def _select_for_update(
        self,
        conn: asyncpg.Connection,
        query: dict,
        *,
        limit: int | None = None,
        skip_locked: bool = False,
    ) -> list[asyncpg.Record]:
        params: list[Any] = [self.name]
        where_sql = _build_filter_sql(query, params)
        lock_sql = " FOR UPDATE SKIP LOCKED" if skip_locked else " FOR UPDATE"
        sql = f"""
            SELECT doc_id, document
            FROM app_documents
            WHERE collection_name = $1 AND {where_sql}
            ORDER BY created_at ASC, doc_id ASC
            {lock_sql}
        """
        if limit is not None:
            sql += f" LIMIT {int(limit)}"
        return await conn.fetch(sql, *params)

    def _row_to_document(self, row: asyncpg.Record) -> dict:
        document = dict(_decode_document(row["document"]))
        document["_id"] = str(row["doc_id"])
        return document

    def _order_by_sql(self, field: str | None, direction: int) -> str:
        if not field:
            return "ORDER BY created_at ASC, doc_id ASC"
        if field == "_id":
            order_expr = "doc_id"
        else:
            _, text_expr = _path_text_expr(field)
            order_expr = f"COALESCE({text_expr}, '')"
        order_dir = "DESC" if direction == -1 else "ASC"
        return f"ORDER BY {order_expr} {order_dir}, doc_id ASC"


class PostgresDocumentDB:
    def __init__(self, dsn: str):
        self.dsn = dsn
        self.pool: asyncpg.Pool | None = None
        self._collections: dict[str, PostgresCollection] = {}

    async def connect(self) -> None:
        if self.pool is not None:
            return
        self.pool = await asyncpg.create_pool(
            dsn=self.dsn,
            min_size=int(os.environ.get("POSTGRES_POOL_MIN", "1")),
            max_size=int(os.environ.get("POSTGRES_POOL_MAX", "10")),
            command_timeout=float(os.environ.get("POSTGRES_COMMAND_TIMEOUT", "60")),
        )
        await self.pool.execute(
            """
            CREATE TABLE IF NOT EXISTS app_documents (
                collection_name TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                document JSONB NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (collection_name, doc_id)
            )
            """
        )
        await self.pool.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_app_documents_collection_created
            ON app_documents (collection_name, created_at)
            """
        )

    async def close(self) -> None:
        if self.pool is not None:
            await self.pool.close()
            self.pool = None

    def __getattr__(self, item: str) -> PostgresCollection:
        if item.startswith("_"):
            raise AttributeError(item)
        if item not in self._collections:
            self._collections[item] = PostgresCollection(self, item)
        return self._collections[item]
