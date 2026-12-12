
from __future__ import annotations

import posixpath
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from app.services.dependency_resolver.file_index import FileIndex
from app.services.dependency_resolver.symbol_index import (
    IndexedExport,
    IndexedSymbol,
    SymbolIndex,
)


SUPPORTED_LANGUAGES = {"javascript", "typescript"}

SOURCE_EXTENSIONS = (
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
)

EXTENSION_SUBSTITUTIONS = {
    ".js": (".ts", ".tsx", ".js"),
    ".jsx": (".tsx", ".jsx"),
    ".mjs": (".mts", ".mjs"),
    ".cjs": (".cts", ".cjs"),
}

ASSET_EXTENSIONS = {
    ".json",
    ".css",
    ".scss",
    ".sass",
    ".less",
    ".svg",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".wasm",
}


@dataclass(frozen=True)
class ImportResolution:
    """Result of resolving one imported binding."""

    source_file: str
    module_specifier: str

    imported_name: str | None = None
    local_name: str | None = None

    # The file directly referenced by the import statement.
    module_file: str | None = None

    # The file containing the final declaration after re-export resolution.
    target_file: str | None = None

    target_symbol: IndexedSymbol | None = None
    target_export: IndexedExport | None = None

    status: str = "unresolved"
    reason: str | None = None

    is_type_only: bool = False
    is_namespace_import: bool = False
    is_side_effect_import: bool = False

    start_line: int | None = None
    end_line: int | None = None


@dataclass
class ImportResolutionIndex:
    """Repository-wide results of import resolution."""

    resolutions: list[ImportResolution] = field(default_factory=list)

    resolutions_by_source: dict[str, list[ImportResolution]] = field(
        default_factory=lambda: defaultdict(list)
    )

    resolutions_by_target: dict[str, list[ImportResolution]] = field(
        default_factory=lambda: defaultdict(list)
    )

    @property
    def total_imports(self) -> int:
        return len(self.resolutions)

    @property
    def resolved_count(self) -> int:
        return sum(item.status == "resolved" for item in self.resolutions)

    @property
    def unresolved_count(self) -> int:
        return sum(item.status == "unresolved" for item in self.resolutions)

    @property
    def ambiguous_count(self) -> int:
        return sum(item.status == "ambiguous" for item in self.resolutions)

    @property
    def external_count(self) -> int:
        return sum(item.status == "external" for item in self.resolutions)

    def find_from_file(self, file_path: str) -> list[ImportResolution]:
        return list(self.resolutions_by_source.get(file_path, []))

    def find_to_file(self, file_path: str) -> list[ImportResolution]:
        return list(self.resolutions_by_target.get(file_path, []))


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


def _normalize_path(path: str) -> str:
    return posixpath.normpath(path.replace("\\", "/"))


def _is_path_alias(module_specifier: str) -> bool:
    """Identify common project aliases that are not npm packages."""

    return (
        module_specifier.startswith("@/")
        or module_specifier.startswith("~/")
    )




def _module_candidates(
    source_file: str,
    module_specifier: str,
) -> list[str]:
    """
    Generate repository paths in resolution-precedence order.

    Explicit JS/TS extensions use extension substitution precedence.
    Extensionless imports retain multiple possible candidates so
    ambiguity can be detected.
    """

    source_directory = posixpath.dirname(source_file)

    base_path = _normalize_path(
        posixpath.join(source_directory, module_specifier)
    )

    candidates: list[str] = []

    def add(path: str) -> None:
        normalized = _normalize_path(path)

        if normalized not in candidates:
            candidates.append(normalized)

    extension = posixpath.splitext(base_path)[1].lower()

    if extension in EXTENSION_SUBSTITUTIONS:
        # TypeScript extension substitution precedence.
        for replacement in EXTENSION_SUBSTITUTIONS[extension]:
            add(base_path[: -len(extension)] + replacement)

    else:
        add(base_path)

        if extension in SOURCE_EXTENSIONS or extension in ASSET_EXTENSIONS:
            return candidates

        # Extensionless imports.
        for source_extension in SOURCE_EXTENSIONS:
            add(base_path + source_extension)

        # Directory index resolution.
        for source_extension in SOURCE_EXTENSIONS:
            add(
                posixpath.join(
                    base_path,
                    "index" + source_extension,
                )
            )

    return candidates



