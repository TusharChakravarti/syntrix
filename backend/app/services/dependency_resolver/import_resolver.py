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


SUPPORTED_LANGUAGES = {
    "javascript",
    "typescript",
    "python",
    "java",
    "cpp",
}

JS_TS_LANGUAGES = {"javascript", "typescript"}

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

PYTHON_SOURCE_ROOTS = ("", "src", "backend", "app")
CPP_INCLUDE_ROOTS = ("", "include", "src")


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


# --- shared helpers -------------------------------------------------------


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


def _create_resolution(
    result_index: ImportResolutionIndex,
    resolution: ImportResolution,
) -> None:
    result_index.resolutions.append(resolution)
    result_index.resolutions_by_source[resolution.source_file].append(
        resolution
    )

    if resolution.module_file:
        result_index.resolutions_by_target[resolution.module_file].append(
            resolution
        )

    if (
        resolution.target_file
        and resolution.target_file != resolution.module_file
    ):
        result_index.resolutions_by_target[resolution.target_file].append(
            resolution
        )


def _unique_suffix_match(
    file_index: FileIndex,
    relative_suffix: str,
    *,
    language: str | None = None,
) -> tuple[str | None, str]:
    """Match a repo file ending in `/<relative_suffix>` or exact `<relative_suffix>`."""
    normalized = _normalize_path(relative_suffix)
    suffix_with_slash = "/" + normalized

    matches = [
        path
        for path, indexed_file in file_index.files_by_path.items()
        if (language is None or indexed_file.language == language)
        and (path == normalized or path.endswith(suffix_with_slash))
    ]

    if len(matches) == 1:
        return matches[0], "resolved"
    if len(matches) > 1:
        return None, "ambiguous"
    return None, "not_found"


# =========================================================================
# 1. JavaScript / TypeScript
# =========================================================================


def _is_path_alias(module_specifier: str) -> bool:
    return module_specifier.startswith("@/") or module_specifier.startswith(
        "~/"
    )


def _module_candidates(
    source_file: str,
    module_specifier: str,
) -> list[str]:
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
        for replacement in EXTENSION_SUBSTITUTIONS[extension]:
            add(base_path[: -len(extension)] + replacement)
    else:
        add(base_path)

        if extension in SOURCE_EXTENSIONS or extension in ASSET_EXTENSIONS:
            return candidates

        for source_extension in SOURCE_EXTENSIONS:
            add(base_path + source_extension)

        for source_extension in SOURCE_EXTENSIONS:
            add(posixpath.join(base_path, "index" + source_extension))

    return candidates


def _resolve_js_module_file(
    source_file: str,
    module_specifier: str,
    file_index: FileIndex,
) -> tuple[str | None, str, str | None]:
    if not module_specifier:
        return None, "unresolved", "missing_module_specifier"

    if _is_path_alias(module_specifier):
        return None, "unresolved", "path_alias_not_supported"

    if not module_specifier.startswith("."):
        return None, "external", "non_relative_module_specifier"

    extension = posixpath.splitext(_normalize_path(module_specifier))[1].lower()

    candidates = _module_candidates(source_file, module_specifier)
    matching_files = [
        candidate
        for candidate in candidates
        if file_index.get(candidate) is not None
    ]

    if not matching_files:
        if extension in ASSET_EXTENSIONS:
            return None, "unresolved", "asset_file_not_indexed"
        return None, "unresolved", "module_file_not_found"

    if extension in EXTENSION_SUBSTITUTIONS:
        return matching_files[0], "resolved", None

    if len(matching_files) > 1:
        return None, "ambiguous", "multiple_module_file_matches"

    return matching_files[0], "resolved", None

