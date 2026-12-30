
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import settings
from app.services.embeddings import embedding_service


def make_result(values):
    result = MagicMock()
    result.scalars.return_value.all.return_value = values
    return result


def make_chunk(
    chunk_id: int,
    content: str,
    token_count: int = 100,
):
    return SimpleNamespace(
        id=chunk_id,
        content=content,
        token_count=token_count,
    )


def configure_settings(monkeypatch):
    monkeypatch.setattr(settings, "voyage_model", "voyage-code-4")
    monkeypatch.setattr(settings, "voyage_embedding_dimension", 2)
    monkeypatch.setattr(settings, "voyage_batch_size", 2)


@pytest.mark.asyncio
async def test_generates_embeddings_in_batches(monkeypatch):
    configure_settings(monkeypatch)

    chunks = [
    make_chunk(1, "class User:", token_count=800),
    make_chunk(2, "def get_user(): pass", token_count=800),
    make_chunk(3, "class Repository:", token_count=100),
]

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            make_result(chunks),
            make_result([]),
        ]
    )
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    provider = MagicMock()
    provider.aembed_documents = AsyncMock(
    side_effect=[
        [[0.1, 0.2]],
        [[0.3, 0.4], [0.5, 0.6]],
    ]
)

    monkeypatch.setattr(
        embedding_service,
        "get_voyage_embeddings",
        lambda: provider,
    )

    stats = await embedding_service.generate_embeddings_for_ingestion(
        db,
        ingestion_id=26,
    )

    assert stats["chunks_seen"] == 3
    assert stats["embeddings_created"] == 3
    assert stats["embeddings_skipped"] == 0
    assert stats["batches_processed"] == 2

    assert provider.aembed_documents.await_count == 2
    assert db.add_all.call_count == 2
    assert db.commit.await_count == 2
    db.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_skips_existing_embeddings(monkeypatch):
    configure_settings(monkeypatch)

    chunks = [
        make_chunk(1, "class User:"),
        make_chunk(2, "class Repository:"),
    ]

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            make_result(chunks),
            make_result([1, 2]),
        ]
    )
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    provider = MagicMock()
    provider.aembed_documents = AsyncMock()

    monkeypatch.setattr(
        embedding_service,
        "get_voyage_embeddings",
        lambda: provider,
    )

    stats = await embedding_service.generate_embeddings_for_ingestion(
        db,
        ingestion_id=26,
    )

    assert stats["chunks_seen"] == 2
    assert stats["embeddings_created"] == 0
    assert stats["embeddings_skipped"] == 2
    assert stats["batches_processed"] == 0

    provider.aembed_documents.assert_not_awaited()
    db.add_all.assert_not_called()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_skips_empty_chunks(monkeypatch):
    configure_settings(monkeypatch)

    chunks = [
        make_chunk(1, "class User:"),
        make_chunk(2, "   "),
    ]

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            make_result(chunks),
            make_result([]),
        ]
    )
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    provider = MagicMock()
    provider.aembed_documents = AsyncMock(
        return_value=[[0.1, 0.2]]
    )

    monkeypatch.setattr(
        embedding_service,
        "get_voyage_embeddings",
        lambda: provider,
    )

    stats = await embedding_service.generate_embeddings_for_ingestion(
        db,
        ingestion_id=26,
    )

    assert stats["chunks_seen"] == 2
    assert stats["embeddings_created"] == 1
    assert stats["empty_chunks_skipped"] == 1
    assert stats["batches_processed"] == 1

    provider.aembed_documents.assert_awaited_once_with(["class User:"])


@pytest.mark.asyncio
async def test_rolls_back_when_provider_fails(monkeypatch):
    configure_settings(monkeypatch)

    chunks = [make_chunk(1, "class User:")]

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            make_result(chunks),
            make_result([]),
        ]
    )
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    provider = MagicMock()
    provider.aembed_documents = AsyncMock(
        side_effect=RuntimeError("Provider unavailable")
    )

    monkeypatch.setattr(
        embedding_service,
        "get_voyage_embeddings",
        lambda: provider,
    )

    with pytest.raises(RuntimeError, match="Provider unavailable"):
        await embedding_service.generate_embeddings_for_ingestion(
            db,
            ingestion_id=26,
        )

    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_rejects_invalid_ingestion_id():
    db = MagicMock()

    with pytest.raises(ValueError, match="positive integer"):
        await embedding_service.generate_embeddings_for_ingestion(
            db,
            ingestion_id=0,
        )

    db.execute.assert_not_called()
