
from pydantic import SecretStr

from app.core.config import settings
from app.services.embeddings.voyage import get_voyage_embeddings


def test_voyage_provider_uses_configured_settings(monkeypatch):
    monkeypatch.setattr(
        settings,
        "voyage_api_key",
        SecretStr("test-api-key"),
    )
    monkeypatch.setattr(settings, "voyage_model", "voyage-code-4")
    monkeypatch.setattr(settings, "voyage_embedding_dimension", 1024)
    monkeypatch.setattr(settings, "voyage_batch_size", 32)

    get_voyage_embeddings.cache_clear()

    try:
        provider = get_voyage_embeddings()

        assert provider.model == "voyage-code-4"
        assert provider.output_dimension == 1024
        assert provider.batch_size == 32
        assert provider.truncation is False
    finally:
        get_voyage_embeddings.cache_clear()


def test_voyage_provider_requires_api_key(monkeypatch):
    monkeypatch.setattr(settings, "voyage_api_key", None)

    get_voyage_embeddings.cache_clear()

    try:
        try:
            get_voyage_embeddings()
            assert False, "Expected RuntimeError"
        except RuntimeError as exc:
            assert "VOYAGE_API_KEY" in str(exc)
    finally:
        get_voyage_embeddings.cache_clear()
