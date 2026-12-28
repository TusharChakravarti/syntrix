
from typing import Any, Literal

from pydantic import BaseModel, Field

NodeType = Literal["file", "class", "function"]

RelationshipType = Literal[
    "CONTAINS_FILE",
    "CONTAINS_CLASS",
    "CONTAINS_FUNCTION",
    "HAS_METHOD",
    "CALLS",
    "IMPORTS",
    "INHERITS",
]

class DependencyGraphNode(BaseModel):
    id: str
    type: NodeType
    label: str
    data: dict[str, Any] = Field(default_factory=dict)

class DependencyGraphEdge(BaseModel):
    id: str
    source: str
    target: str
    type: RelationshipType
    label: str
    data: dict[str, Any] = Field(default_factory=dict)

class DependencyGraphResponse(BaseModel):
    repository_id: int
    ingestion_id: int
    nodes: list[DependencyGraphNode]
    edges: list[DependencyGraphEdge]
    total_nodes: int
    returned_nodes: int
    has_more: bool
    next_offset: int | None = None

class DependencyGraphNeighborsResponse(BaseModel):
    repository_id: int
    ingestion_id: int
    center_node_id: str
    nodes: list[DependencyGraphNode]
    edges: list[DependencyGraphEdge]
    total_edges: int
    returned_edges: int
    has_more: bool


class DependencyGraphDeclarationResponse(BaseModel):
    repository_id: int
    ingestion_id: int
    declarations: list[DependencyGraphNode] = Field(default_factory=list)