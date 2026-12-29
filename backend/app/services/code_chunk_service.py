
from __future__ import annotations

import hashlib
import logging
import math
from collections import defaultdict
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.code_chunk import CodeChunk
from app.models.code_embedding import CodeEmbedding
from app.models.code_symbol import CodeSymbol
from app.models.repository_file import RepositoryFile

from app.services.dependency_resolver.file_index import (
    build_file_index,
    normalize_file_path,
)
from app.services.dependency_resolver.symbol_index import (
    IndexedSymbol,
    build_symbol_index,
)

logger = logging.getLogger(__name__)

MAX_CHUNK_CHARS = 6000
CHUNK_OVERLAP_LINES = 2

def _symbol_key(
    qualified_name: str,
    symbol_type: str,
    start_byte: int,
) -> tuple[str, str, int]:
    return qualified_name, symbol_type, start_byte

def _extract_symbol_source(
    source_code: str,
    symbol: IndexedSymbol,
) -> str:
    """
    Extract source using Tree-sitter UTF-8 byte offsets.
    """
    source_bytes = source_code.encode("utf-8")

    start = symbol.start_byte
    end = symbol.end_byte

    if 0 <= start < end <= len(source_bytes):
        content = source_bytes[start:end].decode(
            "utf-8",
            errors="replace",
        )

        if content.strip():
            return content

    # Fallback to one-based source line locations.
    if symbol.start_line < 1 or symbol.end_line < symbol.start_line:
        return ""

    lines = source_code.splitlines(keepends=True)

    return "".join(
        lines[symbol.start_line - 1:symbol.end_line]
    )


def _split_declaration(
    content: str,
    start_line: int,
) -> list[dict[str, Any]]:
    """
    Split large declarations into line-aware chunks.

    A small overlap preserves context between adjacent chunks.
    Oversized individual lines are split independently.
    """
    line_count = max(1, len(content.splitlines()))

    if len(content) <= MAX_CHUNK_CHARS:
        return [
            {
                "content": content,
                "start_line": start_line,
                "end_line": start_line + line_count - 1,
            }
        ]

    lines = content.splitlines(keepends=True)

    chunks: list[dict[str, Any]] = []
    start_index = 0

    while start_index < len(lines):
        end_index = start_index
        current_chars = 0

        oversized_line_handled = False

        while end_index < len(lines):
            line_length = len(lines[end_index])

            if (
                end_index > start_index
                and current_chars + line_length > MAX_CHUNK_CHARS
            ):
                break
            # Handle an individual line exceeding the chunk limit.
            if (
                end_index == start_index
                and line_length > MAX_CHUNK_CHARS
            ):
                line = lines[end_index]

                for offset in range(0, len(line), MAX_CHUNK_CHARS):
                    piece = line[offset:offset + MAX_CHUNK_CHARS]

                    if piece.strip():
                        chunks.append({
                            "content": piece,
                            "start_line": start_line + end_index,
                            "end_line": start_line + end_index,
                        })

                start_index = end_index + 1
                oversized_line_handled = True
                break

            current_chars += line_length
            end_index += 1
        if oversized_line_handled:
            continue
       

        if end_index <= start_index:
            break

        piece = "".join(lines[start_index:end_index])

        if piece.strip():
            chunks.append(
                {
                    "content": piece,
                    "start_line": start_line + start_index,
                    "end_line": start_line + end_index - 1,
                }
            )

        if end_index >= len(lines):
            break

        start_index = max(
            start_index + 1,
            end_index - CHUNK_OVERLAP_LINES,
        )

    return chunks

def _build_metadata(
    indexed_file: Any,
    symbol: IndexedSymbol,
    part_index: int,
    part_count: int,
    db_symbol: CodeSymbol,
) -> dict[str, Any]:
    return {
        "file_path": indexed_file.file_path,
        "language": indexed_file.language,
        "symbol_name": symbol.name,
        "qualified_name": symbol.qualified_name,
        "symbol_type": db_symbol.symbol_type,
        "graph_id": db_symbol.graph_id,
        "parent_symbol_id": db_symbol.parent_symbol_id,
        "parent_qualified_name": symbol.parent_qualified_name,
        "is_top_level": symbol.is_top_level,
        "is_async": symbol.is_async,
        "symbol_metadata": symbol.metadata,
        "source_start_byte": symbol.start_byte,
        "source_end_byte": symbol.end_byte,
        "part_index": part_index,
        "part_count": part_count,
    }


