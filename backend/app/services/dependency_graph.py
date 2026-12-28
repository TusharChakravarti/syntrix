
import logging
from typing import Any

from neo4j import AsyncManagedTransaction

from app.core.neo4j import get_neo4j_driver

logger = logging.getLogger(__name__)

NODE_LABELS = {
    "file": "File",
    "class": "Class",
    "function": "Function",
}

ALLOWED_RELATIONSHIPS = {
    "CONTAINS_FILE",
    "CONTAINS_CLASS",
    "CONTAINS_FUNCTION",
    "HAS_METHOD",
    "CALLS",
    "IMPORTS",
    "INHERITS",
}

DEFAULT_NODE_TYPES = ["file", "class", "function"]

DEFAULT_RELATIONSHIP_TYPES = [
    "CONTAINS_FILE",
    "CONTAINS_CLASS",
    "CONTAINS_FUNCTION",
    "HAS_METHOD",
    "CALLS",
    "IMPORTS",
    "INHERITS",
]


COUNT_NODES_QUERY = """
MATCH (n)
WHERE
    n.repository_id = $repository_id
    AND n.ingestion_id = $ingestion_id
    AND any(label IN labels(n) WHERE label IN $node_labels)
RETURN count(n) AS total
"""


FETCH_NODES_QUERY = """
MATCH (n)
WHERE
    n.repository_id = $repository_id
    AND n.ingestion_id = $ingestion_id
    AND any(label IN labels(n) WHERE label IN $node_labels)

OPTIONAL MATCH (f:File)
WHERE
    f.id = n.file_id
    OR (n:File AND f.id = n.id)

WITH
    n,
    labels(n) AS node_labels,
    head(collect(DISTINCT f.file_path)) AS file_path

ORDER BY
    CASE
        WHEN n:File THEN toString(n.id)
        ELSE n.graph_id
    END

SKIP $offset
LIMIT $limit

RETURN
    properties(n) AS properties,
    node_labels,
    file_path
"""


FETCH_EDGES_QUERY = """
MATCH (source)-[r]->(target)

WITH
    source,
    target,
    r,
    CASE
        WHEN source:File THEN 'file:' + toString(source.id)
        ELSE source.graph_id
    END AS source_id,
    CASE
        WHEN target:File THEN 'file:' + toString(target.id)
        ELSE target.graph_id
    END AS target_id

WHERE
    source_id IN $node_ids
    AND target_id IN $node_ids
    AND type(r) IN $relationship_types

    AND source.repository_id = $repository_id
    AND source.ingestion_id = $ingestion_id

    AND target.repository_id = $repository_id
    AND target.ingestion_id = $ingestion_id

    AND (
        type(r) IN [
            'CONTAINS_FILE',
            'CONTAINS_CLASS',
            'CONTAINS_FUNCTION',
            'HAS_METHOD'
        ]
        OR (
            r.repository_id = $repository_id
            AND r.ingestion_id = $ingestion_id
            AND r.status = 'resolved'
        )
    )

RETURN
    source_id,
    target_id,
    type(r) AS relationship_type,
    properties(r) AS properties
ORDER BY relationship_type, source_id, target_id
"""
FETCH_DECLARATIONS_QUERY = """
MATCH (n)
WHERE
    (n:Class OR n:Function)
    AND n.repository_id = $repository_id
    AND n.ingestion_id = $ingestion_id
    AND n.name = $symbol_name

MATCH (f:File)
WHERE
    f.id = n.file_id
    AND f.repository_id = $repository_id
    AND f.ingestion_id = $ingestion_id
    AND f.file_path = $file_path

RETURN
    properties(n) AS properties,
    labels(n) AS node_labels,
    f.file_path AS file_path

ORDER BY
    CASE WHEN n:Class THEN 0 ELSE 1 END,
    n.graph_id
"""

def _node_id(properties: dict[str, Any], labels: list[str]) -> str:
    if "File" in labels:
        return f"file:{properties['id']}"

    return str(properties["graph_id"])


def _node_type(labels: list[str]) -> str:
    for node_type, label in NODE_LABELS.items():
        if label in labels:
            return node_type

    raise ValueError(f"Unsupported graph node labels: {labels}")


def _build_node(
    properties: dict[str, Any],
    labels: list[str],
    file_path: str | None,
) -> dict[str, Any]:
    node_type = _node_type(labels)
    node_id = _node_id(properties, labels)

    if node_type == "file":
        label = properties.get("file_path") or properties.get("name") or node_id
    else:
        label = properties.get("name") or properties.get("qualified_name") or node_id

    # Do not send the entire persisted source structure to the frontend.
    data = {
        key: value
        for key, value in properties.items()
        if key != "structure_json"
    }

    data["file_path"] = file_path

    return {
        "id": node_id,
        "type": node_type,
        "label": label,
        "data": data,
    }


def _build_edge(record: dict[str, Any]) -> dict[str, Any]:
    relationship_type = record["relationship_type"]
    properties = record.get("properties") or {}

    identity = (
        properties.get("call_site_id")
        or properties.get("import_id")
        or properties.get("inheritance_id")
    )

    if identity:
        edge_id = f"{relationship_type}:{identity}"
    else:
        edge_id = (
            f"{relationship_type}:"
            f"{record['source_id']}:"
            f"{record['target_id']}"
        )

    return {
        "id": edge_id,
        "source": record["source_id"],
        "target": record["target_id"],
        "type": relationship_type,
        "label": relationship_type,
        "data": properties,
    }


