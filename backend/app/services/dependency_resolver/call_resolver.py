
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


CALLABLE_KINDS = {
    "function",
    "method",
    "constructor",
    "arrow_function",
    "function_expression",
}


# JavaScript built-in objects whose methods should not be treated
# as unresolved repository function calls.
BUILTIN_OBJECTS = {
    "Array",
    "BigInt",
    "Boolean",
    "Date",
    "Error",
    "EvalError",
    "FinalizationRegistry",
    "Function",
    "Infinity",
    "Intl",
    "JSON",
    "Map",
    "Math",
    "NaN",
    "Number",
    "Object",
    "Promise",
    "Proxy",
    "Reflect",
    "RegExp",
    "Set",
    "String",
    "Symbol",
    "WeakMap",
    "WeakRef",
    "WeakSet",
    "console",
    "globalThis",
}

BUILTIN_FUNCTIONS = {
    "decodeURI",
    "decodeURIComponent",
    "encodeURI",
    "encodeURIComponent",
    "eval",
    "isFinite",
    "isNaN",
    "parseFloat",
    "parseInt",
    "setInterval",
    "setTimeout",
    "clearInterval",
    "clearTimeout",
    "queueMicrotask",
    "structuredClone",
}


@dataclass
class CallResolution:
    source_file: str
    function_name: str

    caller_name: str | None = None
    caller_symbol: Any | None = None

    object_name: str | None = None
    call_type: str | None = None
    expression: str | None = None

    target_file: str | None = None
    target_symbol: Any | None = None

    status: str = "unresolved"
    reason: str | None = None

    line: int | None = None
    start_byte: int | None = None
    end_byte: int | None = None


@dataclass
class CallResolutionIndex:
    resolutions: list[CallResolution] = field(default_factory=list)

    resolutions_by_source: dict[str, list[CallResolution]] = field(
        default_factory=lambda: defaultdict(list)
    )

    resolutions_by_target: dict[str, list[CallResolution]] = field(
        default_factory=lambda: defaultdict(list)
    )

    @property
    def total_calls(self) -> int:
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

    def find_from_file(self, file_path: str) -> list[CallResolution]:
        return list(self.resolutions_by_source.get(file_path, []))

    def find_to_file(self, file_path: str) -> list[CallResolution]:
        return list(self.resolutions_by_target.get(file_path, []))


def _get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)

    return getattr(value, key, default)


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value

    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)

    return {}


def _get_symbols(symbol_index: Any) -> list[Any]:
    return list(_get(symbol_index, "symbols", []) or [])


def _get_import_resolutions(import_index: Any) -> list[Any]:
    return list(_get(import_index, "resolutions", []) or [])


def _symbols_in_file(
    symbol_index: Any,
    file_path: str,
) -> list[Any]:
    return [
        symbol
        for symbol in _get_symbols(symbol_index)
        if _get(symbol, "file_path") == file_path
    ]


def _is_callable(symbol: Any) -> bool:
    return _get(symbol, "kind") in CALLABLE_KINDS


def _find_caller_symbol(
    symbol_index: Any,
    file_path: str,
    caller_name: str | None,
) -> Any | None:
    if not caller_name:
        return None

    candidates = [
        symbol
        for symbol in _symbols_in_file(symbol_index, file_path)
        if _is_callable(symbol)
        and (
            _get(symbol, "qualified_name") == caller_name
            or _get(symbol, "name") == caller_name
        )
    ]

    return candidates[0] if len(candidates) == 1 else None


def _find_import_binding(
    import_index: Any,
    source_file: str,
    local_name: str,
) -> Any | None:
    matches = [
        resolution
        for resolution in _get_import_resolutions(import_index)
        if _get(resolution, "source_file") == source_file
        and _get(resolution, "local_name") == local_name
    ]

    return matches[0] if len(matches) == 1 else None


def _find_namespace_binding(
    import_index: Any,
    source_file: str,
    namespace_name: str,
) -> Any | None:
    matches = [
        resolution
        for resolution in _get_import_resolutions(import_index)
        if _get(resolution, "source_file") == source_file
        and _get(resolution, "local_name") == namespace_name
        and (
            _get(resolution, "is_namespace_import", False)
            or _get(resolution, "is_namespace", False)
            or _get(resolution, "imported_name") in {"*", "namespace"}
        )
    ]

    return matches[0] if len(matches) == 1 else None


def _find_symbol_by_name(
    symbol_index: Any,
    file_path: str,
    name: str,
) -> list[Any]:
    return [
        symbol
        for symbol in _symbols_in_file(symbol_index, file_path)
        if _get(symbol, "name") == name
        and _is_callable(symbol)
    ]


