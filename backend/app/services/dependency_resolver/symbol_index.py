
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from app.services.dependency_resolver.file_index import FileIndex


@dataclass(frozen=True)
class IndexedSymbol:
    """A searchable declaration extracted from one source file."""

    name: str
    qualified_name: str
    kind: str
    file_path: str

    start_line: int
    end_line: int
    start_byte: int
    end_byte: int

    parent_qualified_name: str | None = None
    is_top_level: bool = False
    is_async: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def location(self) -> dict[str, int]:
        return {
            "start_line": self.start_line,
            "end_line": self.end_line,
            "start_byte": self.start_byte,
            "end_byte": self.end_byte,
        }


@dataclass(frozen=True)
class IndexedExport:
    """An exported name and the declaration it refers to."""

    file_path: str
    exported_name: str
    local_name: str
    kind: str | None = None

    is_default: bool = False
    is_reexport: bool = False
    is_type_only: bool = False

    module: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class SymbolIndex:
    """Repository-wide indexes for declarations and exports."""

    symbols: list[IndexedSymbol] = field(default_factory=list)
    exports: list[IndexedExport] = field(default_factory=list)

    symbols_by_name: dict[str, list[IndexedSymbol]] = field(
        default_factory=lambda: defaultdict(list)
    )
    symbols_by_qualified_name: dict[str, list[IndexedSymbol]] = field(
        default_factory=lambda: defaultdict(list)
    )
    symbols_by_file: dict[str, list[IndexedSymbol]] = field(
        default_factory=lambda: defaultdict(list)
    )

    exports_by_name: dict[str, list[IndexedExport]] = field(
        default_factory=lambda: defaultdict(list)
    )
    exports_by_file: dict[str, list[IndexedExport]] = field(
        default_factory=lambda: defaultdict(list)
    )

    @property
    def total_symbols(self) -> int:
        return len(self.symbols)

    @property
    def total_exports(self) -> int:
        return len(self.exports)

    def find_by_name(self, name: str) -> list[IndexedSymbol]:
        return list(self.symbols_by_name.get(name, []))

    def find_by_qualified_name(
        self,
        qualified_name: str,
    ) -> list[IndexedSymbol]:
        return list(
            self.symbols_by_qualified_name.get(qualified_name, [])
        )

    def find_in_file(self, file_path: str) -> list[IndexedSymbol]:
        return list(self.symbols_by_file.get(file_path, []))

    def find_exports(self, exported_name: str) -> list[IndexedExport]:
        return list(self.exports_by_name.get(exported_name, []))

    def find_file_exports(self, file_path: str) -> list[IndexedExport]:
        return list(self.exports_by_file.get(file_path, []))


def _get_value(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)

    return getattr(value, key, default)


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value

    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=False)

    return {}


def _read_location(data: dict[str, Any]) -> tuple[int, int, int, int]:
    return (
        int(data.get("start_line") or 0),
        int(data.get("end_line") or 0),
        int(data.get("start_byte") or 0),
        int(data.get("end_byte") or 0),
    )


def _build_symbol_metadata(
    data: dict[str, Any],
    kind: str,
) -> dict[str, Any]:
    """
    Preserve both parser metadata and structural information.

    IndexedSymbol intentionally has a compact, language-independent shape.
    Language-specific details therefore live in its metadata dictionary.
    """
    metadata = dict(data.get("metadata") or {})

    structural_fields = {
        "parameters",
        "local_variables",
        "fields",
        "bases",
        "return_type",
        "type",
        "decorators",
        "nested_functions",
        "local_classes",
        "nested_classes",
    }

    for key in structural_fields:
        if key in data:
            metadata[key] = data[key]

    metadata.setdefault("symbol_kind", kind)

    return metadata


