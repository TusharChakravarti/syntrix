
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.code_symbol import CodeSymbol


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _build_class_symbol(
    *,
    file_id: int,
    class_data: dict[str, Any],
    index: int,
) -> dict[str, Any]:
    name = class_data.get("name") or "unknown"
    qualified_name = class_data.get("qualified_name") or name
    start_byte = class_data.get("start_byte")

    position = start_byte if start_byte is not None else index

    graph_id = f"file:{file_id}:class:{qualified_name}:{position}"

    metadata = _as_dict(class_data.get("metadata")).copy()
    metadata["bases"] = _as_list(class_data.get("bases"))

    return {
        "graph_id": graph_id,
        "name": name,
        "qualified_name": qualified_name,
        "symbol_type": "class",
        "start_line": class_data.get("start_line"),
        "end_line": class_data.get("end_line"),
        "start_byte": start_byte,
        "end_byte": class_data.get("end_byte"),
        "metadata_json": metadata,
    }


def _build_function_symbol(
    *,
    file_id: int,
    function_data: dict[str, Any],
    index: int,
    owner_class: str | None = None,
) -> dict[str, Any]:
    name = function_data.get("name") or "unknown"
    qualified_name = function_data.get("qualified_name") or name
    function_type = function_data.get("type") or (
        "method" if owner_class else "function"
    )
    start_byte = function_data.get("start_byte")

    position = start_byte if start_byte is not None else index
    owner_key = owner_class or "module"

    graph_id = (
        f"file:{file_id}:function:{owner_key}:"
        f"{qualified_name}:{position}"
    )

    metadata = _as_dict(function_data.get("metadata")).copy()
    metadata.update({
        "function_type": function_type,
        "is_async": bool(function_data.get("is_async", False)),
        "parameters": _as_list(function_data.get("parameters")),
        "decorators": _as_list(function_data.get("decorators")),
    })

    return {
        "graph_id": graph_id,
        "name": name,
        "qualified_name": qualified_name,
        "symbol_type": function_type,
        "start_line": function_data.get("start_line"),
        "end_line": function_data.get("end_line"),
        "start_byte": start_byte,
        "end_byte": function_data.get("end_byte"),
        "metadata_json": metadata,
    }


async def _upsert_symbol(
    db: AsyncSession,
    *,
    file_id: int,
    properties: dict[str, Any],
    existing_by_graph_id: dict[str, CodeSymbol],
    parent_symbol_id: int | None = None,
) -> tuple[CodeSymbol, bool]:
    graph_id = properties["graph_id"]

    symbol = existing_by_graph_id.get(graph_id)
    is_new = symbol is None

    if is_new:
        symbol = CodeSymbol(
            file_id=file_id,
            graph_id=graph_id,
        )
        db.add(symbol)
        existing_by_graph_id[graph_id] = symbol

    assert symbol is not None

    symbol.name = properties["name"]
    symbol.qualified_name = properties["qualified_name"]
    symbol.symbol_type = properties["symbol_type"]
    symbol.parent_symbol_id = parent_symbol_id
    symbol.start_line = properties["start_line"]
    symbol.end_line = properties["end_line"]
    symbol.start_byte = properties["start_byte"]
    symbol.end_byte = properties["end_byte"]
    symbol.metadata_json = properties["metadata_json"]

    return symbol, is_new


async def persist_file_symbols(
    db: AsyncSession,
    file: Any,
) -> dict[str, int]:
    """
    Persist Tree-sitter declarations for one repository file.

    Graph IDs exactly match the existing Neo4j graph ingestion logic.

    Classes are inserted first, followed by methods and top-level
    functions. Existing symbols are updated and stale symbols removed.
    """
    structure = _as_dict(file.structure)

    classes = _as_list(structure.get("classes"))
    functions = _as_list(structure.get("functions"))

    result = await db.execute(
        select(CodeSymbol).where(CodeSymbol.file_id == file.id)
    )

    existing_symbols = result.scalars().all()

    existing_by_graph_id = {
        symbol.graph_id: symbol
        for symbol in existing_symbols
    }

    desired_graph_ids: set[str] = set()
    class_ids_by_graph_id: dict[str, int] = {}

    classes_created = 0
    methods_created = 0
    functions_created = 0

    # 1. Persist classes first.
    for class_index, class_data in enumerate(classes):
        if not isinstance(class_data, dict):
            continue

        properties = _build_class_symbol(
            file_id=file.id,
            class_data=class_data,
            index=class_index,
        )

        graph_id = properties["graph_id"]
        desired_graph_ids.add(graph_id)

        symbol, is_new = await _upsert_symbol(
            db,
            file_id=file.id,
            properties=properties,
            existing_by_graph_id=existing_by_graph_id,
        )

        if is_new:
            classes_created += 1

    # Flush to obtain database-generated class IDs.
    await db.flush()

    # Build the class graph-ID -> PostgreSQL ID mapping.
    for graph_id, symbol in existing_by_graph_id.items():
        if symbol.symbol_type == "class" and graph_id in desired_graph_ids:
            class_ids_by_graph_id[graph_id] = symbol.id

    # 2. Persist methods with their parent class IDs.
    for class_index, class_data in enumerate(classes):
        if not isinstance(class_data, dict):
            continue

        class_properties = _build_class_symbol(
            file_id=file.id,
            class_data=class_data,
            index=class_index,
        )

        owner_graph_id = class_properties["graph_id"]
        parent_symbol_id = class_ids_by_graph_id[owner_graph_id]

        for method_index, method_data in enumerate(
            _as_list(class_data.get("methods"))
        ):
            if not isinstance(method_data, dict):
                continue

            properties = _build_function_symbol(
                file_id=file.id,
                function_data=method_data,
                index=method_index,
                owner_class=owner_graph_id,
            )

            graph_id = properties["graph_id"]
            desired_graph_ids.add(graph_id)

            _, is_new = await _upsert_symbol(
                db,
                file_id=file.id,
                properties=properties,
                existing_by_graph_id=existing_by_graph_id,
                parent_symbol_id=parent_symbol_id,
            )

            if is_new:
                methods_created += 1

    # 3. Persist top-level functions.
    for function_index, function_data in enumerate(functions):
        if not isinstance(function_data, dict):
            continue

        properties = _build_function_symbol(
            file_id=file.id,
            function_data=function_data,
            index=function_index,
        )

        graph_id = properties["graph_id"]
        desired_graph_ids.add(graph_id)

        _, is_new = await _upsert_symbol(
            db,
            file_id=file.id,
            properties=properties,
            existing_by_graph_id=existing_by_graph_id,
        )

        if is_new:
            functions_created += 1

    await db.flush()

    # 4. Delete declarations no longer present in the file.
    if desired_graph_ids:
        await db.execute(
            delete(CodeSymbol).where(
                CodeSymbol.file_id == file.id,
                CodeSymbol.graph_id.not_in(desired_graph_ids),
            )
        )
    else:
        await db.execute(
            delete(CodeSymbol).where(
                CodeSymbol.file_id == file.id
            )
        )

    await db.flush()

    return {
        "classes_created": classes_created,
        "methods_created": methods_created,
        "functions_created": functions_created,
        "total_symbols": len(desired_graph_ids),
    }
