from functools import lru_cache

from langchain_voyageai import VoyageAIEmbeddings

from app.core.config import settings


@lru_cache(maxsize=1)
def get_voyage_embeddings() -> VoyageAIEmbeddings:
    if settings.voyage_api_key is None:
        raise RuntimeError("VOYAGE_API_KEY is not configured.")

    return VoyageAIEmbeddings(
        model=settings.voyage_model,
        voyage_api_key=settings.voyage_api_key.get_secret_value(),
        output_dimension=settings.voyage_embedding_dimension,
        batch_size=settings.voyage_batch_size,
        truncation=False,
    )