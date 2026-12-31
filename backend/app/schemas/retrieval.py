
from pydantic import BaseModel, Field


class SemanticSearchResult(BaseModel):
    chunk_id: int
    symbol_id: int | None = None

    file_path: str
    language: str

    symbol_name: str | None = None
    qualified_name: str | None = None
    symbol_type: str | None = None

    chunk_type: str
    start_line: int
    end_line: int

    content: str
    similarity: float


class SemanticSearchResponse(BaseModel):
    repository_id: int
    ingestion_id: int

    query: str
    model: str

    results_count: int
    results: list[SemanticSearchResult] = Field(
        default_factory=list
    )


class KeywordSearchResult(BaseModel):
    chunk_id: int
    symbol_id: int | None = None

    file_path: str
    language: str

    symbol_name: str | None = None
    qualified_name: str | None = None
    symbol_type: str | None = None

    chunk_type: str
    start_line: int
    end_line: int

    content: str
    bm25_score: float

class KeywordSearchResponse(BaseModel):
    repository_id: int
    ingestion_id: int

    query: str
    index_name: str

    results_count: int
    results: list[KeywordSearchResult] = Field(
        default_factory=list
    )