def _add_symbol(
    index: SymbolIndex,
    *,
    name: str,
    qualified_name: str,
    kind: str,
    file_path: str,
    data: dict[str, Any],
    parent_qualified_name: str | None,
    is_top_level: bool,
) -> None:
    if not name or not qualified_name:
        return

    start_line, end_line, start_byte, end_byte = _read_location(data)

    symbol = IndexedSymbol(
        name=name,
        qualified_name=qualified_name,
        kind=kind,
        file_path=file_path,
        start_line=start_line,
        end_line=end_line,
        start_byte=start_byte,
        end_byte=end_byte,
        parent_qualified_name=parent_qualified_name,
        is_top_level=is_top_level,
        is_async=bool(data.get("is_async", False)),
        metadata=_build_symbol_metadata(data, kind),
    )

    index.symbols.append(symbol)
    index.symbols_by_name[name].append(symbol)
    index.symbols_by_qualified_name[qualified_name].append(symbol)
    index.symbols_by_file[file_path].append(symbol)


def _index_function(
    index: SymbolIndex,
    function: Any,
    file_path: str,
    parent_qualified_name: str | None = None,
    is_top_level: bool = False,
) -> None:
    data = _as_dict(function)

    name = data.get("name")
    qualified_name = data.get("qualified_name")

    if not name or not qualified_name:
        return
    declaration_type = str(data.get("type") or "function").lower()

    _add_symbol(
        index,
        name=name,
        qualified_name=qualified_name,
        kind=declaration_type,
        file_path=file_path,
        data=data,
        parent_qualified_name=parent_qualified_name,
        is_top_level=is_top_level,
    )

    

    for nested_function in data.get("nested_functions") or []:
        _index_function(
            index,
            nested_function,
            file_path,
            parent_qualified_name=qualified_name,
            is_top_level=False,
        )

    for local_class in data.get("local_classes") or []:
        _index_class(
            index,
            local_class,
            file_path,
            parent_qualified_name=qualified_name,
            is_top_level=False,
        )


def _index_class(
    index: SymbolIndex,
    class_info: Any,
    file_path: str,
    parent_qualified_name: str | None = None,
    is_top_level: bool = False,
) -> None:
    data = _as_dict(class_info)

    name = data.get("name")
    qualified_name = data.get("qualified_name")

    if not name or not qualified_name:
        return

    _add_symbol(
        index,
        name=name,
        qualified_name=qualified_name,
        kind="class",
        file_path=file_path,
        data=data,
        parent_qualified_name=parent_qualified_name,
        is_top_level=is_top_level,
    )

    for method in data.get("methods") or []:
        _index_function(
            index,
            method,
            file_path,
            parent_qualified_name=qualified_name,
            is_top_level=False,
        )

    for nested_class in data.get("nested_classes") or []:
        _index_class(
            index,
            nested_class,
            file_path,
            parent_qualified_name=qualified_name,
            is_top_level=False,
        )


def _index_export(
    index: SymbolIndex,
    export: Any,
    file_path: str,
) -> None:
    data = _as_dict(export)

    local_name = data.get("name")
    if not local_name:
        return

    is_default = bool(data.get("is_default", False))
    alias = data.get("alias")

    exported_name = "default" if is_default else (alias or local_name)

    indexed_export = IndexedExport(
        file_path=file_path,
        exported_name=exported_name,
        local_name=local_name,
        kind=data.get("kind"),
        is_default=is_default,
        is_reexport=bool(data.get("is_reexport", False)),
        is_type_only=bool(data.get("is_type_only", False)),
        module=data.get("module"),
        start_line=data.get("start_line"),
        end_line=data.get("end_line"),
        metadata=dict(data.get("metadata") or {}),
    )

    index.exports.append(indexed_export)
    index.exports_by_name[exported_name].append(indexed_export)
    index.exports_by_file[file_path].append(indexed_export)


def build_symbol_index(file_index: FileIndex) -> SymbolIndex:
    """
    Build a repository-wide symbol index from normalized CodeStructure data.

    No source files are re-parsed here.
    """
    index = SymbolIndex()

    for indexed_file in file_index.files_by_path.values():
        structure = indexed_file.structure

        for function in _get_value(structure, "functions", []) or []:
            _index_function(
                index,
                function,
                indexed_file.file_path,
                is_top_level=True,
            )

        for class_info in _get_value(structure, "classes", []) or []:
            _index_class(
                index,
                class_info,
                indexed_file.file_path,
                is_top_level=True,
            )

        for export in _get_value(structure, "exports", []) or []:
            _index_export(
                index,
                export,
                indexed_file.file_path,
            )

    return index
