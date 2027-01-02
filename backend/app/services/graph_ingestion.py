from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from typing import Any

from neo4j import AsyncManagedTransaction
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.neo4j import get_neo4j_driver
from app.models.repository_ingestion import RepositoryIngestion

from app.services.dependency_resolver.file_index import (
    build_file_index,
    normalize_file_path,
)
from app.services.dependency_resolver.symbol_index import (
    build_symbol_index,
)
from app.services.dependency_resolver.import_resolver import (
    resolve_imports,
)
from app.services.dependency_resolver.call_resolver import (
    CALLABLE_KINDS,
    resolve_calls,
)

BATCH_SIZE = 500

logger = logging.getLogger(__name__)


def _isoformat(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _json_value(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return {}

    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []

def _get_value(obj: Any, key: str, default: Any = None) -> Any:
    """Read a field from either a dictionary or an ORM object."""
    if isinstance(obj, dict):
        return obj.get(key, default)

    return getattr(obj, key, default)

def _build_repository_properties(repository: Any) -> dict[str, Any]:
    return {
        "id": repository.id,
        "organization_id": repository.organization_id,
        "github_repo_id": repository.github_repo_id,
        "name": repository.name,
        "full_name": repository.full_name,
        "html_url": repository.html_url,
        "clone_url": repository.clone_url,
        "default_branch": repository.default_branch,
        "is_private": repository.is_private,
        "created_at": _isoformat(repository.created_at),
    }


def _build_ingestion_properties(ingestion: Any) -> dict[str, Any]:
    return {
        "id": ingestion.id,
        "repository_id": ingestion.repository_id,
        "status": ingestion.status,
        "branch_name": ingestion.branch_name,
        "commit_sha": ingestion.commit_sha,
        "started_at": _isoformat(ingestion.started_at),
        "completed_at": _isoformat(ingestion.completed_at),
        "created_at": _isoformat(ingestion.created_at),
        "total_files": ingestion.total_files,
        "processed_files": ingestion.processed_files,
        "failed_files": ingestion.failed_files,
        "error_message": ingestion.error_message,
    }


def _build_file_properties(
    repository_id: int,
    ingestion_id: int,
    file: Any,
) -> dict[str, Any]:
    return {
        "id": file.id,
        "repository_id": repository_id,
        "ingestion_id": ingestion_id,
        "file_path": file.file_path,
        "blob_sha": file.blob_sha,
        "language": file.language,
        "file_size": file.file_size,
        "structure_json": _json_value(file.structure),
        "created_at": _isoformat(file.created_at),
    }


def _build_class_properties(
    *,
    file_id: int,
    repository_id: int,
    ingestion_id: int,
    class_data: dict[str, Any],
    index: int,
) -> dict[str, Any]:
    name = class_data.get("name") or "unknown"
    qualified_name = class_data.get("qualified_name") or name
    start_byte = class_data.get("start_byte")

    # The file ID scopes declarations to their source file.
    # start_byte distinguishes declarations with the same qualified name.
    position = start_byte if start_byte is not None else index

    graph_id = (
        f"file:{file_id}:class:{qualified_name}:{position}"
    )

    return {
        "graph_id": graph_id,
        "file_id": file_id,
        "repository_id": repository_id,
        "ingestion_id": ingestion_id,
        "name": name,
        "qualified_name": qualified_name,
        "bases_json": _json_value(
            _as_list(class_data.get("bases"))
        ),
        "start_line": class_data.get("start_line"),
        "end_line": class_data.get("end_line"),
        "start_byte": start_byte,
        "end_byte": class_data.get("end_byte"),
        "metadata_json": _json_value(
            class_data.get("metadata") or {}
        ),
    }


def _build_function_properties(
    *,
    file_id: int,
    repository_id: int,
    ingestion_id: int,
    function_data: dict[str, Any],
    index: int,
    owner_class: str | None = None,
) -> dict[str, Any]:
    name = function_data.get("name") or "unknown"
    qualified_name = function_data.get("qualified_name") or name
    function_type = function_data.get("type") or "function"
    start_byte = function_data.get("start_byte")

    position = start_byte if start_byte is not None else index

    # Methods and top-level functions get distinct graph IDs.
    owner_key = owner_class or "module"

    graph_id = (
        f"file:{file_id}:function:{owner_key}:"
        f"{qualified_name}:{position}"
    )

    return {
        "graph_id": graph_id,
        "file_id": file_id,
        "repository_id": repository_id,
        "ingestion_id": ingestion_id,
        "name": name,
        "qualified_name": qualified_name,
        "function_type": function_type,
        "owner_class": owner_class,
        "is_async": bool(function_data.get("is_async", False)),
        "parameters_json": _json_value(
            _as_list(function_data.get("parameters"))
        ),
        "decorators_json": _json_value(
            _as_list(function_data.get("decorators"))
        ),
        "start_line": function_data.get("start_line"),
        "end_line": function_data.get("end_line"),
        "start_byte": start_byte,
        "end_byte": function_data.get("end_byte"),
        "metadata_json": _json_value(
            function_data.get("metadata") or {}
        ),
    }


def _build_file_graph_payload(
    *,
    repository_id: int,
    ingestion_id: int,
    file: Any,
) -> dict[str, Any]:
    structure = _as_dict(file.structure)

    file_properties = _build_file_properties(
        repository_id,
        ingestion_id,
        file,
    )

    class_rows: list[dict[str, Any]] = []
    method_rows: list[dict[str, Any]] = []

    for class_index, class_data in enumerate(
        _as_list(structure.get("classes"))
    ):
        if not isinstance(class_data, dict):
            continue

        class_properties = _build_class_properties(
            file_id=file.id,
            repository_id=repository_id,
            ingestion_id=ingestion_id,
            class_data=class_data,
            index=class_index,
        )

        methods: list[dict[str, Any]] = []

        for method_index, method_data in enumerate(
            _as_list(class_data.get("methods"))
        ):
            if not isinstance(method_data, dict):
                continue

            method_properties = _build_function_properties(
                file_id=file.id,
                repository_id=repository_id,
                ingestion_id=ingestion_id,
                function_data=method_data,
                index=method_index,
                owner_class=class_properties["graph_id"],
            )

            methods.append(method_properties)
            method_rows.append(method_properties)

        class_rows.append({
            "graph_id": class_properties["graph_id"],
            "properties": class_properties,
            "methods": methods,
        })

    function_rows: list[dict[str, Any]] = []

    for function_index, function_data in enumerate(
        _as_list(structure.get("functions"))
    ):
        if not isinstance(function_data, dict):
            continue

        function_properties = _build_function_properties(
            file_id=file.id,
            repository_id=repository_id,
            ingestion_id=ingestion_id,
            function_data=function_data,
            index=function_index,
        )

        function_rows.append(function_properties)

    return {
        "id": file.id,
        "properties": file_properties,
        "classes": class_rows,
        "functions": function_rows,
        "methods": method_rows,
    }


async def _delete_old_declarations(
    tx: AsyncManagedTransaction,
    file_id: int,
) -> None:
    """
    Remove declarations previously attached to this file.

    This prevents stale Class and Function nodes when a file's
    structure changes between synchronizations.
    """
    await tx.run(
        """
        MATCH (f:File {id: $file_id})

        OPTIONAL MATCH (f)-[:CONTAINS_CLASS]->(c:Class)
        OPTIONAL MATCH (c)-[:HAS_METHOD]->(m:Function)
        OPTIONAL MATCH (f)-[:CONTAINS_FUNCTION]->(fn:Function)

        WITH
            collect(DISTINCT c) +
            collect(DISTINCT m) +
            collect(DISTINCT fn) AS old_nodes

        UNWIND old_nodes AS node
        WITH DISTINCT node
        WHERE node IS NOT NULL

        DETACH DELETE node
        """,
        file_id=file_id,
    )


async def _write_class_nodes(
    tx: AsyncManagedTransaction,
    file_id: int,
    classes: list[dict[str, Any]],
) -> None:
    if not classes:
        return

    await tx.run(
        """
        MATCH (f:File {id: $file_id})

        UNWIND $classes AS row

        MERGE (c:Class {graph_id: row.graph_id})
        SET c += row.properties

        MERGE (f)-[:CONTAINS_CLASS]->(c)
        """,
        file_id=file_id,
        classes=classes,
    )


async def _write_top_level_functions(
    tx: AsyncManagedTransaction,
    file_id: int,
    functions: list[dict[str, Any]],
) -> None:
    if not functions:
        return

    await tx.run(
        """
        MATCH (f:File {id: $file_id})

        UNWIND $functions AS row

        MERGE (fn:Function {graph_id: row.graph_id})
        SET fn += row

        MERGE (f)-[:CONTAINS_FUNCTION]->(fn)
        """,
        file_id=file_id,
        functions=functions,
    )


async def _write_methods(
    tx: AsyncManagedTransaction,
    methods: list[dict[str, Any]],
) -> None:
    if not methods:
        return

    await tx.run(
        """
        UNWIND $methods AS row

        MATCH (c:Class {graph_id: row.owner_class})

        MERGE (fn:Function {graph_id: row.graph_id})
        SET fn += row

        MERGE (c)-[:HAS_METHOD]->(fn)
        """,
        methods=methods,
    )


async def _write_graph(
    tx: AsyncManagedTransaction,
    repository: dict[str, Any],
    ingestion: dict[str, Any],
    file_batches: list[list[dict[str, Any]]],
) -> None:
    # Repository and ingestion nodes.
    await tx.run(
        """
        MERGE (r:Repository {id: $id})
        SET r += $properties

        MERGE (i:Ingestion {id: $ingestion_id})
        SET i += $ingestion_properties

        MERGE (r)-[:HAS_INGESTION]->(i)
        """,
        id=repository["id"],
        properties=repository,
        ingestion_id=ingestion["id"],
        ingestion_properties=ingestion,
    )

    for batch in file_batches:
        # Create or update File nodes first.
        file_rows = [
            {
                "id": row["id"],
                "properties": row["properties"],
            }
            for row in batch
        ]

        await tx.run(
            """
            MATCH (i:Ingestion {id: $ingestion_id})

            UNWIND $files AS row

            MERGE (f:File {id: row.id})
            SET f += row.properties

            MERGE (i)-[:CONTAINS_FILE]->(f)
            """,
            ingestion_id=ingestion["id"],
            files=file_rows,
        )

        # Rebuild declarations for each file.
        for file_row in batch:
            file_id = file_row["id"]

            await _delete_old_declarations(tx, file_id)

            await _write_class_nodes(
                tx,
                file_id,
                [
                    {
                        "graph_id": class_row["graph_id"],
                        "properties": class_row["properties"],
                    }
                    for class_row in file_row["classes"]
                ],
            )

            await _write_top_level_functions(
                tx,
                file_id,
                file_row["functions"],
            )

            # Methods are separate Function nodes connected to their
            # owning Class through HAS_METHOD.
            methods = [
                method
                for class_row in file_row["classes"]
                for method in class_row["methods"]
            ]

            await _write_methods(tx, methods)

def _symbol_value(symbol: Any, key: str, default: Any = None) -> Any:
    if isinstance(symbol, dict):
        return symbol.get(key, default)
    return getattr(symbol, key, default)


def _build_persisted_function_lookup(
    files: list[Any],
) -> dict[tuple[str, str, int | None, str | None], list[str]]:
    """
    Build a lookup from resolver symbols to the Function graph IDs
    already generated by the existing graph ingestion logic.

    Only top-level functions and direct class methods are included,
    because those are the declarations currently persisted in Neo4j.
    """
    lookup: dict[
        tuple[str, str, int | None, str | None],
        list[str],
    ] = {}

    def add(
        file_path: str,
        qualified_name: str,
        start_byte: int | None,
        parent_qualified_name: str | None,
        graph_id: str,
    ) -> None:
        key = (
            file_path,
            qualified_name,
            start_byte,
            parent_qualified_name,
        )
        lookup.setdefault(key, []).append(graph_id)

    for file in files:
        file_id = _get_value(file, "id")
        raw_path = _get_value(file, "file_path")

        if file_id is None or not raw_path:
            continue

        file_path = normalize_file_path(str(raw_path))
        structure = _as_dict(_get_value(file, "structure", {}))

        # Top-level functions.
        functions = _as_list(structure.get("functions"))

        for index, raw_function in enumerate(functions):
            function = _as_dict(raw_function)

            name = function.get("name")
            qualified_name = (
                function.get("qualified_name") or name
            )

            if not qualified_name:
                continue

            start_byte = function.get("start_byte")
            position = (
                start_byte
                if start_byte is not None
                else index
            )

            graph_id = (
                f"file:{file_id}:function:module:"
                f"{qualified_name}:{position}"
            )

            add(
                file_path=file_path,
                qualified_name=str(qualified_name),
                start_byte=start_byte,
                parent_qualified_name=None,
                graph_id=graph_id,
            )

        # Direct class methods.
        classes = _as_list(structure.get("classes"))

        for class_index, raw_class in enumerate(classes):
            class_data = _as_dict(raw_class)

            class_name = class_data.get("name")
            class_qualified_name = (
                class_data.get("qualified_name") or class_name
            )

            if not class_qualified_name:
                continue

            class_start_byte = class_data.get("start_byte")
            class_position = (
                class_start_byte
                if class_start_byte is not None
                else class_index
            )

            class_graph_id = (
                f"file:{file_id}:class:"
                f"{class_qualified_name}:{class_position}"
            )

            methods = _as_list(class_data.get("methods"))

            for method_index, raw_method in enumerate(methods):
                method = _as_dict(raw_method)

                method_name = method.get("name")
                method_qualified_name = (
                    method.get("qualified_name") or method_name
                )

                if not method_qualified_name:
                    continue

                method_start_byte = method.get("start_byte")
                method_position = (
                            method_start_byte
                            if method_start_byte is not None
                            else method_index
                        )

                method_graph_id = (
                    f"file:{file_id}:function:"
                    f"{class_graph_id}:"
                    f"{method_qualified_name}:{method_position}"
                )

                add(
                    file_path=file_path,
                    qualified_name=str(method_qualified_name),
                    start_byte=method_start_byte,
                    parent_qualified_name=str(class_qualified_name),
                    graph_id=method_graph_id,
                )

    return lookup



def _build_persisted_class_lookup(
    files: list[Any],
) -> dict[tuple[str, str, int | None, str | None], list[str]]:
    """
    Build an exact lookup for Class nodes persisted in Neo4j.

    Only direct classes are included because those are the classes
    currently persisted by _build_file_graph_payload().
    """
    lookup: dict[
        tuple[str, str, int | None, str | None],
        list[str],
    ] = {}

    for file in files:
        file_id = _get_value(file, "id")
        raw_path = _get_value(file, "file_path")

        if file_id is None or not raw_path:
            continue

        file_path = normalize_file_path(str(raw_path))
        structure = _as_dict(_get_value(file, "structure", {}))

        for index, raw_class in enumerate(
            _as_list(structure.get("classes"))
        ):
            class_data = _as_dict(raw_class)

            name = class_data.get("name")
            qualified_name = class_data.get("qualified_name") or name

            if not qualified_name:
                continue

            start_byte = class_data.get("start_byte")
            position = (
                start_byte
                if start_byte is not None
                else index
            )

            graph_id = (
                f"file:{file_id}:class:"
                f"{qualified_name}:{position}"
            )

            key = (
                file_path,
                str(qualified_name),
                start_byte,
                None,
            )

            lookup.setdefault(key, []).append(graph_id)

    return lookup


def _find_class_graph_id(
    symbol: Any,
    lookup: dict[
        tuple[str, str, int | None, str | None],
        list[str],
    ],
) -> str | None:
    """Resolve a class symbol to its exact persisted Neo4j graph ID."""
    if symbol is None:
        return None

    if _symbol_value(symbol, "kind") != "class":
        return None

    raw_path = _symbol_value(symbol, "file_path")
    qualified_name = _symbol_value(symbol, "qualified_name")
    start_byte = _symbol_value(symbol, "start_byte")
    parent_qualified_name = _symbol_value(
        symbol,
        "parent_qualified_name",
    )

    if not raw_path or not qualified_name:
        return None

    key = (
        normalize_file_path(str(raw_path)),
        str(qualified_name),
        start_byte,
        parent_qualified_name,
    )

    matches = lookup.get(key, [])

    # Do not guess when declarations are duplicated or ambiguous.
    if len(matches) != 1:
        return None

    return matches[0]


def _find_function_graph_id(
    symbol: Any,
    lookup: dict[tuple[str, str, int | None, str | None], list[str]],
) -> str | None:
    """
    Resolve an IndexedSymbol to a persisted Function graph ID.

    Exact source-position matches are preferred. A line-based fallback
    is intentionally not used here: choosing the wrong overload or
    duplicate declaration would create a false dependency edge.
    """
    if symbol is None:
        return None

    kind = _symbol_value(symbol, "kind")
    if kind not in CALLABLE_KINDS:
        return None

    raw_path = _symbol_value(symbol, "file_path")
    qualified_name = _symbol_value(symbol, "qualified_name")
    start_byte = _symbol_value(symbol, "start_byte")
    parent_qualified_name = _symbol_value(
        symbol,
        "parent_qualified_name",
    )

    if not raw_path or not qualified_name:
        return None

    file_path = normalize_file_path(str(raw_path))

    key = (
        file_path,
        str(qualified_name),
        start_byte,
        parent_qualified_name,
    )

    matches = lookup.get(key, [])

    # Never guess if more than one declaration matches.
    if len(matches) != 1:
        return None

    return matches[0]



def _build_call_relationship_rows(
    *,
    ingestion_id: int,
    repository_id: int,
    call_index: Any,
    function_lookup: dict[
        tuple[str, str, int | None, str | None],
        list[str],
    ],
    class_lookup: dict[
        tuple[str, str, int | None, str | None],
        list[str],
    ],
    file_id_by_path: dict[str, int],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    rows: list[dict[str, Any]] = []

    stats = {
        "resolved_calls": call_index.resolved_count,
        "non_resolved_calls": (
            call_index.unresolved_count
            + call_index.ambiguous_count
            + call_index.external_count
        ),
        "missing_call_endpoints": 0,
        "missing_callers": 0,
        "missing_targets": 0,
        "missing_source_files": 0,
        "function_targets": 0,
        "class_targets": 0,
    }

    for resolution in call_index.resolutions:
        if resolution.status != "resolved":
            continue

        caller_graph_id = _find_function_graph_id(
            resolution.caller_symbol,
            function_lookup,
        )

        target_graph_id = _find_function_graph_id(
            resolution.target_symbol,
            function_lookup,
        )

        target_node_label = "Function"

        # Class targets are accepted only for confirmed constructor calls.
        if (
            target_graph_id is None
            and resolution.call_type == "constructor"
        ):
            target_graph_id = _find_class_graph_id(
                resolution.target_symbol,
                class_lookup,
            )

            if target_graph_id is not None:
                target_node_label = "Class"

        source_path = normalize_file_path(resolution.source_file)
        source_file_id = file_id_by_path.get(source_path)

        missing = False

        if caller_graph_id is None:
            stats["missing_callers"] += 1
            missing = True
            print(
    "\nMISSING CALLER:",
    {
        "caller_symbol": resolution.caller_symbol,
        "source_file": resolution.source_file,
        "target_symbol": resolution.target_symbol,
        "line": resolution.line,
    },
    flush=True,
)

        if target_graph_id is None:
            stats["missing_targets"] += 1
            missing = True

        if source_file_id is None:
            stats["missing_source_files"] += 1
            missing = True

        if missing:
                stats["missing_call_endpoints"] += 1

                logger.warning(
    "Skipping CALLS relationship: "
    "caller_graph_id=%s, "
    "target_graph_id=%s, "
    "source_file_id=%s, "
    "source_path=%s, "
    "target_symbol=%s, "
    "call_type=%s, "
    "line=%s, "
    "caller_symbol=%s, "
    "caller_file=%s, "
    "caller_name=%s",
    caller_graph_id,
    target_graph_id,
    source_file_id,
    source_path,
    resolution.target_symbol,
    resolution.call_type,
    resolution.line,
    resolution.caller_symbol,
    resolution.source_file,
    getattr(resolution, "caller_name", None),
)


                continue

        if target_node_label == "Class":
            stats["class_targets"] += 1
        else:
            stats["function_targets"] += 1

        identity = {
            "ingestion_id": ingestion_id,
            "source_file_id": source_file_id,
            "start_byte": resolution.start_byte,
            "end_byte": resolution.end_byte,
            "line": resolution.line,
            "caller_graph_id": caller_graph_id,
            "target_graph_id": target_graph_id,
            "expression": resolution.expression,
        }

        call_site_id = hashlib.sha256(
            json.dumps(
                identity,
                sort_keys=True,
                default=str,
            ).encode("utf-8")
        ).hexdigest()

        rows.append({
            "caller_graph_id": caller_graph_id,
            "target_graph_id": target_graph_id,
            "target_node_label": target_node_label,
            "call_site_id": call_site_id,
            "properties": {
                "call_site_id": call_site_id,
                "ingestion_id": ingestion_id,
                "repository_id": repository_id,
                "source_file_id": source_file_id,
                "source_file": source_path,
                "target_file": (
                    normalize_file_path(resolution.target_file)
                    if resolution.target_file
                    else None
                ),
                "caller_name": resolution.caller_name,
                "function_name": resolution.function_name,
                "line": resolution.line,
                "start_byte": resolution.start_byte,
                "end_byte": resolution.end_byte,
                "object_name": resolution.object_name,
                "call_type": resolution.call_type,
                "expression": resolution.expression,
                "target_node_label": target_node_label,
                "status": "resolved",
            },
        })

    return rows, stats


def _python_module_file(
    source_path: str,
    import_data: dict[str, Any],
    file_paths: set[str],
) -> tuple[str | None, str]:
    """Resolve a Python import to an actual file in this ingestion."""
    module = str(
        import_data.get("module")
        or import_data.get("name")
        or ""
    ).strip()

    if not module:
        return None, "missing_module"

    is_relative = bool(import_data.get("is_relative"))
    candidates: list[str] = []

    def add_module_candidates(module_path: str) -> None:
        module_path = normalize_file_path(module_path)

        for candidate in (
            module_path + ".py",
            f"{module_path}/__init__.py",
        ):
            if candidate not in candidates:
                candidates.append(candidate)

    if is_relative:
        # Python relative imports use the current package as their base.
        source_dir = source_path.rsplit("/", 1)[0] if "/" in source_path else ""

        if source_path.endswith("/__init__.py"):
            package_dir = source_dir
        else:
            package_dir = source_dir

        relative_module = module.lstrip(".")
        level = len(module) - len(relative_module)

        # One dot means current package; two dots mean its parent.
        for _ in range(max(level - 1, 0)):
            package_dir = (
                package_dir.rsplit("/", 1)[0]
                if "/" in package_dir
                else ""
            )

        module_path = "/".join(
            part for part in (package_dir, relative_module.replace(".", "/"))
            if part
        )

        add_module_candidates(module_path)

    else:
        module_path = module.replace(".", "/")
        add_module_candidates(module_path)

        # `from package import submodule` can refer to a child module.
        for entry in _as_list(import_data.get("imports")):
            entry_data = _as_dict(entry)
            imported_name = entry_data.get("name")

            if not imported_name:
                continue

            child_path = f"{module_path}/{imported_name}"
            add_module_candidates(child_path)

    matches = [path for path in candidates if path in file_paths]

    if len(matches) == 1:
        return matches[0], "resolved"

    if len(matches) > 1:
        return None, "ambiguous"

    if is_relative:
        return None, "unresolved"

    # If the first module component exists in the repository, this is
    # probably an internal import that could not be resolved.
    root_modules = {
        path.split("/", 1)[0].removesuffix(".py")
        for path in file_paths
    }

    first_component = module.split(".", 1)[0]

    if first_component in root_modules:
        return None, "unresolved"

    return None, "external"


def _build_import_relationship_rows(
    *,
    ingestion_id: int,
    repository_id: int,
    files: list[Any],
    import_index: Any,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Build confirmed file-level IMPORTS relationships."""
    file_id_by_path = {
        normalize_file_path(str(_get_value(file, "file_path"))):
        _get_value(file, "id")
        for file in files
    }

    language_by_path = {
        normalize_file_path(str(_get_value(file, "file_path"))):
        str(_get_value(file, "language") or "").lower()
        for file in files
    }


    file_paths = set(file_id_by_path)
    relationships: dict[str, dict[str, Any]] = {}

    stats = {
        "total_imports": 0,
        "resolved_imports": 0,
        "unresolved_imports": 0,
        "ambiguous_imports": 0,
        "external_imports": 0,
        "missing_import_endpoints": 0,
    }

    # Existing JS/TS resolver results.
    for resolution in import_index.resolutions:
        stats["total_imports"] += 1

        status = resolution.status

        if status == "resolved":
            stats["resolved_imports"] += 1
        elif status == "ambiguous":
            stats["ambiguous_imports"] += 1
            continue
        elif status == "external":
            stats["external_imports"] += 1
            continue
        else:
            stats["unresolved_imports"] += 1
            continue

        source_path = normalize_file_path(resolution.source_file)
        target_path = (
            normalize_file_path(resolution.module_file)
            if resolution.module_file
            else None
        )

        source_id = file_id_by_path.get(source_path)
        target_id = file_id_by_path.get(target_path) if target_path else None

        if source_id is None or target_id is None:
            stats["missing_import_endpoints"] += 1
            continue

        identity = {
            "ingestion_id": ingestion_id,
            "source_file_id": source_id,
            "target_file_id": target_id,
            "start_line": resolution.start_line,
            "module_specifier": resolution.module_specifier,
        }

        import_id = hashlib.sha256(
            json.dumps(identity, sort_keys=True).encode("utf-8")
        ).hexdigest()

        relationships[import_id] = {
            "source_file_id": source_id,
            "target_file_id": target_id,
            "import_id": import_id,
            "properties": {
                **identity,
                "import_id": import_id,
                "repository_id": repository_id,
                "source_file": source_path,
                "target_file": target_path,
                "module_specifier": resolution.module_specifier,
                "imported_name": resolution.imported_name,
                "local_name": resolution.local_name,
                "start_line": resolution.start_line,
                "end_line": resolution.end_line,
                "status": "resolved",
                "language": language_by_path.get(source_path) or "unknown",
            },
        }

    # Python imports: the current import resolver intentionally does
    # not process Python, so resolve their module files here.
    for file in files:
        source_path = normalize_file_path(str(file.file_path))
        structure = _as_dict(file.structure)

        if str(file.language or "").lower() not in {"python", "py"}:
            continue

        for raw_import in _as_list(structure.get("imports")):
            import_data = _as_dict(raw_import)

            if not import_data:
                continue

            stats["total_imports"] += 1

            target_path, status = _python_module_file(
                source_path,
                import_data,
                file_paths,
            )

            if status == "external":
                stats["external_imports"] += 1
                continue

            if status == "ambiguous":
                stats["ambiguous_imports"] += 1
                continue

            if status != "resolved" or target_path is None:
                stats["unresolved_imports"] += 1
                continue

            stats["resolved_imports"] += 1

            source_id = file_id_by_path.get(source_path)
            target_id = file_id_by_path.get(target_path)

            if source_id is None or target_id is None:
                stats["missing_import_endpoints"] += 1
                continue

            module_specifier = (
                import_data.get("module")
                or import_data.get("name")
                or ""
            )

            identity = {
                "ingestion_id": ingestion_id,
                "source_file_id": source_id,
                "target_file_id": target_id,
                "start_line": import_data.get("start_line"),
                "module_specifier": module_specifier,
            }

            import_id = hashlib.sha256(
                json.dumps(identity, sort_keys=True).encode("utf-8")
            ).hexdigest()

            relationships[import_id] = {
                "source_file_id": source_id,
                "target_file_id": target_id,
                "import_id": import_id,
                "properties": {
                    **identity,
                    "import_id": import_id,
                    "repository_id": repository_id,
                    "source_file": source_path,
                    "target_file": target_path,
                    "module_specifier": module_specifier,
                    "imported_names": [
                        _as_dict(item).get("name")
                        for item in _as_list(import_data.get("imports"))
                        if _as_dict(item).get("name")
                    ],
                    "start_line": import_data.get("start_line"),
                    "end_line": import_data.get("end_line"),
                    "is_relative": bool(import_data.get("is_relative")),
                    "is_type_only": bool(import_data.get("is_type_only")),
                    "status": "resolved",
                    "language": "python",
                },
            }

    return list(relationships.values()), stats


def _build_class_graph_lookup(
    files: list[Any],
) -> tuple[
    dict[tuple[str, str], list[str]],
    dict[str, dict[str, Any]],
]:
    """Map persisted classes to their Neo4j graph IDs."""
    by_file_and_name: dict[tuple[str, str], list[str]] = {}
    by_graph_id: dict[str, dict[str, Any]] = {}

    for file in files:
        file_id = file.id
        file_path = normalize_file_path(file.file_path)
        structure = _as_dict(file.structure)

        for index, raw_class in enumerate(
            _as_list(structure.get("classes"))
        ):
            class_data = _as_dict(raw_class)

            name = class_data.get("name")
            qualified_name = class_data.get("qualified_name") or name

            if not name or not qualified_name:
                continue

            start_byte = class_data.get("start_byte")
            position = start_byte if start_byte is not None else index

            graph_id = (
                f"file:{file_id}:class:{qualified_name}:{position}"
            )

            class_record = {
                "graph_id": graph_id,
                "file_id": file_id,
                "file_path": file_path,
                "name": str(name),
                "qualified_name": str(qualified_name),
                "bases": _as_list(class_data.get("bases")),
                "start_line": class_data.get("start_line"),
                "imports": _as_list(structure.get("imports")),
                "language": str(file.language or "").lower(),
            }

            by_file_and_name.setdefault(
                (file_path, str(name)), []
            ).append(graph_id)

            by_file_and_name.setdefault(
                (file_path, str(qualified_name)), []
            ).append(graph_id)

            by_graph_id[graph_id] = class_record

    return by_file_and_name, by_graph_id

def _normalize_inheritance_base_name(base_name: str) -> str:
    """
    Remove generic type arguments from an inheritance declaration.

    Examples:
        JpaRepository<Owner, Integer> -> JpaRepository
        BaseRepository<Owner, List<Pet>> -> BaseRepository
        com.example.Base<Owner> -> com.example.Base

    The original declaration is preserved separately.
    """
    value = base_name.strip()

    result: list[str] = []
    generic_depth = 0

    for char in value:
        if char == "<":
            generic_depth += 1
            continue

        if char == ">":
            generic_depth = max(0, generic_depth - 1)
            continue

        if generic_depth == 0:
            result.append(char)

    return "".join(result).strip()

def _build_inheritance_relationship_rows(
    *,
    ingestion_id: int,
    repository_id: int,
    files: list[Any],
    import_index: Any,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Resolve and build confirmed local INHERITS relationships."""
    class_lookup, classes = _build_class_graph_lookup(files)

    file_imports: dict[str, list[Any]] = {}

    for resolution in import_index.resolutions:
        file_imports.setdefault(
            normalize_file_path(resolution.source_file), []
        ).append(resolution)

    # Preserve the existing Python import handling.
    file_paths = {
        normalize_file_path(file.file_path)
        for file in files
    }

    for file in files:
        source_path = normalize_file_path(file.file_path)
        structure = _as_dict(file.structure)

        if str(file.language or "").lower() not in {"python", "py"}:
            continue

        for raw_import in _as_list(structure.get("imports")):
            import_data = _as_dict(raw_import)

            module_file, status = _python_module_file(
                source_path,
                import_data,
                file_paths,
            )

            if status != "resolved" or not module_file:
                continue

            for raw_entry in _as_list(import_data.get("imports")):
                entry = _as_dict(raw_entry)
                imported_name = entry.get("name")

                if not imported_name:
                    continue

                local_name = entry.get("alias") or imported_name

                file_imports.setdefault(source_path, []).append({
                    "status": "resolved",
                    "module_file": module_file,
                    "target_file": module_file,
                    "imported_name": imported_name,
                    "local_name": local_name,
                })

    rows: list[dict[str, Any]] = []
    seen: set[str] = set()

    stats = {
        "total_inheritance_candidates": 0,
        "resolved_inheritances": 0,
        "unresolved_inheritances": 0,
        "ambiguous_inheritances": 0,
        "external_inheritances": 0,
        "missing_inheritance_endpoints": 0,
    }

    for source_graph_id, class_record in classes.items():
        source_path = normalize_file_path(class_record["file_path"])

        for original_base_name in class_record["bases"]:
            stats["total_inheritance_candidates"] += 1

            if (
                not isinstance(original_base_name, str)
                or not original_base_name.strip()
            ):
                stats["unresolved_inheritances"] += 1
                continue

            # Keep the original expression for relationship metadata,
            # but use its raw type name for symbol resolution.
            original_base_name = original_base_name.strip()
            base_name = _normalize_inheritance_base_name(
                original_base_name
            )

            if not base_name:
                stats["unresolved_inheritances"] += 1
                continue

            target_matches: list[str] = []

            # 1. Same-file declarations.
            target_matches.extend(
                class_lookup.get((source_path, base_name), [])
            )

            # 2. Imported class bindings, including aliases.
            matching_bindings = [
                binding
                for binding in file_imports.get(source_path, [])
                if (
                    _get_value(binding, "local_name") == base_name
                    or _get_value(binding, "imported_name") == base_name
                )
            ]
            has_external_binding = any(
                _get_value(binding, "status") == "external"
                for binding in matching_bindings
            )

            resolved_bindings = [
                binding
                for binding in matching_bindings
                if _get_value(binding, "status") == "resolved"
            ]

            if not target_matches:
                for binding in resolved_bindings:
                    target_file = (
                        _get_value(binding, "target_file")
                        or _get_value(binding, "module_file")
                    )

                    imported_name = (
                        _get_value(binding, "imported_name")
                        or base_name
                    )

                    if not target_file:
                        continue

                    target_matches.extend(
                        class_lookup.get(
                            (
                                normalize_file_path(target_file),
                                imported_name,
                            ),
                            [],
                        )
                    )

            # 3. Globally unique qualified/simple class name.
            if not target_matches and not has_external_binding:
                target_matches = [
                    graph_id
                    for graph_id, candidate in classes.items()
                    if (
                        candidate["name"] == base_name
                        or candidate["qualified_name"] == base_name
                    )
                ]

            target_matches = list(dict.fromkeys(target_matches))

            if len(target_matches) > 1:
                stats["ambiguous_inheritances"] += 1
                continue

            if not target_matches:
                # An explicit external import is evidence that this base
                # belongs to a dependency/framework, not a missing local
                # class. Do not create a synthetic Neo4j node.
                has_external_binding = any(
                    _get_value(binding, "status") == "external"
                    for binding in matching_bindings
                )

                has_ambiguous_binding = any(
                    _get_value(binding, "status") == "ambiguous"
                    for binding in matching_bindings
                )

                if has_external_binding:
                    stats["external_inheritances"] += 1
                elif has_ambiguous_binding:
                    stats["ambiguous_inheritances"] += 1
                else:
                    stats["unresolved_inheritances"] += 1

                continue

            target_graph_id = target_matches[0]

            if target_graph_id == source_graph_id:
                stats["unresolved_inheritances"] += 1
                continue

            identity = {
                "ingestion_id": ingestion_id,
                "source_graph_id": source_graph_id,
                "target_graph_id": target_graph_id,
                "base_name": original_base_name,
            }

            inheritance_id = hashlib.sha256(
                json.dumps(identity, sort_keys=True).encode("utf-8")
            ).hexdigest()

            if inheritance_id in seen:
                continue

            seen.add(inheritance_id)

            rows.append({
                "source_graph_id": source_graph_id,
                "target_graph_id": target_graph_id,
                "inheritance_id": inheritance_id,
                "properties": {
                    **identity,
                    "inheritance_id": inheritance_id,
                    "repository_id": repository_id,
                    "source_file": source_path,
                    "target_file": classes[target_graph_id]["file_path"],
                    "start_line": class_record["start_line"],
                    "status": "resolved",
                },
            })

            stats["resolved_inheritances"] += 1

    return rows, stats




async def _sync_import_relationships(
    tx: AsyncManagedTransaction,
    ingestion_id: int,
    batches: list[list[dict[str, Any]]],
) -> int:
    await tx.run(
        """
        MATCH ()-[r:IMPORTS]->()
        WHERE r.ingestion_id = $ingestion_id
        DELETE r
        """,
        ingestion_id=ingestion_id,
    )

    created = 0

    for batch in batches:
        result = await tx.run(
            """
            UNWIND $rows AS row
            MATCH (source:File {id: row.source_file_id})
            MATCH (target:File {id: row.target_file_id})
            MERGE (source)-[r:IMPORTS {
                import_id: row.import_id
            }]->(target)
            SET r += row.properties
            RETURN count(r) AS created
            """,
            rows=batch,
        )
        record = await result.single()
        if record:
            created += record["created"]

    return created


async def _sync_inheritance_relationships(
    tx: AsyncManagedTransaction,
    ingestion_id: int,
    batches: list[list[dict[str, Any]]],
) -> int:
    await tx.run(
        """
        MATCH ()-[r:INHERITS]->()
        WHERE r.ingestion_id = $ingestion_id
        DELETE r
        """,
        ingestion_id=ingestion_id,
    )

    created = 0

    for batch in batches:
        result = await tx.run(
            """
            UNWIND $rows AS row
            MATCH (source:Class {graph_id: row.source_graph_id})
            MATCH (target:Class {graph_id: row.target_graph_id})
            MERGE (source)-[r:INHERITS {
                inheritance_id: row.inheritance_id
            }]->(target)
            SET r += row.properties
            RETURN count(r) AS created
            """,
            rows=batch,
        )
        record = await result.single()
        if record:
            created += record["created"]

    return created




async def _sync_call_relationships(
    tx: AsyncManagedTransaction,
    ingestion_id: int,
    call_batches: list[list[dict[str, Any]]],
) -> int:
    """
    Replace CALLS relationships belonging to this ingestion.

    Deletion and recreation happen in the same Neo4j transaction.
    """
    await tx.run(
        """
        MATCH ()-[r:CALLS]->()
        WHERE r.ingestion_id = $ingestion_id
        DELETE r
        """,
        ingestion_id=ingestion_id,
    )

    created_count = 0

    for batch in call_batches:
        if not batch:
            continue

        result = await tx.run(
            """
            UNWIND $rows AS row

            MATCH (caller:Function {graph_id: row.caller_graph_id})
            MATCH (target {graph_id: row.target_graph_id})
            WHERE target:Function OR target:Class

          

            MERGE (caller)-[r:CALLS {
                call_site_id: row.call_site_id
            }]->(target)

            SET r += row.properties

            RETURN count(r) AS created
            """,
            rows=batch,
        )

        record = await result.single()
        if record:
            created_count += record["created"]

    return created_count



async def sync_ingestion_to_neo4j(
    db: AsyncSession,
    ingestion_id: int,
) -> dict[str, int]:
    result = await db.execute(
        select(RepositoryIngestion)
        .where(RepositoryIngestion.id == ingestion_id)
        .options(
            selectinload(RepositoryIngestion.repository),
            selectinload(RepositoryIngestion.files),
        )
    )

    ingestion_record = result.scalar_one_or_none()

    if ingestion_record is None:
        raise ValueError(
            f"Ingestion {ingestion_id} was not found."
        )

    repository_record = ingestion_record.repository

    repository_properties = _build_repository_properties(
        repository_record
    )

    ingestion_properties = _build_ingestion_properties(
        ingestion_record
    )

    file_payloads = [
        _build_file_graph_payload(
            repository_id=repository_record.id,
            ingestion_id=ingestion_record.id,
            file=file,
        )
        for file in ingestion_record.files
    ]

    file_batches = [
        file_payloads[index:index + BATCH_SIZE]
        for index in range(0, len(file_payloads), BATCH_SIZE)
    ]

    driver = get_neo4j_driver()

    # 1. Synchronize repository, ingestion, files and declarations.
    async with driver.session() as session:
        await session.execute_write(
            _write_graph,
            repository_properties,
            ingestion_properties,
            file_batches,
        )

    # 2. Build deterministic indexes from persisted source structures.
    file_index = build_file_index(ingestion_record.files)
    symbol_index = build_symbol_index(file_index)
    import_index = resolve_imports(file_index, symbol_index)

    # 3. Build confirmed import relationships.
    import_rows, import_stats = _build_import_relationship_rows(
        ingestion_id=ingestion_record.id,
        repository_id=ingestion_record.repository_id,
        files=ingestion_record.files,
        import_index=import_index,
    )

    # 4. Build confirmed inheritance relationships.
    inheritance_rows, inheritance_stats = (
        _build_inheritance_relationship_rows(
            ingestion_id=ingestion_record.id,
            repository_id=ingestion_record.repository_id,
            files=ingestion_record.files,
            import_index=import_index,
        )
    )

    import_batches = [
        import_rows[index:index + BATCH_SIZE]
        for index in range(0, len(import_rows), BATCH_SIZE)
    ]

    inheritance_batches = [
        inheritance_rows[index:index + BATCH_SIZE]
        for index in range(0, len(inheritance_rows), BATCH_SIZE)
    ]

    # 5. Resolve source-level function and constructor calls.
    call_index = resolve_calls(
        file_index,
        symbol_index,
        import_index,
    )

    function_lookup = _build_persisted_function_lookup(
        ingestion_record.files
    )

    class_lookup = _build_persisted_class_lookup(
        ingestion_record.files
    )

    file_id_by_path = {
        normalize_file_path(file.file_path): file.id
        for file in ingestion_record.files
    }

    call_rows, call_stats = _build_call_relationship_rows(
        ingestion_id=ingestion_record.id,
        repository_id=ingestion_record.repository_id,
        call_index=call_index,
        function_lookup=function_lookup,
        class_lookup=class_lookup,
        file_id_by_path=file_id_by_path,
    )

    call_batches = [
        call_rows[index:index + BATCH_SIZE]
        for index in range(0, len(call_rows), BATCH_SIZE)
    ]

    # 6. Replace only this ingestion's confirmed CALLS relationships.
    async with driver.session() as session:
        calls_created = await session.execute_write(
            _sync_call_relationships,
            ingestion_record.id,
            call_batches,
        )

    missing_neo4j_endpoints = max(
        len(call_rows) - calls_created,
        0,
    )

    # 7. Replace only this ingestion's IMPORTS relationships.
    async with driver.session() as session:
        imports_created = await session.execute_write(
            _sync_import_relationships,
            ingestion_record.id,
            import_batches,
        )

    # 8. Replace only this ingestion's INHERITS relationships.
    async with driver.session() as session:
        inheritances_created = await session.execute_write(
            _sync_inheritance_relationships,
            ingestion_record.id,
            inheritance_batches,
        )

    # 9. Calculate declaration counts.
    class_count = sum(
        len(file_row["classes"])
        for file_row in file_payloads
    )

    function_count = sum(
        len(file_row["functions"])
        for file_row in file_payloads
    )

    method_count = sum(
        len(file_row["methods"])
        for file_row in file_payloads
    )

    # 10. Return synchronization statistics.
    return {
        "repositories": 1,
        "ingestions": 1,
        "files": len(file_payloads),
        "classes": class_count,
        "functions": function_count,
        "methods": method_count,

        # Call statistics.
        "total_calls": call_index.total_calls,
        "resolved_calls": call_stats["resolved_calls"],
        "non_resolved_calls": call_stats["non_resolved_calls"],
        "calls_created": calls_created,
        "missing_call_endpoints": call_stats[
            "missing_call_endpoints"
        ],
        "missing_callers": call_stats["missing_callers"],
        "missing_targets": call_stats["missing_targets"],
        "missing_source_files": call_stats["missing_source_files"],
        "function_targets": call_stats["function_targets"],
        "class_targets": call_stats["class_targets"],
        "call_rows_built": len(call_rows),
        "missing_neo4j_endpoints": missing_neo4j_endpoints,

        # Import statistics.
        "total_imports": import_stats["total_imports"],
        "resolved_imports": import_stats["resolved_imports"],
        "unresolved_imports": import_stats["unresolved_imports"],
        "ambiguous_imports": import_stats["ambiguous_imports"],
        "external_imports": import_stats["external_imports"],
        "imports_created": imports_created,
        "missing_import_endpoints": import_stats[
            "missing_import_endpoints"
        ],

        # Inheritance statistics.
        "total_inheritance_candidates": inheritance_stats[
            "total_inheritance_candidates"
        ],
        "resolved_inheritances": inheritance_stats[
            "resolved_inheritances"
        ],
        "unresolved_inheritances": inheritance_stats[
            "unresolved_inheritances"
        ],
        "ambiguous_inheritances": inheritance_stats[
            "ambiguous_inheritances"
        ],
        "external_inheritances": inheritance_stats[
            "external_inheritances"
        ],
        "inheritances_created": inheritances_created,
        "missing_inheritance_endpoints": inheritance_stats[
            "missing_inheritance_endpoints"
        ],
    }