def _resolve_module_file(
    source_file: str,
    module_specifier: str,
    file_index: FileIndex,
) -> tuple[str | None, str, str | None]:
    """
    Resolve a module specifier to a repository file.

    Explicit-extension imports follow substitution precedence.
    Extensionless imports report ambiguity when multiple candidates
    exist rather than silently selecting a potentially wrong provider.
    """

    if not module_specifier:
        return None, "unresolved", "missing_module_specifier"

    if _is_path_alias(module_specifier):
        return None, "unresolved", "path_alias_not_supported"

    if not module_specifier.startswith("."):
        return None, "external", "non_relative_module_specifier"

    candidates = _module_candidates(
        source_file,
        module_specifier,
    )

    matching_files = [
        candidate
        for candidate in candidates
        if file_index.get(candidate) is not None
    ]

    if not matching_files:
        return None, "unresolved", "module_file_not_found"

    extension = posixpath.splitext(
        _normalize_path(module_specifier)
    )[1].lower()

    # Explicit JS/TS extension: use the first matching candidate
    # according to extension substitution precedence.
    if extension in EXTENSION_SUBSTITUTIONS:
        return matching_files[0], "resolved", None

    # Extensionless imports: don't guess between providers.
    if len(matching_files) > 1:
        return None, "ambiguous", "multiple_module_file_matches"

    return matching_files[0], "resolved", None