def _chunk_has_changed(
    chunk: CodeChunk,
    values: dict[str, Any],
) -> bool:
    """
    Return True only when persisted chunk data differs
    from the newly generated chunk data.
    """
    return any(
        getattr(chunk, field) != value
        for field, value in values.items()
    )

async def build_ingestion_indexes(
    db: AsyncSession,
    ingestion_id: int,
) -> tuple[
    dict[str, RepositoryFile],
    Any,
    Any,
]:
    """
    Build FileIndex and SymbolIndex from persisted ingestion records.

    No repository download or source re-parsing occurs.
    """
    result = await db.execute(
        select(RepositoryFile)
        .where(RepositoryFile.ingestion_id == ingestion_id)
        .order_by(RepositoryFile.id.asc())
    )

    repository_files = list(result.scalars().all())

    files_by_path: dict[str, RepositoryFile] = {}

    for repository_file in repository_files:
        normalized_path = normalize_file_path(
            repository_file.file_path
        )

        if normalized_path is None:
            raise ValueError(
                f"Invalid repository file path: "
                f"{repository_file.file_path}"
            )

        if normalized_path in files_by_path:
            raise ValueError(
                f"Duplicate normalized file path: {normalized_path}"
            )

        files_by_path[normalized_path] = repository_file

    file_index = build_file_index(repository_files)
    symbol_index = build_symbol_index(file_index)

    logger.info(
        "Built ingestion indexes: ingestion_id=%s files=%s symbols=%s",
        ingestion_id,
        file_index.total_files,
        symbol_index.total_symbols,
    )

    return files_by_path, file_index, symbol_index

