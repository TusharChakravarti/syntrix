
from typing import Any

from neo4j import AsyncManagedTransaction

from app.core.neo4j import get_neo4j_driver
from app.schemas.dependency_graph import (
    DependencyGraphEdge,
    DependencyGraphNode,
    DependencyGraphNeighborsResponse,
)

NODE_LABELS = {
    "file": "File",
    "class": "Class",
    "function": "Function",
}

RELATIONSHIP_TYPES = {
    "CONTAINS_FILE",
    "CONTAINS_CLASS",
    "CONTAINS_FUNCTION",
    "HAS_METHOD",
    "CALLS",
    "IMPORTS",
    "INHERITS",
}

STRUCTURAL_RELATIONSHIPS = {
    "CONTAINS_FILE",
    "CONTAINS_CLASS",
    "CONTAINS_FUNCTION",
    "HAS_METHOD",
}

DEFAULT_NODE_TYPES = {"file", "class", "function"}

DEFAULT_RELATIONSHIP_TYPES = RELATIONSHIP_TYPES.copy()

FIND_CENTER_QUERY = """
MATCH (center)
WHERE center.repository_id = $repository_id
  AND center.ingestion_id = $ingestion_id
  AND (
      (
          center:File
          AND 'file:' + toString(center.id) = $node_id
      )
      OR (
          (center:Class OR center:Function)
          AND center.graph_id = $node_id
      )
  )
OPTIONAL MATCH (center_file:File {
    id: coalesce(center.file_id, center.id),
    repository_id: $repository_id,
    ingestion_id: $ingestion_id
})
RETURN center, center_file.file_path AS file_path
LIMIT 1
"""

COUNT_NEIGHBORS_QUERY = """
MATCH (center)
WHERE center.repository_id = $repository_id
  AND center.ingestion_id = $ingestion_id
  AND (
      (
          center:File
          AND 'file:' + toString(center.id) = $node_id
      )
      OR (
          (center:Class OR center:Function)
          AND center.graph_id = $node_id
      )
  )

MATCH (center)-[r]-(neighbor)
WHERE neighbor.repository_id = $repository_id
  AND neighbor.ingestion_id = $ingestion_id
  AND any(label IN labels(neighbor) WHERE label IN $node_labels)
  AND type(r) IN $relationship_types
  AND (
      type(r) IN $structural_relationships
      OR (
          r.repository_id = $repository_id
          AND r.ingestion_id = $ingestion_id
          AND r.status = 'resolved'
      )
  )
RETURN count(r) AS total_edges
"""

FETCH_NEIGHBORS_QUERY = """
MATCH (center)
WHERE center.repository_id = $repository_id
  AND center.ingestion_id = $ingestion_id
  AND (
      (
          center:File
          AND 'file:' + toString(center.id) = $node_id
      )
      OR (
          (center:Class OR center:Function)
          AND center.graph_id = $node_id
      )
  )

MATCH (center)-[r]-(neighbor)
WHERE neighbor.repository_id = $repository_id
  AND neighbor.ingestion_id = $ingestion_id
  AND any(label IN labels(neighbor) WHERE label IN $node_labels)
  AND type(r) IN $relationship_types
  AND (
      type(r) IN $structural_relationships
      OR (
          r.repository_id = $repository_id
          AND r.ingestion_id = $ingestion_id
          AND r.status = 'resolved'
      )
  )

OPTIONAL MATCH (center_file:File {
    id: coalesce(center.file_id, center.id),
    repository_id: $repository_id,
    ingestion_id: $ingestion_id
})

OPTIONAL MATCH (neighbor_file:File {
    id: coalesce(neighbor.file_id, neighbor.id),
    repository_id: $repository_id,
    ingestion_id: $ingestion_id
})

WITH center, neighbor, r,
     center_file.file_path AS center_file_path,
     neighbor_file.file_path AS neighbor_file_path,
     startNode(r) AS source,
     endNode(r) AS target

RETURN
    center,
    neighbor,
    r,
    source,
    target,
    CASE
        WHEN source = center THEN center_file_path
        ELSE neighbor_file_path
    END AS source_file_path,
    CASE
        WHEN target = center THEN center_file_path
        ELSE neighbor_file_path
    END AS target_file_path

ORDER BY type(r), coalesce(
    r.call_site_id,
    r.import_id,
    r.inheritance_id,
    ''
)
LIMIT $limit
"""

def _node_id(node: Any) -> str:
    properties = dict(node)

    if "File" in node.labels:
        return f"file:{properties['id']}"

    return properties["graph_id"]

def _node_type(node: Any) -> str:
    labels = set(node.labels)

    if "File" in labels:
        return "file"
    if "Class" in labels:
        return "class"
    if "Function" in labels:
        return "function"

    raise ValueError(f"Unsupported graph node labels: {labels}")