def _find_method(
    symbol_index: Any,
    class_symbol: Any,
    method_name: str,
) -> list[Any]:
    class_qualified_name = _get(class_symbol, "qualified_name")
    class_file = _get(class_symbol, "file_path")

    return [
        symbol
        for symbol in _symbols_in_file(symbol_index, class_file)
        if _is_callable(symbol)
        and _get(symbol, "name") == method_name
        and _get(symbol, "parent_qualified_name") == class_qualified_name
    ]


def _find_target_from_import(
    symbol_index: Any,
    binding: Any,
) -> tuple[str | None, Any | None, str]:
    """
    Resolve the declaration behind an imported binding.

    A successfully resolved import does not guarantee that its
    declaration is indexed as a function or class.

    In that case, preserve the provider file and return
    declaration_not_indexed instead of incorrectly treating the
    import itself as unresolved.
    """

    status = _get(binding, "status")

    target_file = (
        _get(binding, "target_file")
        or _get(binding, "module_file")
    )

    target_symbol = _get(binding, "target_symbol")

    if status == "external":
        return None, None, "external"

    if status != "resolved":
        return target_file, None, status or "unresolved"

    # ImportResolution may already contain an IndexedSymbol.
    if target_symbol is not None and not isinstance(target_symbol, str):
        return target_file, target_symbol, "resolved"

    # Resolve using the export's local declaration name.
    target_export = _get(binding, "target_export")

    if isinstance(target_symbol, str):
        symbol_name = target_symbol
    else:
        symbol_name = (
            _get(target_export, "local_name")
            or _get(target_export, "exported_name")
        )

    if not target_file or not symbol_name:
        return target_file, None, "declaration_not_indexed"

    matches = [
        symbol
        for symbol in _symbols_in_file(symbol_index, target_file)
        if _get(symbol, "name") == symbol_name
    ]

    if len(matches) == 1:
        return target_file, matches[0], "resolved"

    if len(matches) > 1:
        return target_file, None, "ambiguous"

    return target_file, None, "declaration_not_indexed"


def _create_resolution(
    result: CallResolutionIndex,
    resolution: CallResolution,
) -> None:
    result.resolutions.append(resolution)

    result.resolutions_by_source[
        resolution.source_file
    ].append(resolution)

    if resolution.target_file:
        result.resolutions_by_target[
            resolution.target_file
        ].append(resolution)