async def _fetch_dependency_graph(
    tx: AsyncManagedTransaction,
    repository_id: int,
    ingestion_id: int,
    node_types: list[str],
    relationship_types: list[str],
    offset: int,
    limit: int,
) -> dict[str, Any]:
    node_labels = [
        NODE_LABELS[node_type]
        for node_type in node_types
    ]

    count_result = await tx.run(
        COUNT_NODES_QUERY,
        repository_id=repository_id,
        ingestion_id=ingestion_id,
        node_labels=node_labels,
    )

    count_record = await count_result.single()
    total_nodes = count_record["total"] if count_record else 0

    node_result = await tx.run(
        FETCH_NODES_QUERY,
        repository_id=repository_id,
        ingestion_id=ingestion_id,
        node_labels=node_labels,
        offset=offset,
        limit=limit,
    )

    node_records = await node_result.data()

    nodes = [
        _build_node(
            properties=record["properties"],
            labels=record["node_labels"],
            file_path=record.get("file_path"),
        )
        for record in node_records
    ]

    node_ids = [node["id"] for node in nodes]

    edges: list[dict[str, Any]] = []

    # Fetch only edges whose two endpoints are present on this page.
    if node_ids and relationship_types:
        edge_result = await tx.run(
            FETCH_EDGES_QUERY,
            repository_id=repository_id,
            ingestion_id=ingestion_id,
            node_ids=node_ids,
            relationship_types=relationship_types,
        )

        edge_records = await edge_result.data()
        edges = [
            _build_edge(record)
            for record in edge_records
        ]

    next_offset = offset + len(nodes)
    has_more = next_offset < total_nodes

    return {
        "repository_id": repository_id,
        "ingestion_id": ingestion_id,
        "nodes": nodes,
        "edges": edges,
        "total_nodes": total_nodes,
        "returned_nodes": len(nodes),
        "has_more": has_more,
        "next_offset": next_offset if has_more else None,
    }


async def get_dependency_graph(
    repository_id: int,
    ingestion_id: int,
    node_types: list[str] | None = None,
    relationship_types: list[str] | None = None,
    offset: int = 0,
    limit: int = 500,
) -> dict[str, Any]:
    selected_node_types = node_types or DEFAULT_NODE_TYPES
    selected_relationship_types = (
        relationship_types or DEFAULT_RELATIONSHIP_TYPES
    )

    invalid_nodes = set(selected_node_types) - set(NODE_LABELS)
    if invalid_nodes:
        raise ValueError(
            f"Unsupported node types: {sorted(invalid_nodes)}"
        )

    invalid_relationships = (
        set(selected_relationship_types) - ALLOWED_RELATIONSHIPS
    )
    if invalid_relationships:
        raise ValueError(
            f"Unsupported relationship types: "
            f"{sorted(invalid_relationships)}"
        )

    driver = get_neo4j_driver()

    async with driver.session() as session:
        return await session.execute_read(
            _fetch_dependency_graph,
            repository_id,
            ingestion_id,
            selected_node_types,
            selected_relationship_types,
            offset,
            limit,
        )

async def get_dependency_graph_declarations(
    repository_id: int,
    ingestion_id: int,
    file_path: str,
    symbol_name: str,
) -> dict[str, Any]:
    driver = get_neo4j_driver()

    async with driver.session() as session:
        result = await session.run(
            FETCH_DECLARATIONS_QUERY,
            repository_id=repository_id,
            ingestion_id=ingestion_id,
            file_path=file_path,
            symbol_name=symbol_name,
        )

        records = await result.data()

    declarations = [
        _build_node(
            properties=record["properties"],
            labels=record["node_labels"],
            file_path=record["file_path"],
        )
        for record in records
    ]

    return {
        "repository_id": repository_id,
        "ingestion_id": ingestion_id,
        "declarations": declarations,
    }


async def _fetch_dependency_graph_declarations(
    tx: AsyncManagedTransaction,
    repository_id: int,
    ingestion_id: int,
    file_path: str,
    symbol_name: str,
) -> dict[str, Any]:
    result = await tx.run(
        FETCH_DECLARATIONS_QUERY,
        repository_id=repository_id,
        ingestion_id=ingestion_id,
        file_path=file_path,
        symbol_name=symbol_name,
    )

    records = await result.data()

    declarations = [
        _build_node(
            properties=record["properties"],
            labels=record["node_labels"],
            file_path=record["file_path"],
        )
        for record in records
    ]

    return {
        "repository_id": repository_id,
        "ingestion_id": ingestion_id,
        "declarations": declarations,
    }


async def get_dependency_graph_declarations(
    repository_id: int,
    ingestion_id: int,
    file_path: str,
    symbol_name: str,
) -> dict[str, Any]:
    driver = get_neo4j_driver()

    async with driver.session() as session:
        return await session.execute_read(
            _fetch_dependency_graph_declarations,
            repository_id,
            ingestion_id,
            file_path,
            symbol_name,
        )