def _build_node(
    node: Any,
    file_path: str | None = None,
) -> DependencyGraphNode:
    properties = dict(node)
    node_type = _node_type(node)

    properties.pop("structure_json", None)

    if file_path:
        properties["file_path"] = file_path

    if node_type == "file":
        label = properties.get("file_path", str(properties.get("id")))
    else:
        label = properties.get("name") or properties.get("qualified_name") or "Unknown"

    return DependencyGraphNode(
        id=_node_id(node),
        type=node_type,
        label=label,
        data=properties,
    )

def _build_edge(
    relationship: Any,
    source: Any,
    target: Any,
    source_file_path: str | None,
    target_file_path: str | None,
) -> DependencyGraphEdge:
    properties = dict(relationship)
    relationship_type = relationship.type

    source_id = _node_id(source)
    target_id = _node_id(target)

    stable_id = (
        properties.get("call_site_id")
        or properties.get("import_id")
        or properties.get("inheritance_id")
    )

    edge_id = (
        f"{relationship_type}:{stable_id}"
        if stable_id
        else f"{relationship_type}:{source_id}:{target_id}"
    )

    if source_file_path:
        properties.setdefault("source_file", source_file_path)

    if target_file_path:
        properties.setdefault("target_file", target_file_path)

    return DependencyGraphEdge(
        id=edge_id,
        source=source_id,
        target=target_id,
        type=relationship_type,
        label=relationship_type,
        data=properties,
    )

async def _fetch_neighbors(
    tx: AsyncManagedTransaction,
    repository_id: int,
    ingestion_id: int,
    node_id: str,
    node_types: list[str],
    relationship_types: list[str],
    limit: int,
) -> DependencyGraphNeighborsResponse | None:
    params = {
        "repository_id": repository_id,
        "ingestion_id": ingestion_id,
        "node_id": node_id,
        "node_labels": [NODE_LABELS[item] for item in node_types],
        "relationship_types": relationship_types,
        "structural_relationships": list(STRUCTURAL_RELATIONSHIPS),
    }

    center_result = await tx.run(FIND_CENTER_QUERY, params)
    center_record = await center_result.single()

    if center_record is None:
        return None

    center = center_record["center"]
    center_file_path = center_record["file_path"]

    count_result = await tx.run(COUNT_NEIGHBORS_QUERY, params)
    count_record = await count_result.single()
    total_edges = count_record["total_edges"] if count_record else 0

    nodes: dict[str, DependencyGraphNode] = {
        _node_id(center): _build_node(center, center_file_path)
    }
    edges: list[DependencyGraphEdge] = []

    fetch_result = await tx.run(
        FETCH_NEIGHBORS_QUERY,
        {**params, "limit": limit},
    )

    async for record in fetch_result:
        neighbor = record["neighbor"]
        source = record["source"]
        target = record["target"]
        relationship = record["r"]

        neighbor_file_path = record["target_file_path"] if target == neighbor else record["source_file_path"]

        neighbor_key = _node_id(neighbor)
        if neighbor_key not in nodes:
            nodes[neighbor_key] = _build_node(
                neighbor,
                neighbor_file_path,
            )

        source_key = _node_id(source)
        target_key = _node_id(target)

        if source_key not in nodes:
            source_path = (
                record["source_file_path"]
                if source == center
                else neighbor_file_path
            )
            nodes[source_key] = _build_node(source, source_path)

        if target_key not in nodes:
            target_path = (
                record["target_file_path"]
                if target == center
                else neighbor_file_path
            )
            nodes[target_key] = _build_node(target, target_path)

        edges.append(
            _build_edge(
                relationship,
                source,
                target,
                record["source_file_path"],
                record["target_file_path"],
            )
        )

    return DependencyGraphNeighborsResponse(
        repository_id=repository_id,
        ingestion_id=ingestion_id,
        center_node_id=node_id,
        nodes=list(nodes.values()),
        edges=edges,
        total_edges=total_edges,
        returned_edges=len(edges),
        has_more=total_edges > len(edges),
    )

async def get_dependency_graph_neighbors(
    repository_id: int,
    ingestion_id: int,
    node_id: str,
    node_types: list[str] | None = None,
    relationship_types: list[str] | None = None,
    limit: int = 100,
) -> DependencyGraphNeighborsResponse | None:
    selected_node_types = node_types or list(DEFAULT_NODE_TYPES)
    selected_relationship_types = (
        relationship_types or list(DEFAULT_RELATIONSHIP_TYPES)
    )

    invalid_nodes = set(selected_node_types) - set(NODE_LABELS)
    if invalid_nodes:
        raise ValueError(f"Invalid node types: {sorted(invalid_nodes)}")

    invalid_relationships = (
        set(selected_relationship_types) - RELATIONSHIP_TYPES
    )
    if invalid_relationships:
        raise ValueError(
            f"Invalid relationship types: {sorted(invalid_relationships)}"
        )

    if limit < 1 or limit > 500:
        raise ValueError("limit must be between 1 and 500")

    driver = get_neo4j_driver()

    async with driver.session() as session:
        return await session.execute_read(
            _fetch_neighbors,
            repository_id,
            ingestion_id,
            node_id,
            selected_node_types,
            selected_relationship_types,
            limit,
        )