def _resolve_python_reexport(
    module_file: str,
    imported_name: str,
    file_index: FileIndex,
    symbol_index: SymbolIndex,
    visited: set[tuple[str, str]] | None = None,
):
    """
    Follow Python re-exports to find the actual indexed declaration.

    Example:
        package/__init__.py:
            from .module import MyClass

        Resolves MyClass to module.py.
    """
    if visited is None:
        visited = set()

    key = (module_file, imported_name)

    if key in visited:
        return None

    visited.add(key)

    # First, check whether the symbol is declared directly in this file.
    matching_symbols = [
        symbol
        for symbol in symbol_index.symbols
        if symbol.file_path == module_file
        and symbol.name == imported_name
    ]

    if len(matching_symbols) == 1:
        return matching_symbols[0]

    if len(matching_symbols) > 1:
        return None

    indexed_file = file_index.get(module_file)

    if indexed_file is None:
        return None

    # Look for an import that exposes the requested name.
    imports = indexed_file.structure.get("imports", [])

    for import_item in imports:
        if import_item.get("type") != "from":
            continue

        module_specifier = import_item.get("module")
        if not module_specifier:
            continue

        for imported in import_item.get("imports", []):
            original_name = imported.get("name")
            local_name = imported.get("alias") or original_name

            if local_name != imported_name:
                continue

            target_file = _resolve_python_module_path(
                module_file,
                module_specifier,
                file_index,
            )

            if target_file is None:
                continue

            target_symbol = _resolve_python_reexport(
                target_file,
                original_name,
                file_index,
                symbol_index,
                visited,
            )

            if target_symbol is not None:
                return target_symbol

    return None


def _normalize_js_import_entries(
    import_data: dict[str, Any],
) -> list[dict[str, Any]]:
    entries = import_data.get("imports") or import_data.get("names") or []

    if entries:
        normalized: list[dict[str, Any]] = []
        for entry in entries:
            if isinstance(entry, str):
                normalized.append({"name": entry, "alias": None})
                continue
            entry_dict = _as_dict(entry)
            if entry_dict:
                normalized.append(entry_dict)
        if normalized:
            return normalized

    import_type = str(import_data.get("type") or "").lower()
    if import_type in {"side_effect", "side-effect", "sideeffect"}:
        return [{"name": None, "alias": None, "kind": "side_effect"}]

    name = import_data.get("name")
    alias = import_data.get("alias")
    if name:
        return [{"name": name, "alias": alias}]

    return [{"name": None, "alias": None, "kind": "side_effect"}]


def _entry_imported_name(entry: dict[str, Any]) -> str | None:
    return (
        entry.get("name")
        or entry.get("imported_name")
        or entry.get("imported")
    )


