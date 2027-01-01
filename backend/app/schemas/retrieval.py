
from pydantic import BaseModel, Field
from typing import Any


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


class HybridSearchResult(BaseModel):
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

    # Individual retrieval rankings
    semantic_rank: int | None = None
    keyword_rank: int | None = None

    # Original retrieval scores
    semantic_similarity: float | None = None
    bm25_score: float | None = None

    # Combined RRF score
    rrf_score: float


class HybridSearchResponse(BaseModel):
    repository_id: int
    ingestion_id: int

    query: str

    semantic_results_count: int
    keyword_results_count: int
    fused_results_count: int

    candidate_k: int
    final_top_k: int

    results: list[HybridSearchResult] = Field(
        default_factory=list
    )


class GraphNeighborContext(BaseModel):
    node_type: str
    graph_id: str | None = None
    node_id: int | None = None

    name: str | None = None
    qualified_name: str | None = None
    file_path: str | None = None

    start_line: int | None = None
    end_line: int | None = None

    properties: dict[str, Any] = Field(
        default_factory=dict
    )


class GraphRelationshipContext(BaseModel):
    relationship_type: str

    # Whether the relationship points away from or towards
    # the retrieved declaration.
    direction: str

    neighbor: GraphNeighborContext

    properties: dict[str, Any] = Field(
        default_factory=dict
    )


class GraphContext(BaseModel):
    seed_graph_id: str
    seed_node_type: str

    relationships_count: int

    relationships: list[GraphRelationshipContext] = Field(
        default_factory=list
    )

    truncated: bool = False


class GraphEnrichedHybridSearchResult(HybridSearchResult):
    graph_context: GraphContext | None = None


class GraphEnrichedHybridSearchResponse(HybridSearchResponse):
    graph_enriched_chunks: int
    graph_nodes_found: int
    graph_relationships_found: int

    results: list[GraphEnrichedHybridSearchResult] = Field(
        default_factory=list
    )