def _normalize_import_entries(
    import_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """
    Normalize import bindings from supported extractor representations.
    """

    entries = (
        import_data.get("imports")
        or import_data.get("names")
        or []
    )

    if entries:
        normalized: list[dict[str, Any]] = []

        for entry in entries:
            if isinstance(entry, str):
                normalized.append({
                    "name": entry,
                    "alias": None,
                })
                continue

            entry_dict = _as_dict(entry)

            if entry_dict:
                normalized.append(entry_dict)

        if normalized:
            return normalized

    import_type = str(import_data.get("type") or "").lower()

    if import_type in {
        "side_effect",
        "side-effect",
        "sideeffect",
    }:
        return [{
            "name": None,
            "alias": None,
            "kind": "side_effect",
        }]

    name = import_data.get("name")
    alias = import_data.get("alias")

    if name:
        return [{
            "name": name,
            "alias": alias,
        }]

    return [{
        "name": None,
        "alias": None,
        "kind": "side_effect",
    }]


def _entry_imported_name(
    entry: dict[str, Any],
) -> str | None:
    return (
        entry.get("name")
        or entry.get("imported_name")
        or entry.get("imported")
    )


def _entry_local_name(
    entry: dict[str, Any],
) -> str | None:
    return (
        entry.get("alias")
        or entry.get("local_name")
        or entry.get("local")
    )


def _find_target_export(
    symbol_index: SymbolIndex,
    target_file: str,
    imported_name: str,
) -> list[IndexedExport]:
    return [
        export
        for export in symbol_index.find_file_exports(target_file)
        if export.exported_name == imported_name
    ]


def _find_target_symbol(
    symbol_index: SymbolIndex,
    target_file: str,
    export: IndexedExport,
) -> list[IndexedSymbol]:
    """
    Find the declaration behind an export.

    Export kind and indexed symbol kind are not necessarily equivalent.
    Match by local declaration name first. Use kind only to break ties.
    """

    if export.is_reexport:
        return []

    matching_symbols = [
        symbol
        for symbol in symbol_index.find_in_file(target_file)
        if symbol.name == export.local_name
    ]

    if len(matching_symbols) <= 1:
        return matching_symbols

    if export.kind:
        kind_matches = [
            symbol
            for symbol in matching_symbols
            if symbol.kind == export.kind
        ]

        if len(kind_matches) == 1:
            return kind_matches

    return matching_symbols


def _create_resolution(
    result_index: ImportResolutionIndex,
    resolution: ImportResolution,
) -> None:
    result_index.resolutions.append(resolution)

    result_index.resolutions_by_source[
        resolution.source_file
    ].append(resolution)

    # Index the directly imported module.
    if resolution.module_file:
        result_index.resolutions_by_target[
            resolution.module_file
        ].append(resolution)

    # Also index the final declaration file.
    # Avoid inserting the same resolution twice for direct imports.
    if (
        resolution.target_file
        and resolution.target_file != resolution.module_file
    ):
        result_index.resolutions_by_target[
            resolution.target_file
        ].append(resolution)


def _resolve_export_chain(
    *,
    target_file: str,
    target_export: IndexedExport,
    file_index: FileIndex,
    symbol_index: SymbolIndex,
    visited: set[tuple[str, str]] | None = None,
) -> tuple[
    str | None,
    IndexedExport | None,
    IndexedSymbol | None,
    str,
    str | None,
]:
    """
    Follow re-exports until the original declaration is found.
    """

    if visited is None:
        visited = set()

    visit_key = (
        target_file,
        target_export.exported_name,
    )

    if visit_key in visited:
        return (
            target_file,
            target_export,
            None,
            "unresolved",
            "circular_reexport_chain",
        )

    visited.add(visit_key)

    if target_export.is_reexport:
        reexport_module = target_export.module

        if not reexport_module:
            return (
                target_file,
                target_export,
                None,
                "unresolved",
                "reexport_module_missing",
            )

        next_file, module_status, module_reason = (
            _resolve_module_file(
                target_file,
                reexport_module,
                file_index,
            )
        )

        if module_status != "resolved" or next_file is None:
            return (
                target_file,
                target_export,
                None,
                module_status,
                module_reason or "reexport_module_not_found",
            )

        next_imported_name = (
            target_export.local_name
            or target_export.exported_name
        )

        next_exports = _find_target_export(
            symbol_index,
            next_file,
            next_imported_name,
        )

        if not next_exports:
            return (
                next_file,
                None,
                None,
                "unresolved",
                "reexport_target_not_found",
            )

        if len(next_exports) > 1:
            return (
                next_file,
                None,
                None,
                "ambiguous",
                "multiple_reexport_targets",
            )

        return _resolve_export_chain(
            target_file=next_file,
            target_export=next_exports[0],
            file_index=file_index,
            symbol_index=symbol_index,
            visited=visited,
        )

    matching_symbols = _find_target_symbol(
        symbol_index,
        target_file,
        target_export,
    )

    if len(matching_symbols) > 1:
        return (
            target_file,
            target_export,
            None,
            "ambiguous",
            "multiple_matching_declarations",
        )

    if not matching_symbols:
            # The export binding exists, but its underlying declaration
        # is not currently represented in our SymbolIndex.
        #
        # Import resolution is still successful because the exported
        # binding and its provider file are known.
        return (
            target_file,
            target_export,
            None,
            "resolved",
            "declaration_not_indexed",
        )
            

    return (
        target_file,
        target_export,
        matching_symbols[0],
        "resolved",
        None,
    )


def _resolve_one_import(
    *,
    result_index: ImportResolutionIndex,
    source_file: str,
    module_specifier: str,
    entry: dict[str, Any],
    import_data: dict[str, Any],
    file_index: FileIndex,
    symbol_index: SymbolIndex,
) -> None:
    imported_name = _entry_imported_name(entry)
    local_name = _entry_local_name(entry)

    import_kind = str(entry.get("kind") or "").lower()

    is_namespace = (
        import_kind in {"namespace", "namespace_import"}
        or imported_name in {"*", "namespace"}
    )

    is_side_effect = (
        import_kind in {
            "side_effect",
            "side-effect",
            "sideeffect",
        }
        or (imported_name is None and not local_name)
    )

    is_type_only = bool(
        import_data.get("is_type_only", False)
        or entry.get("is_type_only", False)
    )

    module_file, module_status, module_reason = (
        _resolve_module_file(
            source_file,
            module_specifier,
            file_index,
        )
    )

    common = {
        "source_file": source_file,
        "module_specifier": module_specifier,
        "imported_name": imported_name,
        "local_name": local_name,
        "is_type_only": is_type_only,
        "is_namespace_import": is_namespace,
        "is_side_effect_import": is_side_effect,
        "start_line": import_data.get("start_line"),
        "end_line": import_data.get("end_line"),
    }

    if module_status != "resolved":
        _create_resolution(
            result_index,
            ImportResolution(
                **common,
                status=module_status,
                reason=module_reason,
            ),
        )
        return

    if module_file is None:
        _create_resolution(
            result_index,
            ImportResolution(
                **common,
                status="unresolved",
                reason="module_resolution_returned_no_file",
            ),
        )
        return

    # Namespace and side-effect imports create file-level dependencies.
    if is_namespace or is_side_effect:
        _create_resolution(
            result_index,
            ImportResolution(
                **common,
                module_file=module_file,
                target_file=module_file,
                status="resolved",
            ),
        )
        return

    if not imported_name:
        _create_resolution(
            result_index,
            ImportResolution(
                **common,
                module_file=module_file,
                target_file=module_file,
                status="unresolved",
                reason="missing_imported_symbol",
            ),
        )
        return

    matching_exports = _find_target_export(
        symbol_index,
        module_file,
        imported_name,
    )

    if not matching_exports:
        _create_resolution(
            result_index,
            ImportResolution(
                **common,
                module_file=module_file,
                target_file=module_file,
                status="unresolved",
                reason="export_not_found",
            ),
        )
        return

    if len(matching_exports) > 1:
        _create_resolution(
            result_index,
            ImportResolution(
                **common,
                module_file=module_file,
                target_file=module_file,
                status="ambiguous",
                reason="multiple_matching_exports",
            ),
        )
        return

    target_export = matching_exports[0]

    (
        final_file,
        final_export,
        target_symbol,
        resolution_status,
        resolution_reason,
    ) = _resolve_export_chain(
        target_file=module_file,
        target_export=target_export,
        file_index=file_index,
        symbol_index=symbol_index,
    )

    if (
        resolution_status == "unresolved"
        and is_type_only
        and final_export is not None
        and resolution_reason == "export_declaration_not_found"
    ):
        resolution_status = "resolved"
        resolution_reason = "type_export_resolved_without_indexed_symbol"

    _create_resolution(
        result_index,
        ImportResolution(
            **common,
            module_file=module_file,
            target_file=final_file or module_file,
            target_export=final_export or target_export,
            target_symbol=target_symbol,
            status=resolution_status,
            reason=resolution_reason,
        ),
    )


def resolve_imports(
    file_index: FileIndex,
    symbol_index: SymbolIndex,
) -> ImportResolutionIndex:
    """
    Resolve imports for supported JavaScript/TypeScript files.

    Uses the existing FileIndex and SymbolIndex. It does not read
    source files or invoke Tree-sitter again.
    """

    result_index = ImportResolutionIndex()

    for indexed_file in file_index.files_by_path.values():
        if indexed_file.language not in SUPPORTED_LANGUAGES:
            continue

        structure = indexed_file.structure

        imports = _get_value(
            structure,
            "imports",
            [],
        ) or []

        for import_info in imports:
            import_data = _as_dict(import_info)

            module_specifier = import_data.get("module") or ""

            entries = _normalize_import_entries(import_data)

            for entry in entries:
                _resolve_one_import(
                    result_index=result_index,
                    source_file=indexed_file.file_path,
                    module_specifier=module_specifier,
                    entry=entry,
                    import_data=import_data,
                    file_index=file_index,
                    symbol_index=symbol_index,
                )

    return result_index