def _entry_local_name(entry: dict[str, Any]) -> str | None:
    return (
        entry.get("alias")
        or entry.get("local_name")
        or entry.get("local")
        or _entry_imported_name(entry)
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
            symbol for symbol in matching_symbols if symbol.kind == export.kind
        ]
        if len(kind_matches) == 1:
            return kind_matches

    return matching_symbols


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
    if visited is None:
        visited = set()

    visit_key = (target_file, target_export.exported_name)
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

        next_file, module_status, module_reason = _resolve_js_module_file(
            target_file,
            reexport_module,
            file_index,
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
            target_export.local_name or target_export.exported_name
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
        return (
            target_file,
            target_export,
            None,
            "resolved",
            "declaration_not_indexed",
        )

    return target_file, target_export, matching_symbols[0], "resolved", None


def _resolve_js_file_imports(
    *,
    result_index: ImportResolutionIndex,
    source_file: str,
    imports: list[Any],
    file_index: FileIndex,
    symbol_index: SymbolIndex,
) -> None:
    for import_info in imports:
        import_data = _as_dict(import_info)
        module_specifier = import_data.get("module") or ""

        for entry in _normalize_js_import_entries(import_data):
            imported_name = _entry_imported_name(entry)
            local_name = _entry_local_name(entry)
            import_kind = str(entry.get("kind") or "").lower()

            is_namespace = (
                import_kind in {"namespace", "namespace_import"}
                or imported_name in {"*", "namespace"}
            )
            is_side_effect = import_kind in {
                "side_effect",
                "side-effect",
                "sideeffect",
            } or (imported_name is None and not local_name)
            is_type_only = bool(
                import_data.get("is_type_only", False)
                or entry.get("is_type_only", False)
            )

            module_file, module_status, module_reason = _resolve_js_module_file(
                source_file,
                module_specifier,
                file_index,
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

            if module_status != "resolved" or module_file is None:
                _create_resolution(
                    result_index,
                    ImportResolution(
                        **common,
                        status=module_status,
                        reason=module_reason
                        or "module_resolution_returned_no_file",
                    ),
                )
                continue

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
                continue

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
                continue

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
                continue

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
                continue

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


# =========================================================================
# 2. Python
# =========================================================================


def _resolve_python_module_path(
    source_file: str,
    module_specifier: str,
    file_index: FileIndex,
) -> tuple[str | None, str, str | None]:
    """Resolve a Python relative or absolute module specifier to a `.py` file."""
    if not module_specifier:
        return None, "unresolved", "missing_module_specifier"

    # Relative imports: `.`, `.utils`, `..core.config`
    if module_specifier.startswith("."):
        dots = len(module_specifier) - len(module_specifier.lstrip("."))
        remainder = module_specifier.lstrip(".")

        current_dir = posixpath.dirname(source_file)
        parts = [p for p in current_dir.split("/") if p]
        levels_up = dots - 1

        if levels_up > len(parts):
            return None, "unresolved", "relative_import_escapes_root"

        base_parts = parts[: len(parts) - levels_up] if levels_up else parts
        if remainder:
            base_parts.extend(remainder.split("."))

        base_path = "/".join(base_parts)
        candidates = (
            [f"{base_path}.py", f"{base_path}/__init__.py"]
            if base_path
            else ["__init__.py"]
        )
        matches = [c for c in candidates if file_index.get(c) is not None]
        if len(matches) == 1:
            return matches[0], "resolved", None
        if len(matches) > 1:
            return None, "ambiguous", "multiple_module_file_matches"
        return None, "unresolved", "module_file_not_found"

    # Absolute imports: `app.services.auth` or stdlib/third-party `os`
    rel_path = module_specifier.replace(".", "/")
    matches: list[str] = []

    for root in PYTHON_SOURCE_ROOTS:
        prefix = f"{root}/" if root else ""
        for candidate in (f"{prefix}{rel_path}.py", f"{prefix}{rel_path}/__init__.py"):
            if file_index.get(candidate) is not None and candidate not in matches:
                matches.append(candidate)

    if len(matches) == 1:
        return matches[0], "resolved", None
    if len(matches) > 1:
        return None, "ambiguous", "multiple_module_file_matches"

    # Fallback: unique suffix match for nested project roots (e.g. `services/api/app/...`)
    for suffix in (f"{rel_path}.py", f"{rel_path}/__init__.py"):
        matched_path, status = _unique_suffix_match(
            file_index, suffix, language="python"
        )
        if status == "resolved" and matched_path is not None:
            return matched_path, "resolved", None
        if status == "ambiguous":
            return None, "ambiguous", "multiple_module_file_matches"

    return None, "external", "external_python_module"


def _find_python_symbol(
    symbol_index: SymbolIndex,
    target_file: str,
    symbol_name: str,
) -> list[IndexedSymbol]:
    in_file = symbol_index.find_in_file(target_file)
    top_level = [s for s in in_file if s.is_top_level and s.name == symbol_name]
    if top_level:
        return top_level
    return [s for s in in_file if s.name == symbol_name]

def _python_import_local_name(
    module_name: str,
    alias: str | None,
) -> str:
    """
    Python binding rules:

    import app.services.auth
        -> app

    import app.services.auth as auth
        -> auth
    """
    if alias:
        return alias

    return module_name.split(".", 1)[0]



def _find_python_reexport_symbols(
    module_file: str,
    imported_name: str,
    file_index: FileIndex,
    symbol_index: SymbolIndex,
    visited: set[tuple[str, str]] | None = None,
    external_reexports: list[tuple[str, str]] | None = None,
) -> list[Any]:
    """
    Follow Python from-import statements to find the original declaration.

    Supports:
        package/__init__.py -> module.py -> definitions.py
        package/__init__.py -> external_package.module
    """
    if visited is None:
        visited = set()

    if external_reexports is None:
        external_reexports = []

    key = (module_file, imported_name)

    if key in visited:
        return []

    visited.add(key)

    # First check for a declaration directly in this module.
    direct_matches = _find_python_symbol(
        symbol_index,
        module_file,
        imported_name,
    )

    if direct_matches:
        return direct_matches

    indexed_file = file_index.get(module_file)

    if indexed_file is None:
        return []

    structure = _as_dict(indexed_file.structure)
    imports = structure.get("imports") or []

    discovered: list[Any] = []

    for raw_import in imports:
        import_data = _as_dict(raw_import)

        if import_data.get("type") != "from":
            continue

        module_specifier = import_data.get("module") or ""

        if not module_specifier:
            continue

        for raw_entry in import_data.get("imports") or []:
            entry = _as_dict(raw_entry)

            original_name = entry.get("name")
            local_name = entry.get("alias") or original_name

            if local_name != imported_name or not original_name:
                continue

            target_file, status, reason = _resolve_python_module_path(
                module_file,
                module_specifier,
                file_index,
            )

            # The re-export points to an external package.
            if status == "external" or reason == "external_python_module":
                external_reexports.append(
                    (module_specifier, original_name)
                )
                continue

            if status != "resolved" or target_file is None:
                continue

            matches = _find_python_reexport_symbols(
                target_file,
                original_name,
                file_index,
                symbol_index,
                visited,
                external_reexports,
            )

            discovered.extend(matches)

    # Deduplicate declarations reached through multiple import paths.
    unique = {}

    for symbol in discovered:
        identity = (
            symbol.file_path,
            symbol.qualified_name,
            symbol.start_line,
        )
        unique[identity] = symbol

    return list(unique.values())


def _resolve_python_file_imports(
    *,
    result_index: ImportResolutionIndex,
    source_file: str,
    imports: list[Any],
    file_index: FileIndex,
    symbol_index: SymbolIndex,
) -> None:
    for import_info in imports:
        import_data = _as_dict(import_info)
        import_type = import_data.get("type")
        start_line = import_data.get("start_line")
        end_line = import_data.get("end_line")

        # `import pkg.mod` or `import pkg.mod as m`
        if import_type == "import":
            module_name = import_data.get("name") or ""
            alias = import_data.get("alias")
            local_name = _python_import_local_name(module_name, alias)

            module_file, status, reason = _resolve_python_module_path(
                source_file,
                module_name,
                file_index,
            )

            _create_resolution(
                result_index,
                ImportResolution(
                    source_file=source_file,
                    module_specifier=module_name,
                    imported_name="*",
                    local_name=local_name,
                    module_file=module_file,
                    target_file=module_file,
                    status=status,
                    reason=reason,
                    is_namespace_import=True,
                    start_line=start_line,
                    end_line=end_line,
                ),
            )
            continue

        if import_type != "from":
            continue

        module_specifier = import_data.get("module") or ""
        entries = import_data.get("imports") or []

        base_file, base_status, base_reason = _resolve_python_module_path(
            source_file,
            module_specifier,
            file_index,
        )

        for raw_entry in entries:
            entry = _as_dict(raw_entry)
            imported_name = entry.get("name")
            local_name = entry.get("alias") or imported_name

            # Wildcard import.
            if imported_name == "*":
                _create_resolution(
                    result_index,
                    ImportResolution(
                        source_file=source_file,
                        module_specifier=module_specifier,
                        imported_name="*",
                        local_name="*",
                        module_file=base_file,
                        target_file=base_file,
                        status=base_status,
                        reason=base_reason,
                        is_namespace_import=True,
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
                continue

            # Try resolving the imported name as a submodule.
            sub_specifier = (
                f"{module_specifier}{imported_name}"
                if module_specifier.endswith(".")
                else f"{module_specifier}.{imported_name}"
            )

            if base_status != "resolved" or base_file is None:
                sub_file, sub_status, sub_reason = (
                    _resolve_python_module_path(
                        source_file,
                        sub_specifier,
                        file_index,
                    )
                )

                if sub_status == "resolved" and sub_file is not None:
                    _create_resolution(
                        result_index,
                        ImportResolution(
                            source_file=source_file,
                            module_specifier=sub_specifier,
                            imported_name=imported_name,
                            local_name=local_name,
                            module_file=sub_file,
                            target_file=sub_file,
                            status="resolved",
                            is_namespace_import=True,
                            start_line=start_line,
                            end_line=end_line,
                        ),
                    )
                    continue

                _create_resolution(
                    result_index,
                    ImportResolution(
                        source_file=source_file,
                        module_specifier=module_specifier,
                        imported_name=imported_name,
                        local_name=local_name,
                        status=base_status,
                        reason=base_reason or sub_reason,
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
                continue

            # First, check for a declaration directly in the provider module.
            matches = _find_python_symbol(
                symbol_index,
                base_file,
                imported_name,
            )

            # Track external packages reached through re-export chains.
            external_reexports: list[tuple[str, str]] = []

            # Follow local re-export chains if no direct declaration exists.
            if not matches:
                matches = _find_python_reexport_symbols(
                    base_file,
                    imported_name,
                    file_index,
                    symbol_index,
                    external_reexports=external_reexports,
                )

            if len(matches) == 1:
                target_symbol = matches[0]

                _create_resolution(
                    result_index,
                    ImportResolution(
                        source_file=source_file,
                        module_specifier=module_specifier,
                        imported_name=imported_name,
                        local_name=local_name,
                        module_file=base_file,
                        target_file=target_symbol.file_path,
                        target_symbol=target_symbol,
                        status="resolved",
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
                continue

            if len(matches) > 1:
                _create_resolution(
                    result_index,
                    ImportResolution(
                        source_file=source_file,
                        module_specifier=module_specifier,
                        imported_name=imported_name,
                        local_name=local_name,
                        module_file=base_file,
                        status="ambiguous",
                        reason="multiple_matching_declarations",
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
                continue
                        # Prefer a real local submodule over an external re-export
            # with the same name from the package's __init__.py.
            if (
                base_file.endswith("/__init__.py")
                or base_file == "__init__.py"
            ):
                sub_file, sub_status, _ = _resolve_python_module_path(
                    source_file,
                    sub_specifier,
                    file_index,
                )

                if sub_status == "resolved" and sub_file is not None:
                    _create_resolution(
                        result_index,
                        ImportResolution(
                            source_file=source_file,
                            module_specifier=sub_specifier,
                            imported_name=imported_name,
                            local_name=local_name,
                            module_file=sub_file,
                            target_file=sub_file,
                            status="resolved",
                            is_namespace_import=True,
                            start_line=start_line,
                            end_line=end_line,
                        ),
                    )
                    continue

            # The local module re-exports a symbol from an external package.
            if external_reexports:
                external_reexports = list(dict.fromkeys(external_reexports))

                _create_resolution(
                    result_index,
                    ImportResolution(
                        source_file=source_file,
                        module_specifier=module_specifier,
                        imported_name=imported_name,
                        local_name=local_name,
                        module_file=base_file,
                        target_file=base_file,
                        status="external",
                        reason="external_reexport",
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
                continue

           

            # The module exists, but its declaration isn't indexed.
            _create_resolution(
                result_index,
                ImportResolution(
                    source_file=source_file,
                    module_specifier=module_specifier,
                    imported_name=imported_name,
                    local_name=local_name,
                    module_file=base_file,
                    target_file=base_file,
                    status="resolved",
                    reason="declaration_not_indexed",
                    start_line=start_line,
                    end_line=end_line,
                ),
            )



# =========================================================================
# 3. Java
# =========================================================================


def _build_java_package_map(file_index: FileIndex) -> dict[str, list[str]]:
    """Map Java package name -> list of normalized file paths in that package."""
    packages: dict[str, list[str]] = defaultdict(list)
    for path, indexed_file in file_index.files_by_path.items():
        if indexed_file.language != "java":
            continue
        metadata = indexed_file.structure.get("metadata") or {}
        package = metadata.get("package") or ""
        packages[package].append(path)
    return packages


def _resolve_java_file_imports(
    *,
    result_index: ImportResolutionIndex,
    source_file: str,
    imports: list[Any],
    file_index: FileIndex,
    symbol_index: SymbolIndex,
    java_packages: dict[str, list[str]],
) -> None:
    for import_info in imports:
        import_data = _as_dict(import_info)
        module = import_data.get("module") or ""
        imported_name = import_data.get("name")
        metadata = import_data.get("metadata") or {}
        is_static = bool(metadata.get("is_static", False))
        is_wildcard = bool(metadata.get("is_wildcard", False)) or imported_name == "*"
        start_line = import_data.get("start_line")
        end_line = import_data.get("end_line")

        full_specifier = (
            f"{module}.{imported_name}"
            if module and imported_name
            else (module or imported_name or "")
        )

        # Wildcard import: `import com.example.service.*;` or `import static com.example.Util.*;`
        if is_wildcard:
            if is_static:
                class_matches = [
                    s
                    for s in symbol_index.find_by_qualified_name(module)
                    if s.kind == "class"
                ]
                if len(class_matches) == 1:
                    target_sym = class_matches[0]
                    _create_resolution(
                        result_index,
                        ImportResolution(
                            source_file=source_file,
                            module_specifier=module,
                            imported_name="*",
                            local_name="*",
                            module_file=target_sym.file_path,
                            target_file=target_sym.file_path,
                            target_symbol=target_sym,
                            status="resolved",
                            reason="static_wildcard_import",
                            is_namespace_import=True,
                            start_line=start_line,
                            end_line=end_line,
                        ),
                    )
                else:
                    _create_resolution(
                        result_index,
                        ImportResolution(
                            source_file=source_file,
                            module_specifier=module,
                            imported_name="*",
                            local_name="*",
                            status="external",
                            reason="external_java_import",
                            is_namespace_import=True,
                            start_line=start_line,
                            end_line=end_line,
                        ),
                    )
                continue

            if module in java_packages:
                _create_resolution(
                    result_index,
                    ImportResolution(
                        source_file=source_file,
                        module_specifier=module,
                        imported_name="*",
                        local_name="*",
                        status="resolved",
                        reason="wildcard_package_import",
                        is_namespace_import=True,
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
            else:
                _create_resolution(
                    result_index,
                    ImportResolution(
                        source_file=source_file,
                        module_specifier=module,
                        imported_name="*",
                        local_name="*",
                        status="external",
                        reason="external_java_import",
                        is_namespace_import=True,
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
            continue

        # Named import: `import com.example.User;` or `import static com.example.Util.add;`
        fqn = full_specifier
        matches = symbol_index.find_by_qualified_name(fqn)

        if len(matches) == 1:
            sym = matches[0]
            _create_resolution(
                result_index,
                ImportResolution(
                    source_file=source_file,
                    module_specifier=fqn,
                    imported_name=imported_name,
                    local_name=imported_name,
                    module_file=sym.file_path,
                    target_file=sym.file_path,
                    target_symbol=sym,
                    status="resolved",
                    start_line=start_line,
                    end_line=end_line,
                ),
            )
            continue

        if len(matches) > 1:
            # Static overloaded methods share a qualified_name inside the same file.
            files = {m.file_path for m in matches}
            if len(files) == 1:
                only_file = next(iter(files))
                _create_resolution(
                    result_index,
                    ImportResolution(
                        source_file=source_file,
                        module_specifier=fqn,
                        imported_name=imported_name,
                        local_name=imported_name,
                        module_file=only_file,
                        target_file=only_file,
                        status="ambiguous",
                        reason="multiple_matching_declarations",
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
            else:
                _create_resolution(
                    result_index,
                    ImportResolution(
                        source_file=source_file,
                        module_specifier=fqn,
                        imported_name=imported_name,
                        local_name=imported_name,
                        status="ambiguous",
                        reason="multiple_matching_declarations",
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
            continue

        # For static field/constant imports (`import static com.pkg.Const.MAX;`),
        # the enclosing class may be indexed even though the constant is not.
        if is_static and module:
            enclosing_classes = [
                s
                for s in symbol_index.find_by_qualified_name(module)
                if s.kind == "class"
            ]
            if len(enclosing_classes) == 1:
                cls_sym = enclosing_classes[0]
                _create_resolution(
                    result_index,
                    ImportResolution(
                        source_file=source_file,
                        module_specifier=fqn,
                        imported_name=imported_name,
                        local_name=imported_name,
                        module_file=cls_sym.file_path,
                        target_file=cls_sym.file_path,
                        status="resolved",
                        reason="declaration_not_indexed",
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
                continue

        _create_resolution(
            result_index,
            ImportResolution(
                source_file=source_file,
                module_specifier=fqn,
                imported_name=imported_name,
                local_name=imported_name,
                status="external",
                reason="external_java_import",
                start_line=start_line,
                end_line=end_line,
            ),
        )


# =========================================================================
# 4. C++
# =========================================================================


def _resolve_cpp_include(
    source_file: str,
    header_path: str,
    is_relative: bool,
    file_index: FileIndex,
) -> tuple[str | None, str, str | None]:
    if not header_path:
        return None, "unresolved", "missing_module_specifier"

    normalized_header = _normalize_path(header_path)

    # 1. For quoted includes (`#include "foo.h"`), check relative to source_file first.
    if is_relative:
        source_dir = posixpath.dirname(source_file)
        rel_candidate = _normalize_path(
            posixpath.join(source_dir, normalized_header)
        )
        if file_index.get(rel_candidate) is not None:
            return rel_candidate, "resolved", None

    # 2. Check common include roots (repo root, include/, src/).
    root_matches: list[str] = []
    for root in CPP_INCLUDE_ROOTS:
        candidate = (
            _normalize_path(posixpath.join(root, normalized_header))
            if root
            else normalized_header
        )
        if file_index.get(candidate) is not None and candidate not in root_matches:
            root_matches.append(candidate)

    if len(root_matches) == 1:
        return root_matches[0], "resolved", None
    if len(root_matches) > 1:
        return None, "ambiguous", "multiple_header_matches"

    # 3. Unique suffix match anywhere in the repo (handles custom `-I` paths).
    matched_path, suffix_status = _unique_suffix_match(
        file_index, normalized_header, language="cpp"
    )
    if suffix_status == "resolved" and matched_path is not None:
        return matched_path, "resolved", None
    if suffix_status == "ambiguous":
        return None, "ambiguous", "multiple_header_matches"

    # 4. Angle-bracket headers not in repo are system/third-party headers.
    if not is_relative:
        return None, "external", "system_header_include"

    return None, "unresolved", "header_file_not_found"


def _resolve_cpp_file_imports(
    *,
    result_index: ImportResolutionIndex,
    source_file: str,
    imports: list[Any],
    file_index: FileIndex,
) -> None:
    for import_info in imports:
        import_data = _as_dict(import_info)
        header_path = import_data.get("module") or ""
        is_relative = bool(import_data.get("is_relative", False))

        target_file, status, reason = _resolve_cpp_include(
            source_file,
            header_path,
            is_relative,
            file_index,
        )

        _create_resolution(
            result_index,
            ImportResolution(
                source_file=source_file,
                module_specifier=header_path,
                module_file=target_file,
                target_file=target_file,
                status=status,
                reason=reason,
                is_side_effect_import=True,
                start_line=import_data.get("start_line"),
                end_line=import_data.get("end_line"),
            ),
        )


# =========================================================================
# Public entry point
# =========================================================================


def resolve_imports(
    file_index: FileIndex,
    symbol_index: SymbolIndex,
) -> ImportResolutionIndex:
    """
    Resolve imports across all supported languages (JS/TS, Python, Java, C++).

    Uses the existing FileIndex and SymbolIndex without re-parsing source files.
    """
    result_index = ImportResolutionIndex()
    java_packages = _build_java_package_map(file_index)

    for indexed_file in file_index.files_by_path.values():
        language = indexed_file.language
        if language not in SUPPORTED_LANGUAGES:
            continue

        imports = _get_value(indexed_file.structure, "imports", []) or []
        if not imports:
            continue

        if language in JS_TS_LANGUAGES:
            _resolve_js_file_imports(
                result_index=result_index,
                source_file=indexed_file.file_path,
                imports=imports,
                file_index=file_index,
                symbol_index=symbol_index,
            )
        elif language == "python":
            _resolve_python_file_imports(
                result_index=result_index,
                source_file=indexed_file.file_path,
                imports=imports,
                file_index=file_index,
                symbol_index=symbol_index,
            )
        elif language == "java":
            _resolve_java_file_imports(
                result_index=result_index,
                source_file=indexed_file.file_path,
                imports=imports,
                file_index=file_index,
                symbol_index=symbol_index,
                java_packages=java_packages,
            )
        elif language == "cpp":
            _resolve_cpp_file_imports(
                result_index=result_index,
                source_file=indexed_file.file_path,
                imports=imports,
                file_index=file_index,
            )

    return result_index