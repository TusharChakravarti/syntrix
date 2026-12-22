
import logging
from collections.abc import Mapping
from typing import Any

from neo4j import AsyncManagedTransaction

from app.core.neo4j import get_neo4j_driver

logger = logging.getLogger(__name__)

MAX_IMPACT_DEPTH = 3

IMPACT_QUERY = """

MATCH (target:Function {
    graph_id: $graph_id,
    repository_id: $repository_id,
    ingestion_id: $ingestion_id
})

OPTIONAL MATCH p =
    (caller:Function)-[:CALLS*1..3]->(target)

WHERE
    p IS NULL
    OR (
        all(
            n IN nodes(p)
            WHERE n:Function
              AND n.repository_id = $repository_id
              AND n.ingestion_id = $ingestion_id
        )
        AND all(
            r IN relationships(p)
            WHERE r.repository_id = $repository_id
              AND r.ingestion_id = $ingestion_id
              AND r.status = 'resolved'
        )
    )

RETURN
    properties(target) AS target,
    [n IN nodes(p) | properties(n)] AS path_nodes,
    [r IN relationships(p) | properties(r)] AS path_relationships

"""


def _properties(value: Any) -> dict[str, Any]:
    if value is None:
        return {}

    if isinstance(value, Mapping):
        return dict(value)

    try:
        return dict(value)
    except (TypeError, ValueError):
        return {}


async def _fetch_impact(
    tx: AsyncManagedTransaction,
    repository_id: int,
    ingestion_id: int,
    graph_id: str,
) -> dict[str, Any] | None:

    logger.info(
        "Impact lookup parameters: repository_id=%r ingestion_id=%r graph_id=%r",
        repository_id,
        ingestion_id,
        graph_id,
    )

    check = await tx.run(
        """
        MATCH (f:Function)
        WHERE f.graph_id = $graph_id
        RETURN
            f.graph_id AS graph_id,
            f.repository_id AS repository_id,
            f.ingestion_id AS ingestion_id,
            f.name AS name
        """,
        graph_id=graph_id,
    )

    check_records = await check.data()
    logger.info("Graph ID-only lookup: %s", check_records)

    result = await tx.run(
        IMPACT_QUERY,
        repository_id=repository_id,
        ingestion_id=ingestion_id,
        graph_id=graph_id,
    )

    records = await result.data()
    logger.info("Impact query returned %s records", len(records))

    if not records:
        return None

    target_properties = records[0].get("target")

    if not target_properties:
        return None

    direct_callers: dict[str, dict[str, Any]] = {}
    indirect_callers: dict[str, dict[str, Any]] = {}
    call_chains: list[dict[str, Any]] = []

    max_depth = 0
    target_file_path = ""

    for record in records:
        nodes = record.get("path_nodes") or []
        relationships = record.get("path_relationships") or []

        if not nodes or not relationships:
            continue

        depth = len(relationships)

        if len(nodes) != depth + 1:
            continue

        max_depth = max(max_depth, depth)

        functions = []

        for index, node in enumerate(nodes):
            if index == 0:
                file_path = relationships[0].get("source_file", "")
            else:
                file_path = relationships[index - 1].get("target_file", "")

            functions.append({
                "graph_id": node.get("graph_id", ""),
                "name": node.get("name", ""),
                "qualified_name": node.get("qualified_name", ""),
                "file_path": file_path,
                "start_line": node.get("start_line"),
                "end_line": node.get("end_line"),
            })

        call_sites = [
            {
                "call_site_id": relationship.get("call_site_id", ""),
                "caller_name": relationship.get("caller_name", ""),
                "function_name": relationship.get("function_name", ""),
                "source_file": relationship.get("source_file", ""),
                "target_file": relationship.get("target_file", ""),
                "line": relationship.get("line"),
                "call_type": relationship.get("call_type"),
                "expression": relationship.get("expression"),
            }
            for relationship in relationships
        ]

        target_file_path = (
            target_file_path
            or relationships[-1].get("target_file", "")
        )

        caller = functions[0]
        caller_id = caller["graph_id"]

        if not caller_id:
            continue

        if depth == 1:
            direct_callers[caller_id] = caller
        else:
            indirect_callers[caller_id] = caller

        call_chains.append({
            "depth": depth,
            "functions": functions,
            "call_sites": call_sites,
        })

    # A caller with a direct path is classified as direct,
    # even if another indirect path also exists.
    for caller_id in direct_callers:
        indirect_callers.pop(caller_id, None)

    target = {
        "graph_id": target_properties.get("graph_id", ""),
        "name": target_properties.get("name", ""),
        "qualified_name": target_properties.get("qualified_name", ""),
        "file_path": target_file_path,
        "start_line": target_properties.get("start_line"),
        "end_line": target_properties.get("end_line"),
    }

    return {
        "target": target,
        "summary": {
            "direct_callers": len(direct_callers),
            "indirect_callers": len(indirect_callers),
            "total_unique_callers": (
                len(direct_callers) + len(indirect_callers)
            ),
            "total_call_paths": len(call_chains),
            "max_depth": max_depth,
        },
        "direct_callers": list(direct_callers.values()),
        "indirect_callers": list(indirect_callers.values()),
        "call_chains": call_chains,
    }


async def analyze_function_impact(
    repository_id: int,
    ingestion_id: int,
    graph_id: str,
) -> dict[str, Any] | None:

    driver = get_neo4j_driver()

    async with driver.session() as session:
        return await session.execute_read(
            _fetch_impact,
            repository_id,
            ingestion_id,
            graph_id,
        )