async def _persist_file_chunks(
    db: AsyncSession,
    repository_file: RepositoryFile,
    indexed_file: Any,
    indexed_symbols: list[IndexedSymbol],
) -> dict[str, int]:
    """
    Persist chunks for all indexed declarations in one file.
    """
    if not repository_file.source_code:
        return {
            "symbols_seen": len(indexed_symbols),
        "symbols_matched": 0,
        "symbols_unmatched": len(indexed_symbols),
        "chunks_created": 0,
        "chunks_updated": 0,
        "chunks_unchanged": 0,
        "chunks_deleted": 0,
    }

    symbol_result = await db.execute(
        select(CodeSymbol).where(
            CodeSymbol.file_id == repository_file.id
        )
    )

    db_symbols = list(symbol_result.scalars().all())

    symbols_by_key: dict[
        tuple[str, str, int],
        CodeSymbol,
    ] = {}

    for db_symbol in db_symbols:
        if db_symbol.start_byte is None:
            continue

        key = _symbol_key(
            db_symbol.qualified_name,
            db_symbol.symbol_type,
            db_symbol.start_byte,
        )

        symbols_by_key[key] = db_symbol

    existing_result = await db.execute(
        select(CodeChunk).where(
            CodeChunk.file_id == repository_file.id
        )
    )

    existing_chunks = {
        chunk.chunk_index: chunk
        for chunk in existing_result.scalars().all()
    }

    desired_indexes: set[int] = set()

    chunks_created = 0
    chunks_updated = 0
    chunks_unchanged = 0

    symbols_matched = 0
    symbols_unmatched = 0

    next_chunk_index = 0

    ordered_symbols = sorted(
        indexed_symbols,
        key=lambda item: (
            item.start_byte,
            item.end_byte,
            item.qualified_name,
        ),
    )

    for indexed_symbol in ordered_symbols:
        key = _symbol_key(
            indexed_symbol.qualified_name,
            indexed_symbol.kind,
            indexed_symbol.start_byte,
        )

        db_symbol = symbols_by_key.get(key)

        if db_symbol is None:
            symbols_unmatched += 1

            logger.warning(
                "No persisted CodeSymbol match: file=%s symbol=%s "
                "kind=%s start_byte=%s",
                indexed_file.file_path,
                indexed_symbol.qualified_name,
                indexed_symbol.kind,
                indexed_symbol.start_byte,
            )
            continue

        symbols_matched += 1

        source = _extract_symbol_source(
            repository_file.source_code,
            indexed_symbol,
        )

        if not source.strip():
            continue

        pieces = _split_declaration(
            source,
            indexed_symbol.start_line,
        )

        part_count = len(pieces)

        for part_index, piece in enumerate(pieces):
            content = piece["content"]

            if not content.strip():
                continue

            chunk_index = next_chunk_index
            next_chunk_index += 1

            desired_indexes.add(chunk_index)

            content_hash = hashlib.sha256(
                content.encode("utf-8")
            ).hexdigest()

            metadata = _build_metadata(
                indexed_file,
                indexed_symbol,
                part_index,
                part_count,
                db_symbol,
            )

            estimated_tokens = max(
                1,
                math.ceil(len(content) / 4),
            )
            chunk = existing_chunks.get(chunk_index)

            chunk_values = {
                "symbol_id": db_symbol.id,
                "content": content,
                "content_hash": content_hash,
                "start_line": piece["start_line"],
                "end_line": piece["end_line"],
                "token_count": estimated_tokens,
                "chunk_type": (
                    "symbol" if part_count == 1 else "symbol_part"
                ),
                "metadata_json": metadata,
            }

            if chunk is None:
                chunk = CodeChunk(
                    file_id=repository_file.id,
                    chunk_index=chunk_index,
                    **chunk_values,
                )

                db.add(chunk)
                chunks_created += 1

            elif _chunk_has_changed(chunk, chunk_values):
                # Only invalidate embeddings when the actual
                # chunk content has changed.
                if chunk.content_hash != content_hash:
                    await db.execute(
                        delete(CodeEmbedding).where(
                            CodeEmbedding.chunk_id == chunk.id
                        )
                    )

                for field, value in chunk_values.items():
                    setattr(chunk, field, value)

                chunks_updated += 1

            else:
                chunks_unchanged += 1

            

          

    
    if symbols_unmatched:
        raise ValueError(
            f"Cannot safely synchronize chunks for file "
            f"{repository_file.file_path}: "
            f"{symbols_unmatched} indexed symbols have no "
            f"matching CodeSymbol records."
        )

    await db.flush()

    stale_indexes = set(existing_chunks) - desired_indexes

    if stale_indexes:
        await db.execute(
            delete(CodeChunk).where(
                CodeChunk.file_id == repository_file.id,
                CodeChunk.chunk_index.in_(stale_indexes),
            )
        )

    await db.flush()

        
    return {
    "symbols_seen": len(indexed_symbols),
    "symbols_matched": symbols_matched,
    "symbols_unmatched": symbols_unmatched,
    "chunks_created": chunks_created,
    "chunks_updated": chunks_updated,
    "chunks_unchanged": chunks_unchanged,
    "chunks_deleted": len(stale_indexes),
}

async def persist_ingestion_chunks(
    db: AsyncSession,
    ingestion_id: int,
) -> dict[str, int]:
    """
    Build indexes and persist symbol-aware chunks for an ingestion.

    The caller is responsible for committing or rolling back.
    """
    (
        files_by_path,
        file_index,
        symbol_index,
    ) = await build_ingestion_indexes(
        db,
        ingestion_id,
    )

    symbols_by_file = symbol_index.symbols_by_file

    totals = {
    "ingestion_id": ingestion_id,
    "files_seen": file_index.total_files,
    "files_skipped": 0,
    "symbols_indexed": symbol_index.total_symbols,
    "symbols_matched": 0,
    "symbols_unmatched": 0,
    "chunks_created": 0,
    "chunks_updated": 0,
    "chunks_unchanged": 0,
    "chunks_deleted": 0,
}

    for file_path, indexed_file in file_index.files_by_path.items():
        repository_file = files_by_path[file_path]

        if not repository_file.source_code:
            totals["files_skipped"] += 1
            continue

        result = await _persist_file_chunks(
            db=db,
            repository_file=repository_file,
            indexed_file=indexed_file,
            indexed_symbols=symbols_by_file.get(file_path, []),
        )

        for key in (

    "symbols_matched",
    "symbols_unmatched",
    "chunks_created",
    "chunks_updated",
    "chunks_unchanged",
    "chunks_deleted",
        ):
            totals[key] += result[key]

    await db.flush()

    logger.info(
        "Chunk persistence completed: %s",
        totals,
    )

    return totals