def _resolve_one_call(
    *,
    source_file: str,
    call: dict[str, Any],
    symbol_index: Any,
    import_index: Any,
) -> CallResolution:

    function_name = (
        call.get("function")
        or call.get("function_name")
        or call.get("name")
    )

    object_name = call.get("object")
    caller_name = call.get("caller")

    resolution = CallResolution(
        source_file=source_file,
        function_name=function_name or "<unknown>",
        caller_name=caller_name,
        caller_symbol=_find_caller_symbol(
            symbol_index,
            source_file,
            caller_name,
        ),
        object_name=object_name,
        call_type=call.get("call_type"),
        expression=call.get("expression"),
        line=call.get("line"),
        start_byte=call.get("start_byte"),
        end_byte=call.get("end_byte"),
    )

    if not function_name:
        resolution.reason = "call_name_missing"
        return resolution

    # ---------------------------------------------------------
    # 1. Built-in object method calls: Date.now(), Math.max()
    # ---------------------------------------------------------

    if object_name in BUILTIN_OBJECTS:
        resolution.status = "external"
        resolution.reason = "builtin_method_call"
        return resolution

    # ---------------------------------------------------------
    # 2. Namespace imports: utils.format()
    # ---------------------------------------------------------

    if object_name:
        namespace_binding = _find_namespace_binding(
            import_index,
            source_file,
            object_name,
        )

        if namespace_binding:
            binding_status = _get(namespace_binding, "status")

            target_file = (
                _get(namespace_binding, "target_file")
                or _get(namespace_binding, "module_file")
            )

            if binding_status == "external":
                resolution.status = "external"
                resolution.reason = "external_namespace_import"
                return resolution

            if binding_status != "resolved" or not target_file:
                resolution.target_file = target_file
                resolution.reason = (
                    f"namespace_import_{binding_status or 'unresolved'}"
                )
                return resolution

            matches = _find_symbol_by_name(
                symbol_index,
                target_file,
                function_name,
            )

            resolution.target_file = target_file

            if len(matches) == 1:
                resolution.target_symbol = matches[0]
                resolution.status = "resolved"
            elif len(matches) > 1:
                resolution.status = "ambiguous"
                resolution.reason = "multiple_namespace_call_targets"
            else:
                resolution.reason = "namespace_member_not_found"

            return resolution

        # -----------------------------------------------------
        # 3. Imported object/class methods: User.findOne()
        # -----------------------------------------------------

        import_binding = _find_import_binding(
            import_index,
            source_file,
            object_name,
        )

        if import_binding:
            target_file, imported_symbol, binding_status = (
                _find_target_from_import(
                    symbol_index,
                    import_binding,
                )
            )

            resolution.target_file = target_file

            if binding_status == "external":
                resolution.status = "external"
                resolution.reason = "external_imported_receiver"
                return resolution

            if binding_status == "ambiguous":
                resolution.status = "ambiguous"
                resolution.reason = "ambiguous_imported_receiver"
                return resolution

            if binding_status != "resolved":
                resolution.reason = (
                    f"imported_receiver_{binding_status}"
                )
                return resolution

            if _get(imported_symbol, "kind") != "class":
                # Example: User is a Mongoose model variable.
                # Its provider is known, but its methods are not
                # necessarily represented as class methods.
                resolution.reason = "imported_receiver_not_indexed_as_class"
                return resolution

            matches = _find_method(
                symbol_index,
                imported_symbol,
                function_name,
            )

            if len(matches) == 1:
                resolution.target_symbol = matches[0]
                resolution.status = "resolved"
            elif len(matches) > 1:
                resolution.status = "ambiguous"
                resolution.reason = "multiple_class_method_matches"
            else:
                resolution.reason = "class_method_not_found"

            return resolution

        # We do not guess the type of arbitrary receivers.
        resolution.reason = "unknown_method_receiver"
        return resolution

    # ---------------------------------------------------------
    # 4. Built-in global function calls: parseInt(), setTimeout()
    # ---------------------------------------------------------

    if function_name in BUILTIN_FUNCTIONS:
        resolution.status = "external"
        resolution.reason = "builtin_function_call"
        return resolution

    # ---------------------------------------------------------
    # 5. Imported direct function calls: sendEmail()
    # ---------------------------------------------------------

    import_binding = _find_import_binding(
        import_index,
        source_file,
        function_name,
    )

    if import_binding:
        target_file, imported_symbol, binding_status = (
            _find_target_from_import(
                symbol_index,
                import_binding,
            )
        )

        resolution.target_file = target_file

        if binding_status == "external":
            resolution.status = "external"
            resolution.reason = "external_import"

        elif binding_status == "ambiguous":
            resolution.status = "ambiguous"
            resolution.reason = "ambiguous_import_target"

        elif binding_status != "resolved":
            resolution.reason = f"import_{binding_status}"

        elif imported_symbol and _is_callable(imported_symbol):
            resolution.target_symbol = imported_symbol
            resolution.status = "resolved"

        else:
            resolution.reason = "imported_declaration_not_indexed"

        return resolution

    # ---------------------------------------------------------
    # 6. Same-file function calls
    # ---------------------------------------------------------

    matches = _find_symbol_by_name(
        symbol_index,
        source_file,
        function_name,
    )

    if len(matches) == 1:
        resolution.target_file = source_file
        resolution.target_symbol = matches[0]
        resolution.status = "resolved"

    elif len(matches) > 1:
        resolution.target_file = source_file
        resolution.status = "ambiguous"
        resolution.reason = "multiple_same_file_call_targets"

    else:
        resolution.reason = "function_definition_not_found"

    return resolution


def resolve_calls(
    file_index: Any,
    symbol_index: Any,
    import_index: Any,
) -> CallResolutionIndex:
    """
    Resolve function calls using extracted CodeStructure and indexes.

    file_index supplies each file's extracted structure.
    symbol_index identifies indexed declarations.
    import_index maps imported local names to their providers.

    This resolver does not guess method targets when the receiver
    declaration or method definition cannot be identified.
    """

    result = CallResolutionIndex()

    indexed_files = _get(file_index, "files_by_path", {})

    for file_path, indexed_file in indexed_files.items():
        structure = _as_dict(
            _get(indexed_file, "structure", {})
        )

        calls = structure.get("function_calls", []) or []

        for raw_call in calls:
            call = _as_dict(raw_call)

            resolution = _resolve_one_call(
                source_file=file_path,
                call=call,
                symbol_index=symbol_index,
                import_index=import_index,
            )

            _create_resolution(result, resolution)

    return result
