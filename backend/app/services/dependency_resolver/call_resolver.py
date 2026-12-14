from __future__ import annotations

import posixpath
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any


CALLABLE_KINDS = {
    "function", "method", "constructor", "arrow_function", "function_expression",
}

EXTENSION_TO_LANGUAGE = {
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript",
    ".cjs": "javascript", ".ts": "typescript", ".tsx": "typescript",
    ".mts": "typescript", ".cts": "typescript", ".py": "python",
    ".java": "java", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp",
    ".c": "cpp", ".h": "cpp", ".hpp": "cpp", ".hh": "cpp", ".hxx": "cpp",
    ".inl": "cpp",
}

LANGUAGE_ALIASES = {
    "js": "javascript", "jsx": "javascript", "ts": "typescript",
    "tsx": "typescript", "py": "python", "c": "cpp", "c++": "cpp",
    "cxx": "cpp", "cc": "cpp",
}

JS_BUILTIN_OBJECTS = {
    "Array", "BigInt", "Boolean", "Date", "Error", "EvalError",
    "FinalizationRegistry", "Function", "Infinity", "Intl", "JSON",
    "Map", "Math", "NaN", "Number", "Object", "Promise", "Proxy",
    "Reflect", "RegExp", "Set", "String", "Symbol", "WeakMap",
    "WeakRef", "WeakSet", "console", "globalThis",
}

JS_BUILTIN_FUNCTIONS = {
    "decodeURI", "decodeURIComponent", "encodeURI", "encodeURIComponent",
    "eval", "isFinite", "isNaN", "parseFloat", "parseInt",
    "setInterval", "setTimeout", "clearInterval", "clearTimeout",
    "queueMicrotask", "structuredClone",
}

PYTHON_BUILTINS = {
    "abs", "all", "any", "ascii", "bin", "bool", "breakpoint", "bytearray",
    "bytes", "callable", "chr", "classmethod", "compile", "complex",
    "delattr", "dict", "dir", "divmod", "enumerate", "eval", "exec",
    "filter", "float", "format", "frozenset", "getattr", "globals",
    "hasattr", "hash", "help", "hex", "id", "input", "int", "isinstance",
    "issubclass", "iter", "len", "list", "locals", "map", "max",
    "memoryview", "min", "next", "object", "oct", "open", "ord", "pow",
    "print", "property", "range", "repr", "reversed", "round", "set",
    "setattr", "slice", "sorted", "staticmethod", "str", "sum", "super",
    "tuple", "type", "vars", "zip", "__import__", "Exception",
    "ValueError", "TypeError", "KeyError", "IndexError", "AttributeError",
    "RuntimeError", "NotImplementedError", "OSError", "IOError",
    "FileNotFoundError", "AssertionError", "StopIteration",
}

JAVA_BUILTIN_OBJECTS = {
    "System", "System.out", "System.err", "Math", "Arrays", "Collections",
    "Objects", "Optional", "String", "Integer", "Long", "Double", "Float",
    "Boolean", "Character", "Byte", "Short", "Number", "Void", "Enum",
    "Record", "List", "Map", "Set", "Stream", "Thread", "Runnable",
    "Runtime", "Process", "Files", "Paths", "Path", "StringBuilder",
    "StringBuffer", "CharSequence", "Comparable", "Collectors", "Comparator",
    "UUID", "Instant", "LocalDate", "LocalDateTime", "Object", "Class",
    "AutoCloseable", "Iterable", "Iterator", "Collection", "Queue", "Deque",
    "Throwable", "Error", "AssertionError", "Exception", "RuntimeException",
    "IllegalArgumentException", "IllegalStateException", "NullPointerException",
    "IndexOutOfBoundsException", "ArrayIndexOutOfBoundsException",
    "UnsupportedOperationException", "NumberFormatException",
    "ClassCastException", "SecurityException", "ArithmeticException",
    "InterruptedException", "CloneNotSupportedException",
}

JAVA_GENERIC_UNWRAP_METHODS: dict[str, set[str]] = {
    "Optional": {"get", "orElse", "orElseGet", "orElseThrow"},
    "List": {"get", "getFirst", "getLast", "remove"},
    "ArrayList": {"get", "getFirst", "getLast", "remove"},
    "LinkedList": {"get", "getFirst", "getLast", "remove", "peek", "poll"},
    "Iterator": {"next"},
    "Page": {"getContent"},
}

JAVA_PRIMITIVE_BOX_MAP = {
    "int": "Integer",
    "long": "Long",
    "double": "Double",
    "float": "Float",
    "boolean": "Boolean",
    "char": "Character",
    "byte": "Byte",
    "short": "Short",
}

CPP_BUILTIN_FUNCTIONS = {
    "printf", "fprintf", "sprintf", "snprintf", "scanf", "sscanf",
    "malloc", "calloc", "realloc", "free", "memcpy", "memmove", "memset",
    "memcmp", "strlen", "strcmp", "strncmp", "strcpy", "strncpy",
    "exit", "abort", "assert", "sizeof", "move", "forward",
    "make_shared", "make_unique", "swap", "min", "max", "sort",
}

SELF_RECEIVERS = {
    "python": {"self", "cls"},
    "java": {"this", "super"},
    "cpp": {"this"},
    "javascript": {"this", "super"},
    "typescript": {"this", "super"},
}

_GENERIC_ARGS_RE = re.compile(r"<.*>")
_FIRST_GENERIC_ARG_RE = re.compile(r"<([^<>]+)>")
_JAVA_NEW_EXPR_RE = re.compile(r"^\s*new\s+([A-Za-z_][\w.$]*)")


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


@dataclass
class _StructureContext:
    classes_by_qname: dict[str, list[tuple[str, dict[str, Any]]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    methods_by_file_and_qname: dict[tuple[str, str], list[dict[str, Any]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    packages_by_file: dict[str, str] = field(default_factory=dict)
    has_external_static_wildcard: dict[str, bool] = field(default_factory=dict)
    cpp_transitive_includes: dict[str, list[str]] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Generic access and indexing helpers
# ---------------------------------------------------------------------------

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


def _metadata(value: Any) -> dict[str, Any]:
    metadata = _get(value, "metadata", {}) or {}
    return _as_dict(metadata)


def _structural_value(value: Any, key: str, default: Any = None) -> Any:
    direct = _get(value, key)
    if direct is not None:
        return direct
    return _metadata(value).get(key, default)


def _normalize_language(
    language: str | None,
    file_path: str = "",
    structure: dict[str, Any] | None = None,
) -> str:
    raw = language or (structure.get("language") if structure else "") or ""
    normalized = str(raw).strip().lower()
    if normalized:
        return LANGUAGE_ALIASES.get(normalized, normalized)
    ext = posixpath.splitext(file_path)[1].lower()
    return EXTENSION_TO_LANGUAGE.get(ext, "")


def _build_structure_context(
    file_index: Any,
    import_index: Any,
) -> _StructureContext:
    ctx = _StructureContext()
    indexed_files = _get(file_index, "files_by_path", {}) or {}

    def register_class(file_path: str, raw_cls: Any) -> None:
        cls_dict = _as_dict(raw_cls)
        qname = cls_dict.get("qualified_name") or cls_dict.get("name")
        if qname:
            ctx.classes_by_qname[qname].append((file_path, cls_dict))

        for raw_method in cls_dict.get("methods") or []:
            method_dict = _as_dict(raw_method)
            m_qname = method_dict.get("qualified_name") or method_dict.get("name")
            if m_qname:
                merged = dict(method_dict)
                method_metadata = _as_dict(method_dict.get("metadata") or {})
                for key in (
                    "parameters", "local_variables", "fields", "return_type",
                    "type", "bases",
                ):
                    if key not in merged and key in method_metadata:
                        merged[key] = method_metadata[key]
                ctx.methods_by_file_and_qname[(file_path, m_qname)].append(merged)

        for nested in cls_dict.get("nested_classes") or []:
            register_class(file_path, nested)

    for file_path, indexed_file in indexed_files.items():
        structure = _as_dict(_get(indexed_file, "structure", {}))
        metadata = _as_dict(structure.get("metadata") or {})
        if metadata.get("package"):
            ctx.packages_by_file[file_path] = metadata["package"]
        for raw_cls in structure.get("classes") or []:
            register_class(file_path, raw_cls)

        raw_imports = structure.get("imports") or []
        static_wildcards = {
            _as_dict(imp).get("module")
            for imp in raw_imports
            if (_as_dict(imp).get("metadata") or {}).get("is_static")
            and (
                (_as_dict(imp).get("metadata") or {}).get("is_wildcard")
                or _as_dict(imp).get("name") == "*"
            )
        }
        if static_wildcards:
            file_imp_res = _imports_from_file(import_index, file_path)
            ctx.has_external_static_wildcard[file_path] = any(
                _get(r, "status") == "external"
                and _get(r, "module_specifier") in static_wildcards
                for r in file_imp_res
            )

    return ctx


def _symbols_in_file(symbol_index: Any, file_path: str) -> list[Any]:
    if hasattr(symbol_index, "find_in_file"):
        return symbol_index.find_in_file(file_path)
    return [
        s for s in (_get(symbol_index, "symbols", []) or [])
        if _get(s, "file_path") == file_path
    ]


def _symbols_by_qualified_name(symbol_index: Any, qualified_name: str) -> list[Any]:
    if hasattr(symbol_index, "find_by_qualified_name"):
        return symbol_index.find_by_qualified_name(qualified_name)
    return [
        s for s in (_get(symbol_index, "symbols", []) or [])
        if _get(s, "qualified_name") == qualified_name
    ]


def _imports_from_file(import_index: Any, source_file: str) -> list[Any]:
    if hasattr(import_index, "find_from_file"):
        return import_index.find_from_file(source_file)
    return [
        r for r in (_get(import_index, "resolutions", []) or [])
        if _get(r, "source_file") == source_file
    ]


def _is_callable(symbol: Any) -> bool:
    return _get(symbol, "kind") in CALLABLE_KINDS


def _is_callable_or_class(symbol: Any) -> bool:
    return _is_callable(symbol) or _get(symbol, "kind") == "class"


def _strip_type_args(name: str) -> str:
    cleaned = _GENERIC_ARGS_RE.sub("", name).strip()
    while cleaned.endswith("[]"):
        cleaned = cleaned[:-2].strip()
    if cleaned.endswith("..."):
        cleaned = cleaned[:-3].strip()
    return cleaned


def _extract_first_generic_arg(type_name: str) -> str | None:
    match = _FIRST_GENERIC_ARG_RE.search(type_name)
    if not match:
        return None
    inner = match.group(1).split(",", 1)[0].strip()
    if inner in {"?", "*"} or inner.startswith("? "):
        return None
    return inner


def _normalize_java_type_for_match(type_name: str | None) -> str | None:
    if not type_name:
        return None
    clean = _strip_type_args(type_name)
    if "." in clean:
        clean = clean.rsplit(".", 1)[-1]
    return JAVA_PRIMITIVE_BOX_MAP.get(clean, clean)


def _find_caller_symbol(
    symbol_index: Any,
    file_path: str,
    caller_name: str | None,
    call_line: int | None = None,
) -> Any | None:
    if not caller_name:
        return None
    in_file = _symbols_in_file(symbol_index, file_path)
    exact = [
        s for s in in_file
        if _is_callable(s) and _get(s, "qualified_name") == caller_name
    ]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1 and call_line is not None:
        in_range = [
            s for s in exact
            if (_get(s, "start_line") or 0) <= call_line <= (_get(s, "end_line") or 10**9)
        ]
        if len(in_range) == 1:
            return in_range[0]

    by_name = [
        s for s in in_file
        if _is_callable(s) and _get(s, "name") == caller_name
    ]
    if len(by_name) == 1:
        return by_name[0]
    if len(by_name) > 1 and call_line is not None:
        in_range = [
            s for s in by_name
            if (_get(s, "start_line") or 0) <= call_line <= (_get(s, "end_line") or 10**9)
        ]
        if len(in_range) == 1:
            return in_range[0]
    return None


def _find_caller_method_dict(
    ctx: _StructureContext,
    source_file: str,
    caller_symbol: Any | None,
    call_line: int | None = None,
) -> dict[str, Any] | None:
    if not caller_symbol:
        return None
    caller_qname = _get(caller_symbol, "qualified_name")
    if not caller_qname:
        return None
    candidates = ctx.methods_by_file_and_qname.get((source_file, caller_qname), [])
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    sym_start = _get(caller_symbol, "start_line")
    if sym_start is not None:
        for cand in candidates:
            if cand.get("start_line") == sym_start:
                return cand
    if call_line is not None:
        for cand in candidates:
            if (cand.get("start_line") or 0) <= call_line <= (cand.get("end_line") or 10**9):
                return cand
    return candidates[0]


def _find_import_binding(file_imports: list[Any], local_name: str) -> Any | None:
    matches = [
        r for r in file_imports
        if _get(r, "local_name") == local_name
    ]
    return matches[0] if len(matches) == 1 else None


def _find_java_import_binding(
    file_imports: list[Any],
    type_name: str,
) -> Any | None:
    simple_name = type_name.rsplit(".", 1)[-1]
    matches = []
    for binding in file_imports:
        local_name = _get(binding, "local_name")
        imported_name = _get(binding, "imported_name")
        module_specifier = _get(binding, "module_specifier") or ""

        if local_name == simple_name or imported_name == simple_name:
            matches.append(binding)
        elif (
            module_specifier
            and module_specifier.rsplit(".", 1)[-1] == simple_name
        ):
            matches.append(binding)

    unique = {id(item): item for item in matches}
    return next(iter(unique.values())) if len(unique) == 1 else None


def _find_namespace_binding(
    file_imports: list[Any],
    namespace_name: str,
) -> Any | None:
    matches = [
        r for r in file_imports
        if _get(r, "local_name") == namespace_name
        and (
            _get(r, "is_namespace_import", False)
            or _get(r, "is_namespace", False)
            or _get(r, "imported_name") in {"*", "namespace"}
        )
    ]
    return matches[0] if len(matches) == 1 else None


def _find_python_namespace_bindings(
    file_imports: list[Any],
    object_name: str,
) -> list[Any]:
    matches = []
    for binding in file_imports:
        is_namespace = (
            _get(binding, "is_namespace_import", False)
            or _get(binding, "is_namespace", False)
            or _get(binding, "imported_name") in {"*", "namespace"}
        )
        if not is_namespace:
            continue

        local_name = _get(binding, "local_name")
        module_specifier = _get(binding, "module_specifier") or ""

        if local_name == object_name:
            matches.append(binding)
        elif (
            module_specifier
            and local_name == module_specifier.split(".", 1)[0]
            and object_name == module_specifier
        ):
            matches.append(binding)

    return matches


def _find_symbol_by_name(
    symbol_index: Any,
    file_path: str,
    name: str,
    *,
    allow_class: bool = False,
) -> list[Any]:
    predicate = _is_callable_or_class if allow_class else _is_callable
    return [
        s for s in _symbols_in_file(symbol_index, file_path)
        if _get(s, "name") == name and predicate(s)
    ]


def _find_method_on_class(
    symbol_index: Any,
    class_file: str,
    class_qualified_name: str,
    method_name: str,
) -> list[Any]:
    return [
        s for s in _symbols_in_file(symbol_index, class_file)
        if _is_callable(s)
        and _get(s, "name") == method_name
        and _get(s, "parent_qualified_name") == class_qualified_name
    ]


def _find_target_from_import(
    symbol_index: Any,
    binding: Any,
) -> tuple[str | None, Any | None, str]:
    status = _get(binding, "status")
    target_file = _get(binding, "target_file") or _get(binding, "module_file")
    target_symbol = _get(binding, "target_symbol")

    if status == "external":
        return None, None, "external"
    if status != "resolved":
        return target_file, None, status or "unresolved"

    if target_symbol is not None and not isinstance(target_symbol, str):
        return target_file, target_symbol, "resolved"

    target_export = _get(binding, "target_export")
    if isinstance(target_symbol, str):
        symbol_name = target_symbol
    else:
        symbol_name = (
            _get(target_export, "local_name")
            or _get(target_export, "exported_name")
            or _get(binding, "imported_name")
        )

    if not target_file or not symbol_name:
        return target_file, None, "declaration_not_indexed"

    matches = [
        s for s in _symbols_in_file(symbol_index, target_file)
        if _get(s, "name") == symbol_name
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
    result.resolutions_by_source[resolution.source_file].append(resolution)
    if resolution.target_file:
        result.resolutions_by_target[resolution.target_file].append(resolution)


def _is_builtin_object(language: str, object_name: str) -> bool:
    if language in {"javascript", "typescript"}:
        return object_name in JS_BUILTIN_OBJECTS
    if language == "java":
        return object_name in JAVA_BUILTIN_OBJECTS
    if language == "cpp":
        return object_name.startswith("std::")
    return False


def _is_builtin_function(language: str, function_name: str) -> bool:
    if language in {"javascript", "typescript"}:
        return function_name in JS_BUILTIN_FUNCTIONS
    if language == "python":
        return function_name in PYTHON_BUILTINS
    if language == "cpp":
        return (
            function_name in CPP_BUILTIN_FUNCTIONS
            or function_name.startswith("std::")
        )
    return False


# ---------------------------------------------------------------------------
# Java type, field, overload, inheritance, and chain resolution
# ---------------------------------------------------------------------------

def _resolve_java_type_symbol(
    *,
    type_name: str,
    context_file: str,
    package: str,
    file_imports: list[Any],
    symbol_index: Any,
) -> tuple[Any | None, str, str | None]:
    clean_name = _strip_type_args(type_name)
    if not clean_name or clean_name == "var":
        return None, "unresolved", "unresolvable_type"

    binding = _find_java_import_binding(file_imports, clean_name)
    if binding is not None:
        _, symbol, status = _find_target_from_import(symbol_index, binding)
        if status == "external":
            return None, "external", "external_typed_receiver"
        if status == "ambiguous":
            return None, "ambiguous", "ambiguous_typed_receiver"
        if status == "resolved" and symbol is not None:
            if _get(symbol, "kind") == "class":
                return symbol, "resolved", None
            return None, "unresolved", "imported_type_not_a_class"
        return None, "unresolved", f"typed_receiver_{status}"

    if "." in clean_name:
        fqn_matches = [
            s for s in _symbols_by_qualified_name(symbol_index, clean_name)
            if _get(s, "kind") == "class"
        ]
        if len(fqn_matches) == 1:
            return fqn_matches[0], "resolved", None
        if len(fqn_matches) > 1:
            return None, "ambiguous", "ambiguous_typed_receiver"

    fqn = f"{package}.{clean_name}" if package else clean_name
    package_matches = [
        s for s in _symbols_by_qualified_name(symbol_index, fqn)
        if _get(s, "kind") == "class"
    ]
    if len(package_matches) == 1:
        return package_matches[0], "resolved", None
    if len(package_matches) > 1:
        return None, "ambiguous", "ambiguous_typed_receiver"

    wildcard_matches = []
    has_external_pkg_wildcard = False
    for imp in file_imports:
        if _get(imp, "reason") == "wildcard_package_import":
            imported_package = _get(imp, "module_specifier")
            if imported_package:
                wildcard_matches.extend(
                    s for s in _symbols_by_qualified_name(
                        symbol_index, f"{imported_package}.{clean_name}"
                    )
                    if _get(s, "kind") == "class"
                )
        elif (
            _get(imp, "status") == "external"
            and _get(imp, "is_namespace_import", False)
            and _get(imp, "imported_name") == "*"
        ):
            has_external_pkg_wildcard = True

    if len(wildcard_matches) == 1:
        return wildcard_matches[0], "resolved", None
    if len(wildcard_matches) > 1:
        return None, "ambiguous", "multiple_wildcard_type_targets"

    if clean_name in JAVA_BUILTIN_OBJECTS:
        return None, "external", "builtin_typed_receiver"

    if has_external_pkg_wildcard and clean_name[0].isupper():
        return None, "external", "external_wildcard_type"

    if clean_name.startswith(("java.", "javax.", "jakarta.", "org.", "com.")):
        return None, "external", "external_typed_receiver"

    return None, "unresolved", "receiver_type_not_found"


def _match_symbol_to_method_dict(
    symbol: Any,
    method_dicts: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not method_dicts:
        return None
    if len(method_dicts) == 1:
        return method_dicts[0]
    sym_start = _get(symbol, "start_line")
    if sym_start is not None:
        for md in method_dicts:
            if md.get("start_line") == sym_start:
                return md
    return None


def _method_parameters(
    symbol: Any,
    class_file: str,
    ctx: _StructureContext,
) -> list[dict[str, Any]] | None:
    params = _structural_value(symbol, "parameters")
    if params is not None:
        return [_as_dict(p) for p in params]
    qname = _get(symbol, "qualified_name") or _get(symbol, "name")
    if qname:
        md = _match_symbol_to_method_dict(
            symbol, ctx.methods_by_file_and_qname.get((class_file, qname), [])
        )
        if md is not None and md.get("parameters") is not None:
            return [_as_dict(p) for p in md["parameters"]]
    return None


def _method_return_type(
    symbol: Any,
    ctx: _StructureContext,
) -> str | None:
    ret = _structural_value(symbol, "return_type")
    if ret:
        return ret
    file_path = _get(symbol, "file_path")
    qname = _get(symbol, "qualified_name") or _get(symbol, "name")
    if file_path and qname:
        md = _match_symbol_to_method_dict(
            symbol, ctx.methods_by_file_and_qname.get((file_path, qname), [])
        )
        if md:
            return md.get("return_type") or _as_dict(md.get("metadata") or {}).get("return_type")
    return None


def _disambiguate_java_overloads(
    *,
    candidates: list[Any],
    class_file: str,
    arg_count: int | None,
    arg_hints: list[dict[str, Any]] | None,
    source_file: str,
    caller_symbol: Any | None,
    call_line: int | None,
    symbol_index: Any,
    import_index: Any,
    ctx: _StructureContext,
) -> list[Any]:
    if len(candidates) <= 1 or arg_count is None:
        return candidates

    paired: list[tuple[Any, list[dict[str, Any]]]] = []
    for sym in candidates:
        raw_params = _method_parameters(sym, class_file, ctx)
        if raw_params is None:
            return candidates
        params = [p for p in raw_params if p.get("kind") != "receiver"]
        paired.append((sym, params))

    arity_matches: list[tuple[Any, list[dict[str, Any]]]] = []
    for sym, params in paired:
        has_varargs = bool(params and params[-1].get("kind") == "rest")
        if has_varargs:
            if arg_count >= len(params) - 1:
                arity_matches.append((sym, params))
        elif len(params) == arg_count:
            arity_matches.append((sym, params))

    if len(arity_matches) == 1:
        return [arity_matches[0][0]]
    if not arity_matches:
        return candidates

    if not arg_hints or len(arg_hints) != arg_count:
        return [sym for sym, _ in arity_matches]

    resolved_hint_types: list[str | None] = []
    for hint in arg_hints:
        h_kind = hint.get("kind")
        if h_kind in {"literal", "constructor"}:
            t = hint.get("type")
            resolved_hint_types.append(
                None if t == "null" else _normalize_java_type_for_match(t)
            )
        elif h_kind == "identifier" and hint.get("name"):
            var_type, _ = _lookup_java_receiver_type(
                receiver_name=hint["name"],
                source_file=source_file,
                caller_symbol=caller_symbol,
                call_line=call_line,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
            )
            resolved_hint_types.append(_normalize_java_type_for_match(var_type))
        else:
            resolved_hint_types.append(None)

    if not any(resolved_hint_types):
        return [sym for sym, _ in arity_matches]

    type_matches: list[Any] = []
    for sym, params in arity_matches:
        compatible = True
        for idx, hint_type in enumerate(resolved_hint_types):
            if not hint_type or idx >= len(params):
                continue
            param_type = _normalize_java_type_for_match(
                params[idx].get("annotation") or params[idx].get("type")
            )
            if param_type and param_type != "Object" and param_type != hint_type:
                compatible = False
                break
        if compatible:
            type_matches.append(sym)

    return type_matches if type_matches else [sym for sym, _ in arity_matches]


def _find_java_method_with_inheritance(
    *,
    class_file: str,
    class_qname: str,
    method_name: str,
    symbol_index: Any,
    import_index: Any,
    ctx: _StructureContext,
    arg_count: int | None = None,
    arg_hints: list[dict[str, Any]] | None = None,
    source_file: str = "",
    caller_symbol: Any | None = None,
    call_line: int | None = None,
    skip_self: bool = False,
    visited: set[str] | None = None,
) -> tuple[str | None, Any | None, str, str | None]:
    if visited is None:
        visited = set()
    if class_qname in visited:
        return None, None, "unresolved", "inheritance_cycle"
    visited.add(class_qname)

    if not skip_self:
        direct = _find_method_on_class(
            symbol_index, class_file, class_qname, method_name
        )
        if len(direct) > 1:
            direct = _disambiguate_java_overloads(
                candidates=direct,
                class_file=class_file,
                arg_count=arg_count,
                arg_hints=arg_hints,
                source_file=source_file or class_file,
                caller_symbol=caller_symbol,
                call_line=call_line,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
            )
        if len(direct) == 1:
            return class_file, direct[0], "resolved", None
        if len(direct) > 1:
            return class_file, None, "ambiguous", "multiple_class_method_matches"

    class_entries = ctx.classes_by_qname.get(class_qname, [])
    cls_dict = next(
        (item for path, item in class_entries if path == class_file), None
    )
    if cls_dict is None and len(class_entries) == 1:
        cls_dict = class_entries[0][1]
    if not cls_dict:
        return None, None, "unresolved", "class_method_not_found"

    found = []
    has_external_base = False
    cls_imports = _imports_from_file(import_index, class_file)
    cls_package = ctx.packages_by_file.get(class_file, "")

    for base_name in cls_dict.get("bases") or []:
        base_symbol, base_status, _ = _resolve_java_type_symbol(
            type_name=base_name,
            context_file=class_file,
            package=cls_package,
            file_imports=cls_imports,
            symbol_index=symbol_index,
        )
        if base_status == "external":
            has_external_base = True
            continue
        if base_status != "resolved" or base_symbol is None:
            continue

        base_file, base_method, status, reason = (
            _find_java_method_with_inheritance(
                class_file=_get(base_symbol, "file_path"),
                class_qname=_get(base_symbol, "qualified_name"),
                method_name=method_name,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
                arg_count=arg_count,
                arg_hints=arg_hints,
                source_file=source_file,
                caller_symbol=caller_symbol,
                call_line=call_line,
                visited=visited,
            )
        )
        if status == "ambiguous":
            return base_file, None, "ambiguous", reason
        if status == "external":
            has_external_base = True
        if status == "resolved" and base_method is not None and base_file:
            found.append((base_file, base_method))

    if len(found) == 1:
        return found[0][0], found[0][1], "resolved", None
    if len(found) > 1:
        return None, None, "ambiguous", "multiple_inherited_method_matches"
    if has_external_base:
        return None, None, "external", "inherited_from_external_base"
    return None, None, "unresolved", "class_method_not_found"


def _find_java_field_type(
    *,
    class_file: str,
    class_qname: str,
    field_name: str,
    symbol_index: Any,
    import_index: Any,
    ctx: _StructureContext,
    visited: set[str] | None = None,
) -> tuple[str | None, str | None]:
    if visited is None:
        visited = set()
    if class_qname in visited:
        return None, None
    visited.add(class_qname)

    class_entries = ctx.classes_by_qname.get(class_qname, [])
    cls_dict = next(
        (item for path, item in class_entries if path == class_file), None
    )
    if cls_dict is None and len(class_entries) == 1:
        cls_dict = class_entries[0][1]
    if not cls_dict:
        return None, None

    for raw_field in cls_dict.get("fields") or []:
        field_dict = _as_dict(raw_field)
        if field_dict.get("name") != field_name:
            continue
        field_type = field_dict.get("type")
        if field_type == "var" and field_dict.get("initializer"):
            match = _JAVA_NEW_EXPR_RE.match(field_dict["initializer"])
            if match:
                field_type = match.group(1)
        return field_type, class_file

    cls_imports = _imports_from_file(import_index, class_file)
    cls_package = ctx.packages_by_file.get(class_file, "")
    for base_name in cls_dict.get("bases") or []:
        base_symbol, status, _ = _resolve_java_type_symbol(
            type_name=base_name,
            context_file=class_file,
            package=cls_package,
            file_imports=cls_imports,
            symbol_index=symbol_index,
        )
        if status != "resolved" or base_symbol is None:
            continue
        field_type, declaring_file = _find_java_field_type(
            class_file=_get(base_symbol, "file_path"),
            class_qname=_get(base_symbol, "qualified_name"),
            field_name=field_name,
            symbol_index=symbol_index,
            import_index=import_index,
            ctx=ctx,
            visited=visited,
        )
        if field_type:
            return field_type, declaring_file

    # Check enclosing outer class (for Java `@Nested` / inner classes)
    if "." in class_qname:
        outer_qname = class_qname.rsplit(".", 1)[0]
        if outer_qname in ctx.classes_by_qname:
            field_type, declaring_file = _find_java_field_type(
                class_file=class_file,
                class_qname=outer_qname,
                field_name=field_name,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
                visited=visited,
            )
            if field_type:
                return field_type, declaring_file

    return None, None


def _infer_java_variable_type(variable: Any) -> str | None:
    variable_dict = _as_dict(variable)
    variable_type = variable_dict.get("type") or variable_dict.get("annotation")
    if variable_type and variable_type != "var":
        return variable_type

    initializer = variable_dict.get("initializer")
    if initializer:
        match = _JAVA_NEW_EXPR_RE.match(str(initializer))
        if match:
            return match.group(1)
    return variable_type


def _lookup_java_receiver_type(
    *,
    receiver_name: str,
    source_file: str,
    caller_symbol: Any | None,
    call_line: int | None = None,
    symbol_index: Any,
    import_index: Any,
    ctx: _StructureContext,
) -> tuple[str | None, str]:
    enclosing_class = (
        _get(caller_symbol, "parent_qualified_name") if caller_symbol else None
    )

    if receiver_name.startswith(("this.", "super.")):
        field_name = receiver_name.split(".", 1)[1]
        if "." not in field_name and enclosing_class:
            field_type, declaring_file = _find_java_field_type(
                class_file=source_file,
                class_qname=enclosing_class,
                field_name=field_name,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
            )
            if field_type:
                return field_type, declaring_file or source_file
        return None, source_file

    method_dict = _find_caller_method_dict(
        ctx, source_file, caller_symbol, call_line
    )

    local_variables = _structural_value(caller_symbol, "local_variables")
    parameters = _structural_value(caller_symbol, "parameters")

    if local_variables is None and method_dict is not None:
        local_variables = method_dict.get("local_variables")
    if parameters is None and method_dict is not None:
        parameters = method_dict.get("parameters")

    for variable in local_variables or []:
        variable_dict = _as_dict(variable)
        if variable_dict.get("name") == receiver_name:
            variable_type = _infer_java_variable_type(variable_dict)
            if variable_type:
                return variable_type, source_file

    for parameter in parameters or []:
        parameter_dict = _as_dict(parameter)
        if parameter_dict.get("name") == receiver_name:
            parameter_type = (
                parameter_dict.get("annotation")
                or parameter_dict.get("type")
            )
            if parameter_type:
                return parameter_type, source_file

    if enclosing_class and "." not in receiver_name:
        field_type, declaring_file = _find_java_field_type(
            class_file=source_file,
            class_qname=enclosing_class,
            field_name=receiver_name,
            symbol_index=symbol_index,
            import_index=import_index,
            ctx=ctx,
        )
        if field_type:
            return field_type, declaring_file or source_file

    return None, source_file


def _split_top_level_delimited(text: str, delimiter: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    in_str: str | None = None
    escape = False

    for ch in text:
        if escape:
            buf.append(ch)
            escape = False
            continue
        if in_str:
            buf.append(ch)
            if ch == "\\":
                escape = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in {"'", '"'}:
            in_str = ch
            buf.append(ch)
        elif ch in {"(", "[", "<"}:
            depth += 1
            buf.append(ch)
        elif ch in {")", "]", ">"}:
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == delimiter and depth == 0:
            segment = "".join(buf).strip()
            if segment:
                parts.append(segment)
            buf = []
        else:
            buf.append(ch)

    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _fallback_receiver_chain(object_name: str) -> list[dict[str, Any]]:
    stripped = object_name.strip()
    if stripped.startswith('"') and stripped.endswith('"'):
        return [{"kind": "literal", "type": "String"}]
    if stripped.endswith(".class"):
        return [{"kind": "literal", "type": "Class"}]

    segments = _split_top_level_delimited(stripped, ".")
    if not segments:
        return []

    steps: list[dict[str, Any]] = []
    idx = 0
    if len(segments) >= 2 and segments[0] in {"this", "super"} and "(" not in segments[1]:
        steps.append({"kind": "identifier", "name": f"{segments[0]}.{segments[1]}"})
        idx = 2

    while idx < len(segments):
        seg = segments[idx]
        if seg.startswith("new "):
            match = _JAVA_NEW_EXPR_RE.match(seg)
            if match:
                steps.append({"kind": "constructor", "type": match.group(1)})
            else:
                steps.append({"kind": "unknown", "text": seg})
        elif "(" in seg and seg.endswith(")"):
            name = seg.split("(", 1)[0].strip()
            inner = seg[seg.find("(") + 1 : -1].strip()
            arg_count = 0 if not inner else len(_split_top_level_delimited(inner, ","))
            steps.append({"kind": "call", "name": name, "arg_count": arg_count, "arg_hints": []})
        elif idx == 0:
            steps.append({"kind": "identifier", "name": seg})
        else:
            steps.append({"kind": "field", "name": seg})
        idx += 1

    return steps


def _resolve_java_receiver_chain(
    *,
    steps: list[dict[str, Any]],
    source_file: str,
    package: str,
    file_imports: list[Any],
    caller_symbol: Any | None,
    call_line: int | None,
    symbol_index: Any,
    import_index: Any,
    ctx: _StructureContext,
) -> tuple[Any | None, str | None, str, str | None]:
    if not steps:
        return None, None, "unresolved", "unknown_method_receiver"

    curr_sym: Any | None = None
    curr_raw_type: str | None = None
    curr_ctx_file: str = source_file
    curr_status: str = "unresolved"

    root = steps[0]
    root_kind = root.get("kind")

    if root_kind == "literal":
        curr_raw_type = root.get("type")
        curr_status = "external"

    elif root_kind == "constructor":
        raw_t = root.get("type") or ""
        sym, st, rsn = _resolve_java_type_symbol(
            type_name=raw_t,
            context_file=source_file,
            package=package,
            file_imports=file_imports,
            symbol_index=symbol_index,
        )
        if st == "ambiguous":
            return None, None, "ambiguous", rsn
        curr_sym, curr_raw_type, curr_status = sym, raw_t, st

    elif root_kind == "identifier":
        ident = root.get("name") or ""
        if ident in {"this", "super"}:
            enclosing_qname = (
                _get(caller_symbol, "parent_qualified_name") if caller_symbol else None
            )
            if enclosing_qname:
                cls_matches = [
                    s for s in _symbols_by_qualified_name(symbol_index, enclosing_qname)
                    if _get(s, "kind") == "class"
                ]
                if len(cls_matches) == 1:
                    curr_sym = cls_matches[0]
                    curr_raw_type = _get(curr_sym, "name")
                    curr_status = "resolved"
        else:
            var_type, type_ctx_file = _lookup_java_receiver_type(
                receiver_name=ident,
                source_file=source_file,
                caller_symbol=caller_symbol,
                call_line=call_line,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
            )
            candidate_type = var_type or ident
            type_imports = (
                file_imports
                if type_ctx_file == source_file
                else _imports_from_file(import_index, type_ctx_file)
            )
            type_package = (
                package
                if type_ctx_file == source_file
                else ctx.packages_by_file.get(type_ctx_file, "")
            )
            sym, st, rsn = _resolve_java_type_symbol(
                type_name=candidate_type,
                context_file=type_ctx_file,
                package=type_package,
                file_imports=type_imports,
                symbol_index=symbol_index,
            )
            if st == "ambiguous":
                return None, None, "ambiguous", rsn
            curr_sym, curr_raw_type, curr_status = sym, candidate_type, st
            curr_ctx_file = type_ctx_file

    elif root_kind == "call":
        fn_name = root.get("name") or ""
        enclosing_qname = (
            _get(caller_symbol, "parent_qualified_name") if caller_symbol else None
        )
        resolved_root_call = False

        if enclosing_qname:
            t_file, t_sym, m_st, _ = _find_java_method_with_inheritance(
                class_file=source_file,
                class_qname=enclosing_qname,
                method_name=fn_name,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
                arg_count=root.get("arg_count"),
                arg_hints=root.get("arg_hints"),
                source_file=source_file,
                caller_symbol=caller_symbol,
                call_line=call_line,
            )
            if m_st == "resolved" and t_sym is not None:
                resolved_root_call = True
                ret_type = _method_return_type(t_sym, ctx)
                if ret_type and ret_type != "void":
                    ret_file = t_file or source_file
                    sym, st, _ = _resolve_java_type_symbol(
                        type_name=ret_type,
                        context_file=ret_file,
                        package=ctx.packages_by_file.get(ret_file, ""),
                        file_imports=_imports_from_file(import_index, ret_file),
                        symbol_index=symbol_index,
                    )
                    curr_sym, curr_raw_type, curr_status = sym, ret_type, st
                    curr_ctx_file = ret_file
            elif m_st == "external":
                resolved_root_call = True
                curr_status = "external"

        if not resolved_root_call:
            imp_binding = _find_import_binding(file_imports, fn_name)
            if imp_binding:
                if _get(imp_binding, "status") == "external":
                    curr_status = "external"
                elif _get(imp_binding, "status") == "resolved":
                    t_file, t_sym, _ = _find_target_from_import(symbol_index, imp_binding)
                    if t_sym is not None:
                        ret_type = _method_return_type(t_sym, ctx)
                        if ret_type and ret_type != "void":
                            ret_file = t_file or source_file
                            sym, st, _ = _resolve_java_type_symbol(
                                type_name=ret_type,
                                context_file=ret_file,
                                package=ctx.packages_by_file.get(ret_file, ""),
                                file_imports=_imports_from_file(import_index, ret_file),
                                symbol_index=symbol_index,
                            )
                            curr_sym, curr_raw_type, curr_status = sym, ret_type, st
                            curr_ctx_file = ret_file
            elif ctx.has_external_static_wildcard.get(source_file, False):
                curr_status = "external"

    if curr_status == "unresolved":
        return None, None, "unresolved", "unknown_method_receiver"

    for step in steps[1:]:
        step_kind = step.get("kind")
        step_name = step.get("name") or ""

        if curr_status == "external":
            if step_kind == "call" and curr_raw_type:
                base_container = _strip_type_args(curr_raw_type)
                if step_name in JAVA_GENERIC_UNWRAP_METHODS.get(base_container, set()):
                    inner_type = _extract_first_generic_arg(curr_raw_type)
                    if inner_type:
                        sym, st, _ = _resolve_java_type_symbol(
                            type_name=inner_type,
                            context_file=curr_ctx_file,
                            package=ctx.packages_by_file.get(curr_ctx_file, ""),
                            file_imports=_imports_from_file(import_index, curr_ctx_file),
                            symbol_index=symbol_index,
                        )
                        curr_sym, curr_raw_type, curr_status = sym, inner_type, st
                        continue
            return None, None, "external", "chained_external_receiver"

        if curr_status != "resolved" or curr_sym is None:
            return None, None, "unresolved", "unknown_method_receiver"

        cls_file = _get(curr_sym, "file_path")
        cls_qname = _get(curr_sym, "qualified_name")

        if step_kind == "field":
            fld_type, decl_file = _find_java_field_type(
                class_file=cls_file,
                class_qname=cls_qname,
                field_name=step_name,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
            )
            if not fld_type:
                return None, None, "unresolved", "unknown_method_receiver"
            ctx_f = decl_file or cls_file
            sym, st, rsn = _resolve_java_type_symbol(
                type_name=fld_type,
                context_file=ctx_f,
                package=ctx.packages_by_file.get(ctx_f, ""),
                file_imports=_imports_from_file(import_index, ctx_f),
                symbol_index=symbol_index,
            )
            if st == "ambiguous":
                return None, None, "ambiguous", rsn
            curr_sym, curr_raw_type, curr_status, curr_ctx_file = sym, fld_type, st, ctx_f

        elif step_kind == "call":
            t_file, t_sym, m_st, m_rsn = _find_java_method_with_inheritance(
                class_file=cls_file,
                class_qname=cls_qname,
                method_name=step_name,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
                arg_count=step.get("arg_count"),
                arg_hints=step.get("arg_hints"),
                source_file=source_file,
                caller_symbol=caller_symbol,
                call_line=call_line,
            )
            if m_st == "external":
                curr_sym, curr_raw_type, curr_status = None, None, "external"
                continue
            if m_st == "ambiguous":
                return None, None, "ambiguous", m_rsn
            if m_st != "resolved" or t_sym is None:
                return None, None, "unresolved", "unknown_method_receiver"

            ret_type = _method_return_type(t_sym, ctx)
            if not ret_type or ret_type == "void":
                return None, None, "unresolved", "unknown_method_receiver"

            ret_file = t_file or cls_file
            sym, st, rsn = _resolve_java_type_symbol(
                type_name=ret_type,
                context_file=ret_file,
                package=ctx.packages_by_file.get(ret_file, ""),
                file_imports=_imports_from_file(import_index, ret_file),
                symbol_index=symbol_index,
            )
            if st == "ambiguous":
                return None, None, "ambiguous", rsn
            curr_sym, curr_raw_type, curr_status, curr_ctx_file = sym, ret_type, st, ret_file
        else:
            return None, None, "unresolved", "unknown_method_receiver"

    if curr_status == "external":
        reason = (
            "chained_external_receiver"
            if len(steps) > 1
            else "external_typed_receiver"
        )
        return None, curr_raw_type, "external", reason

    return curr_sym, curr_raw_type, curr_status, None


# ---------------------------------------------------------------------------
# C / C++ transitive #include helper
# ---------------------------------------------------------------------------

def _get_transitive_cpp_includes(
    source_file: str,
    import_index: Any,
    ctx: _StructureContext,
) -> list[str]:
    """Return all headers transitively `#include`d by `source_file` (cached)."""
    cached = ctx.cpp_transitive_includes.get(source_file)
    if cached is not None:
        return cached

    ordered: list[str] = []
    visited: set[str] = {source_file}
    queue: deque[str] = deque([source_file])

    while queue:
        current = queue.popleft()
        for imp in _imports_from_file(import_index, current):
            if _get(imp, "status") != "resolved":
                continue
            target = _get(imp, "target_file")
            if target and target not in visited:
                visited.add(target)
                ordered.append(target)
                queue.append(target)

    ctx.cpp_transitive_includes[source_file] = ordered
    return ordered


def _prefer_cpp_definition(matches: list[Any]) -> list[Any]:
    """If both a header declaration and a source definition match, prefer the definition."""
    if len(matches) <= 1:
        return matches
    definitions = [m for m in matches if _metadata(m).get("is_definition")]
    return definitions if len(definitions) == 1 else matches


# ---------------------------------------------------------------------------
# Language-specific resolution
# ---------------------------------------------------------------------------

def _resolve_self_method(
    resolution: CallResolution,
    symbol_index: Any,
    source_file: str,
    function_name: str,
    *,
    language: str = "",
    import_index: Any = None,
    ctx: _StructureContext | None = None,
    arg_count: int | None = None,
    arg_hints: list[dict[str, Any]] | None = None,
    skip_self: bool = False,
) -> bool:
    caller_symbol = resolution.caller_symbol
    enclosing_class = (
        _get(caller_symbol, "parent_qualified_name")
        if caller_symbol else None
    )
    if not enclosing_class:
        return False

    if language == "java" and ctx is not None and import_index is not None:
        target_file, target_symbol, status, reason = (
            _find_java_method_with_inheritance(
                class_file=source_file,
                class_qname=enclosing_class,
                method_name=function_name,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
                arg_count=arg_count,
                arg_hints=arg_hints,
                source_file=source_file,
                caller_symbol=caller_symbol,
                call_line=resolution.line,
                skip_self=skip_self,
            )
        )
        if status == "resolved" and target_symbol is not None:
            resolution.target_file = target_file
            resolution.target_symbol = target_symbol
            resolution.status = "resolved"
            return True
        if status == "external":
            resolution.status = "external"
            resolution.reason = reason
            return True
        if status == "ambiguous":
            resolution.target_file = target_file
            resolution.status = "ambiguous"
            resolution.reason = reason
            return True
        return False

    matches = _find_method_on_class(
        symbol_index, source_file, enclosing_class, function_name
    )
    if len(matches) == 1:
        resolution.target_file = source_file
        resolution.target_symbol = matches[0]
        resolution.status = "resolved"
        return True
    if len(matches) > 1:
        resolution.target_file = source_file
        resolution.status = "ambiguous"
        resolution.reason = "multiple_class_method_matches"
        return True
    return False


def _cpp_parameter_accepts_hint(
    parameter: dict[str, Any],
    hint: dict[str, Any],
) -> bool:
    """Return whether a parameter can conservatively accept an argument hint."""
    hint_kind = hint.get("kind")
    hint_type = hint.get("type")

    # Unknown expressions must not eliminate otherwise valid candidates.
    if hint_kind not in {"literal", "constructor"} or not hint_type:
        return True

    annotation = parameter.get("annotation") or parameter.get("type")

    if not isinstance(annotation, str) or not annotation.strip():
        return True

    normalized = _cpp_normalize_type(annotation).lower()
    normalized = normalized.replace("std::", "")

    if hint_kind == "constructor":
        argument_type = _cpp_normalize_type(str(hint_type)).lower()
        argument_type = argument_type.replace("std::", "")
        return normalized == argument_type

    if hint_type == "integer":
        return normalized in {
            "int", "short", "short int",
            "long", "long int",
            "long long", "long long int",
            "unsigned", "unsigned int",
            "unsigned short", "unsigned long",
            "unsigned long long",
            "size_t", "ssize_t",
        }

    if hint_type == "floating":
        return normalized in {
            "float", "double", "long double",
        }

    if hint_type == "string":
        return normalized in {
            "string", "wstring", "u8string",
            "u16string", "u32string",
            "char", "wchar_t",
        } or normalized.endswith("*")

    if hint_type == "character":
        return normalized in {
            "char", "wchar_t", "char8_t",
            "char16_t", "char32_t",
        }

    if hint_type == "boolean":
        return normalized == "bool"

    if hint_type == "nullptr":
        return (
            "*" in annotation
            or normalized in {"nullptr_t"}
        )

    return True


def _cpp_filter_overloads(
    *,
    candidates: list[Any],
    arg_count: int | None,
    arg_hints: list[dict[str, Any]] | None,
    ctx: _StructureContext,
) -> list[Any]:
    """Filter C++ overload candidates using arity and available type hints."""
    if not candidates:
        return []

    if arg_count is None:
        return candidates

    arity_matches = []
    unknown_parameter_candidates = []

    for candidate in candidates:
        candidate_file = _get(candidate, "file_path")

        parameters = _method_parameters(
            candidate,
            candidate_file,
            ctx,
        )

        if parameters is None:
            # Missing signature information must not create a false match.
            unknown_parameter_candidates.append(candidate)
            continue

        parameters = [
            parameter
            for parameter in parameters
            if parameter.get("kind") != "receiver"
        ]

        required_count = sum(
            1
            for parameter in parameters
            if parameter.get("required", parameter.get("default") is None)
            and parameter.get("kind") != "rest"
        )

        has_variadic = any(
            parameter.get("kind") == "rest"
            for parameter in parameters
        )

        maximum_count = (
            float("inf") if has_variadic else len(parameters)
        )

        if not required_count <= arg_count <= maximum_count:
            continue

        if arg_hints is not None:
            compatible = True

            for index, hint in enumerate(arg_hints):
                if index >= len(parameters):
                    if has_variadic:
                        continue
                    compatible = False
                    break

                parameter = parameters[index]

                if parameter.get("kind") == "rest":
                    continue

                if not _cpp_parameter_accepts_hint(parameter, hint):
                    compatible = False
                    break

            if not compatible:
                continue

        arity_matches.append(candidate)

    # Unknown signatures remain possible candidates. Never discard them
    # merely because another candidate has known parameter information.
    return arity_matches + unknown_parameter_candidates



def _resolve_java_special_call(
    *,
    resolution: CallResolution,
    source_file: str,
    structure: dict[str, Any],
    call: dict[str, Any],
    function_name: str,
    call_type: str | None,
    file_imports: list[Any],
    symbol_index: Any,
    import_index: Any,
    ctx: _StructureContext,
) -> bool:
    clean_name = _strip_type_args(function_name)
    structure_metadata = _as_dict(structure.get("metadata") or {})
    package = structure_metadata.get("package") or ""
    arg_count = call.get("arg_count")
    arg_hints = call.get("arg_hints")

    if call_type == "constructor":
        class_symbol, status, reason = _resolve_java_type_symbol(
            type_name=clean_name,
            context_file=source_file,
            package=package,
            file_imports=file_imports,
            symbol_index=symbol_index,
        )
        if status == "resolved" and class_symbol is not None:
            resolution.target_file = _get(class_symbol, "file_path")
            resolution.target_symbol = class_symbol
            resolution.status = "resolved"
            return True
        if status == "external":
            resolution.status = "external"
            resolution.reason = (
                "builtin_constructor"
                if reason == "builtin_typed_receiver"
                else "external_constructor"
            )
            return True
        if status == "ambiguous":
            resolution.status = "ambiguous"
            resolution.reason = reason
            return True
        return False

    if call_type == "direct" and not resolution.object_name:
        enclosing_type = call.get("enclosing_type")
        if enclosing_type:
            anon_sym, anon_status, anon_reason = _resolve_java_type_symbol(
                type_name=enclosing_type,
                context_file=source_file,
                package=package,
                file_imports=file_imports,
                symbol_index=symbol_index,
            )
            if anon_status == "resolved" and anon_sym is not None:
                t_file, t_sym, m_st, m_rsn = _find_java_method_with_inheritance(
                    class_file=_get(anon_sym, "file_path"),
                    class_qname=_get(anon_sym, "qualified_name"),
                    method_name=clean_name,
                    symbol_index=symbol_index,
                    import_index=import_index,
                    ctx=ctx,
                    arg_count=arg_count,
                    arg_hints=arg_hints,
                    source_file=source_file,
                    caller_symbol=resolution.caller_symbol,
                    call_line=resolution.line,
                )
                if m_st == "resolved" and t_sym is not None:
                    resolution.target_file = t_file
                    resolution.target_symbol = t_sym
                    resolution.status = "resolved"
                    return True
                if m_st == "external":
                    resolution.status = "external"
                    resolution.reason = m_rsn
                    return True
                if m_st == "ambiguous":
                    resolution.target_file = t_file
                    resolution.status = "ambiguous"
                    resolution.reason = m_rsn
                    return True
            elif anon_status == "external":
                resolution.status = "external"
                resolution.reason = anon_reason or "external_anonymous_class"
                return True

        return _resolve_self_method(
            resolution,
            symbol_index,
            source_file,
            clean_name,
            language="java",
            import_index=import_index,
            ctx=ctx,
            arg_count=arg_count,
            arg_hints=arg_hints,
        )

    if not resolution.object_name:
        return False

    steps = call.get("receiver_chain") or _fallback_receiver_chain(
        resolution.object_name
    )
    class_symbol, _, type_status, type_reason = _resolve_java_receiver_chain(
        steps=steps,
        source_file=source_file,
        package=package,
        file_imports=file_imports,
        caller_symbol=resolution.caller_symbol,
        call_line=resolution.line,
        symbol_index=symbol_index,
        import_index=import_index,
        ctx=ctx,
    )

    if type_status == "external":
        resolution.status = "external"
        resolution.reason = type_reason or "external_typed_receiver"
        return True
    if type_status == "ambiguous":
        resolution.status = "ambiguous"
        resolution.reason = type_reason
        return True
    if type_status != "resolved" or class_symbol is None:
        return False

    target_file, target_symbol, method_status, method_reason = (
        _find_java_method_with_inheritance(
            class_file=_get(class_symbol, "file_path"),
            class_qname=_get(class_symbol, "qualified_name"),
            method_name=clean_name,
            symbol_index=symbol_index,
            import_index=import_index,
            ctx=ctx,
            arg_count=arg_count,
            arg_hints=arg_hints,
            source_file=source_file,
            caller_symbol=resolution.caller_symbol,
            call_line=resolution.line,
        )
    )
    if method_status == "external":
        resolution.status = "external"
        resolution.reason = method_reason
        return True
    resolution.target_file = target_file or _get(class_symbol, "file_path")
    if method_status == "resolved" and target_symbol is not None:
        resolution.target_symbol = target_symbol
        resolution.status = "resolved"
    elif method_status == "ambiguous":
        resolution.status = "ambiguous"
        resolution.reason = method_reason
    else:
        resolution.reason = method_reason or "class_method_not_found"
    return True


def _cpp_normalize_type(type_name: str | None) -> str | None:
    """Normalize a C++ type into a searchable class name."""
    if not type_name:
        return None

    value = type_name.strip()

    for qualifier in ("const ", "volatile ", "class ", "struct ", "typename "):
        value = value.replace(qualifier, "")

    # Remove pointer/reference and array decorations.
    value = value.replace("*", "").replace("&", "").strip()
    while value.endswith("[]"):
        value = value[:-2].strip()

    # Remove template arguments for basic class lookup.
    result = []
    depth = 0
    for char in value:
        if char == "<":
            depth += 1
        elif char == ">":
            depth = max(0, depth - 1)
        elif depth == 0:
            result.append(char)

    value = "".join(result).strip()
    return value or None


def _cpp_metadata(symbol: Any) -> dict[str, Any]:
    metadata = _get(symbol, "metadata")
    return metadata if isinstance(metadata, dict) else {}


def _cpp_declaration_name(item: Any) -> str | None:
    if isinstance(item, dict):
        return item.get("name") or item.get("variable_name")
    return _get(item, "name")


def _cpp_declaration_type(item: Any) -> str | None:
    if isinstance(item, dict):
        return (
            item.get("annotation")
            or item.get("type")
            or item.get("declared_type")
        )

    return (
        _get(item, "annotation")
        or _get(item, "type")
        or _get(item, "declared_type")
    )


def _cpp_enclosing_class(
    caller_symbol: Any,
    source_file: str,
    symbol_index: Any,
) -> Any | None:
    """Find the class containing the current method, if any."""
    if caller_symbol is None:
        return None

    caller_qualified = _get(caller_symbol, "qualified_name")
    if not caller_qualified:
        return None

    candidates = []

    for symbol in _symbols_in_file(symbol_index, source_file):
        if _get(symbol, "kind") != "class":
            continue

        qualified = _get(symbol, "qualified_name")
        if not qualified:
            continue

        if caller_qualified.startswith(qualified + "::"):
            candidates.append(symbol)

    if not candidates:
        return None

    return max(
        candidates,
        key=lambda symbol: len(_get(symbol, "qualified_name") or ""),
    )


def _cpp_find_visible_classes(
    type_name: str,
    source_file: str,
    import_index: Any,
    symbol_index: Any,
    ctx: _StructureContext,
) -> list[Any]:
    """Find class declarations visible in this source file."""
    normalized = _cpp_normalize_type(type_name)
    if not normalized:
        return []

    visible_files = [
        source_file,
        *_get_transitive_cpp_includes(source_file, import_index, ctx),
    ]

    matches = []

    for path in visible_files:
        for symbol in _symbols_in_file(symbol_index, path):
            if _get(symbol, "kind") != "class":
                continue

            name = _get(symbol, "name")
            qualified = _get(symbol, "qualified_name")

            if normalized == name or normalized == qualified:
                matches.append(symbol)

    # Deduplicate symbols by file and qualified name.
    unique = {}
    for symbol in matches:
        key = (
            _get(symbol, "file_path"),
            _get(symbol, "qualified_name"),
        )
        unique[key] = symbol

    return list(unique.values())


def _cpp_receiver_variable_name(object_name: str) -> str | None:
    """Extract the variable name from common pointer/reference expressions."""
    value = object_name.strip()

    if not value:
        return None

    value = value.replace("->", ".").strip()

    # (*connection).method()
    if value.startswith("(*") and value.endswith(")"):
        value = value[2:-1].strip()

    # *connection, &connection, (connection)
    while value.startswith(("*", "&")):
        value = value[1:].strip()

    while value.startswith("(") and value.endswith(")"):
        value = value[1:-1].strip()

    # this->connection refers to a field.
    if value.startswith("this."):
        value = value[5:].strip()

    # Only resolve a simple variable/field identifier here.
    if not value or not (
        value[0].isalpha() or value[0] == "_"
    ):
        return None

    if not all(char.isalnum() or char == "_" for char in value):
        return None

    return value


def _cpp_lookup_receiver_type(
    *,
    resolution: CallResolution,
    object_name: str,
    source_file: str,
    symbol_index: Any,
) -> str | None:
    """Infer a receiver type from parameters, locals, or class fields."""
    caller = resolution.caller_symbol
    if caller is None:
        return None

    receiver_name = _cpp_receiver_variable_name(object_name)
    if not receiver_name:
        return None

    # A direct `this` receiver has the enclosing class type.
    if object_name.strip() in {"this", "(*this)"}:
        enclosing = _cpp_enclosing_class(
            caller, source_file, symbol_index
        )
        return _get(enclosing, "qualified_name") if enclosing else None

    metadata = _cpp_metadata(caller)

    # Parameters and local variables take precedence over fields.
    for collection_name in ("parameters", "local_variables"):
        declarations = metadata.get(collection_name) or []

        for declaration in declarations:
            if _cpp_declaration_name(declaration) == receiver_name:
                return _cpp_declaration_type(declaration)

    # Look for a field on the enclosing class.
    enclosing = _cpp_enclosing_class(
        caller, source_file, symbol_index
    )

    if enclosing is not None:
        fields = _cpp_metadata(enclosing).get("fields") or []

        for field in fields:
            if _cpp_declaration_name(field) == receiver_name:
                return _cpp_declaration_type(field)

    return None


def _cpp_base_name(base: Any) -> str | None:
    """Extract a base class name from extractor metadata."""
    if isinstance(base, str):
        value = base.strip()
    elif isinstance(base, dict):
        value = (
            base.get("name")
            or base.get("type")
            or base.get("base")
            or ""
        ).strip()
    else:
        value = (
            _get(base, "name")
            or _get(base, "type")
            or _get(base, "base")
            or ""
        )
        value = value.strip() if isinstance(value, str) else ""

    if not value:
        return None

    # Remove access and virtual inheritance specifiers.
    parts = value.split()
    parts = [
        part for part in parts
        if part not in {"public", "protected", "private", "virtual"}
    ]

    return _cpp_normalize_type(" ".join(parts))


def _cpp_class_namespace(class_symbol: Any) -> str:
    qualified = _get(class_symbol, "qualified_name") or ""
    name = _get(class_symbol, "name") or ""

    if "::" not in qualified:
        return ""

    return qualified.rsplit("::", 1)[0]
def _cpp_find_inherited_methods(
    *,
    class_symbol: Any,
    method_name: str,
    source_file: str,
    import_index: Any,
    symbol_index: Any,
    ctx: _StructureContext,
    visited: set[tuple[str, str]] | None = None,
) -> list[Any]:
    """Find a method on a class or its visible base classes."""
    if visited is None:
        visited = set()

    class_file = _get(class_symbol, "file_path") or source_file
    qualified_name = _get(class_symbol, "qualified_name") or ""

    class_key = (class_file, qualified_name)

    if class_key in visited:
        return []

    visited.add(class_key)

    direct_matches = _find_method_on_class(
        symbol_index,
        class_file,
        qualified_name,
        method_name,
    )

    # A declaration in the derived class hides inherited declarations.
    if direct_matches:
        return direct_matches

    base_classes = _cpp_resolve_base_classes(
        class_symbol=class_symbol,
        source_file=source_file,
        import_index=import_index,
        symbol_index=symbol_index,
        ctx=ctx,
    )

    inherited_matches = {}

    for base_class in base_classes:
        matches = _cpp_find_inherited_methods(
            class_symbol=base_class,
            method_name=method_name,
            source_file=source_file,
            import_index=import_index,
            symbol_index=symbol_index,
            ctx=ctx,
            visited=visited,
        )

        for match in matches:
            key = (
                _get(match, "file_path"),
                _get(match, "qualified_name"),
            )
            inherited_matches[key] = match

    return list(inherited_matches.values())

def _cpp_resolve_base_classes(
    *,
    class_symbol: Any,
    source_file: str,
    import_index: Any,
    symbol_index: Any,
    ctx: _StructureContext,
) -> list[Any]:
    """Resolve the visible base classes of a class."""
    metadata = _cpp_metadata(class_symbol)
    bases = metadata.get("bases") or _get(class_symbol, "bases") or []

    namespace = _cpp_class_namespace(class_symbol)
    visible_files = [
        source_file,
        *_get_transitive_cpp_includes(source_file, import_index, ctx),
    ]

    resolved = {}

    for base in bases:
        base_name = _cpp_base_name(base)
        if not base_name:
            continue

        candidates = []

        # Prefer namespace-qualified lookup for an unqualified base.
        lookup_names = []

        if "::" in base_name:
            lookup_names.append(base_name)
        else:
            if namespace:
                lookup_names.append(f"{namespace}::{base_name}")
            lookup_names.append(base_name)

        for path in visible_files:
            file_symbols = _symbols_in_file(symbol_index, path)

            for lookup_name in lookup_names:
                candidates = [
                    symbol
                    for symbol in file_symbols
                    if _get(symbol, "kind") == "class"
                    and (
                        _get(symbol, "qualified_name") == lookup_name
                        or (
                            "::" not in lookup_name
                            and _get(symbol, "name") == lookup_name
                        )
                    )
                ]

                if candidates:
                    break

            if candidates:
                break

        for candidate in candidates:
            key = (
                _get(candidate, "file_path"),
                _get(candidate, "qualified_name"),
            )
            resolved[key] = candidate

    return list(resolved.values())


def _cpp_resolve_object_method(
    *,
    resolution: CallResolution,
    source_file: str,
    object_name: str,
    function_name: str,
    import_index: Any,
    symbol_index: Any,
    ctx: _StructureContext,
    arg_count: int | None = None,
    arg_hints: list[dict[str, Any]] | None = None,
) -> bool:
    """Resolve a C++ object call using receiver type and overload information."""
    receiver_type = _cpp_lookup_receiver_type(
        resolution=resolution,
        object_name=object_name,
        source_file=source_file,
        symbol_index=symbol_index,
    )

    if not receiver_type:
        return False

    classes = _cpp_find_visible_classes(
        receiver_type,
        source_file,
        import_index,
        symbol_index,
        ctx,
    )

    if not classes:
        return False

    if len(classes) > 1:
        resolution.status = "ambiguous"
        resolution.reason = "ambiguous_cpp_receiver_type"
        return True

    class_symbol = classes[0]

    matches = _cpp_find_inherited_methods(
        class_symbol=class_symbol,
        method_name=function_name,
        source_file=source_file,
        import_index=import_index,
        symbol_index=symbol_index,
        ctx=ctx,
    )

    if not matches:
        resolution.target_file = _get(class_symbol, "file_path")
        resolution.reason = "cpp_receiver_method_not_found"
        return True

    matches = _cpp_filter_overloads(
        candidates=matches,
        arg_count=arg_count,
        arg_hints=arg_hints,
        ctx=ctx,
    )

    if len(matches) == 1:
        resolution.target_file = _get(matches[0], "file_path")
        resolution.target_symbol = matches[0]
        resolution.status = "resolved"
        resolution.reason = None
        return True

    if len(matches) > 1:
        resolution.status = "ambiguous"
        resolution.reason = "ambiguous_cpp_method_overload"
        return True

    resolution.target_file = _get(class_symbol, "file_path")
    resolution.reason = "cpp_no_matching_method_overload"
    return True




def _cpp_resolve_object_method(
    *,
    resolution: CallResolution,
    source_file: str,
    object_name: str,
    function_name: str,
    import_index: Any,
    symbol_index: Any,
    ctx: _StructureContext,
    arg_count: int | None = None,
    arg_hints: list[dict[str, Any]] | None = None,
) -> bool:
    """Resolve a C++ object call using receiver type and overload information."""
    receiver_type = _cpp_lookup_receiver_type(
        resolution=resolution,
        object_name=object_name,
        source_file=source_file,
        symbol_index=symbol_index,
    )

    if not receiver_type:
        return False

    classes = _cpp_find_visible_classes(
        receiver_type,
        source_file,
        import_index,
        symbol_index,
        ctx,
    )

    if not classes:
        return False

    if len(classes) > 1:
        resolution.status = "ambiguous"
        resolution.reason = "ambiguous_cpp_receiver_type"
        return True

    class_symbol = classes[0]

    matches = _cpp_find_inherited_methods(
        class_symbol=class_symbol,
        method_name=function_name,
        source_file=source_file,
        import_index=import_index,
        symbol_index=symbol_index,
        ctx=ctx,
    )

    matches = _cpp_filter_overloads(
        candidates=matches,
        arg_count=arg_count,
        arg_hints=arg_hints,
        ctx=ctx,
    )

    if len(matches) > 1:
        # Multiple inheritance paths produced matching methods.
        # Preserve the existing reason instead of treating them
        # as ordinary overload candidates.
        resolution.status = "ambiguous"
        resolution.reason = "multiple_cpp_inherited_method_matches"
        return True

    matches = _cpp_filter_overloads(
        candidates=matches,
        arg_count=arg_count,
        arg_hints=arg_hints,
        ctx=ctx,
    )

    if len(matches) == 1:
        resolution.target_file = _get(matches[0], "file_path")
        resolution.target_symbol = matches[0]
        resolution.status = "resolved"
        resolution.reason = None
        return True

    if len(matches) > 1:
        resolution.status = "ambiguous"
        resolution.reason = "ambiguous_cpp_method_overload"
        return True

    


def _resolve_cpp_special_call(
    *,
    resolution: CallResolution,
    source_file: str,
    function_name: str,
    call_type: str | None,
    call: dict[str, Any],
    import_index: Any,
    symbol_index: Any,
    ctx: _StructureContext,
) -> bool:
    clean_name = _strip_type_args(function_name)

    if call_type == "qualified":
        included_files = _get_transitive_cpp_includes(
            source_file, import_index, ctx
        )
        visible_files = {source_file, *included_files}

        matches = [
            symbol
            for symbol in _symbols_by_qualified_name(
                symbol_index, clean_name
            )
            if _is_callable_or_class(symbol)
            and _get(symbol, "file_path") in visible_files
        ]

        matches = _prefer_cpp_definition(matches)

        if len(matches) == 1:
            resolution.target_file = _get(matches[0], "file_path")
            resolution.target_symbol = matches[0]
            resolution.status = "resolved"
            return True

        if len(matches) > 1:
            resolution.status = "ambiguous"
            resolution.reason = "multiple_qualified_call_targets"
            return True

        return False

    included_files = _get_transitive_cpp_includes(
        source_file, import_index, ctx
    )

    if call_type == "constructor":
        matches = []

        for path in [source_file, *included_files]:
            matches.extend(
                symbol
                for symbol in _symbols_in_file(symbol_index, path)
                if _get(symbol, "kind") == "class"
                and (
                    _get(symbol, "name") == clean_name
                    or _get(symbol, "qualified_name") == clean_name
                )
            )

        if len(matches) == 1:
            resolution.target_file = _get(matches[0], "file_path")
            resolution.target_symbol = matches[0]
            resolution.status = "resolved"
            return True

        if len(matches) > 1:
            resolution.status = "ambiguous"
            resolution.reason = "multiple_constructor_targets"
            return True

        return False

    # Resolve explicit object calls using parameter/local/field types.
    if resolution.object_name:
        return _cpp_resolve_object_method(
            resolution=resolution,
            source_file=source_file,
            object_name=resolution.object_name,
            function_name=clean_name,
            import_index=import_index,
            symbol_index=symbol_index,
            ctx=ctx,
            arg_count=call.get("arg_count"),
            arg_hints=call.get("arg_hints"),
        )

    if call_type == "direct":
        if _resolve_self_method(
            resolution, symbol_index, source_file, clean_name
        ):
            return True

        same_file = _prefer_cpp_definition(
            _find_symbol_by_name(
                symbol_index,
                source_file,
                clean_name,
                allow_class=True,
            )
        )

        if len(same_file) == 1:
            resolution.target_file = source_file
            resolution.target_symbol = same_file[0]
            resolution.status = "resolved"
            return True

        if len(same_file) > 1:
            resolution.target_file = source_file
            resolution.status = "ambiguous"
            resolution.reason = "multiple_same_file_call_targets"
            return True

        included_matches = []

        for included_file in included_files:
            included_matches.extend(
                _find_symbol_by_name(
                    symbol_index,
                    included_file,
                    clean_name,
                    allow_class=True,
                )
            )

        included_matches = _prefer_cpp_definition(included_matches)

        if len(included_matches) == 1:
            resolution.target_file = _get(
                included_matches[0], "file_path"
            )
            resolution.target_symbol = included_matches[0]
            resolution.status = "resolved"
            return True

        if len(included_matches) > 1:
            resolution.status = "ambiguous"
            resolution.reason = "multiple_included_call_targets"
            return True

    return False




# ---------------------------------------------------------------------------
# Python namespace helper
# ---------------------------------------------------------------------------

def _resolve_python_namespace_call(
    *,
    resolution: CallResolution,
    object_name: str,
    function_name: str,
    file_imports: list[Any],
    symbol_index: Any,
) -> bool:
    matches = _find_python_namespace_bindings(file_imports, object_name)

    if len(matches) > 1:
        resolution.status = "ambiguous"
        resolution.reason = "multiple_namespace_import_bindings"
        return True
    if not matches:
        return False

    binding = matches[0]
    status = _get(binding, "status")
    target_file = _get(binding, "target_file") or _get(binding, "module_file")

    if status == "external":
        resolution.status = "external"
        resolution.reason = "external_namespace_import"
        return True
    if status != "resolved" or not target_file:
        resolution.target_file = target_file
        resolution.reason = f"namespace_import_{status or 'unresolved'}"
        return True

    matches = _find_symbol_by_name(
        symbol_index, target_file, function_name, allow_class=True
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
    return True


# ---------------------------------------------------------------------------
# Core call resolver
# ---------------------------------------------------------------------------

def _resolve_one_call(
    *,
    source_file: str,
    language: str,
    structure: dict[str, Any],
    call: dict[str, Any],
    file_imports: list[Any],
    symbol_index: Any,
    import_index: Any,
    ctx: _StructureContext,
) -> CallResolution:
    function_name = (
        call.get("function")
        or call.get("function_name")
        or call.get("name")
    )
    object_name = call.get("object")
    caller_name = call.get("caller")
    call_type = call.get("call_type")
    call_line = call.get("line")

    resolution = CallResolution(
        source_file=source_file,
        function_name=function_name or "<unknown>",
        caller_name=caller_name,
        caller_symbol=_find_caller_symbol(
            symbol_index, source_file, caller_name, call_line=call_line
        ),
        object_name=object_name,
        call_type=call_type,
        expression=call.get("expression"),
        line=call_line,
        start_byte=call.get("start_byte"),
        end_byte=call.get("end_byte"),
    )

    if not function_name:
        resolution.reason = "call_name_missing"
        return resolution

    # Built-in object calls.
    if object_name and _is_builtin_object(language, object_name):
        resolution.status = "external"
        resolution.reason = "builtin_method_call"
        return resolution
    if language == "cpp" and _resolve_cpp_special_call(
    resolution=resolution,
    source_file=source_file,
    function_name=function_name,
    call_type=call_type,
    call=call,
    import_index=import_index,
    symbol_index=symbol_index,
    ctx=ctx,
    ):
        return resolution

    # this/self/super/cls calls.
    if object_name and object_name in SELF_RECEIVERS.get(language, set()):
        if _resolve_self_method(
            resolution,
            symbol_index,
            source_file,
            function_name,
            language=language,
            import_index=import_index,
            ctx=ctx,
            arg_count=call.get("arg_count"),
            arg_hints=call.get("arg_hints"),
            skip_self=(object_name == "super"),
        ):
            return resolution
        resolution.reason = "enclosing_class_method_not_found"
        return resolution

    # Java and C++ special cases.
    if language == "java" and _resolve_java_special_call(
        resolution=resolution,
        source_file=source_file,
        structure=structure,
        call=call,
        function_name=function_name,
        call_type=call_type,
        file_imports=file_imports,
        symbol_index=symbol_index,
        import_index=import_index,
        ctx=ctx,
    ):
        return resolution

  

    # Explicit receiver.
    if object_name:
        if language == "python":
            if _resolve_python_namespace_call(
                resolution=resolution,
                object_name=object_name,
                function_name=function_name,
                file_imports=file_imports,
                symbol_index=symbol_index,
            ):
                return resolution
        else:
            namespace_binding = _find_namespace_binding(
                file_imports, object_name
            )
            if namespace_binding:
                status = _get(namespace_binding, "status")
                target_file = (
                    _get(namespace_binding, "target_file")
                    or _get(namespace_binding, "module_file")
                )
                if status == "external":
                    resolution.status = "external"
                    resolution.reason = "external_namespace_import"
                    return resolution
                if status != "resolved" or not target_file:
                    resolution.target_file = target_file
                    resolution.reason = f"namespace_import_{status}"
                    return resolution

                matches = _find_symbol_by_name(
                    symbol_index,
                    target_file,
                    function_name,
                    allow_class=(language == "python"),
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

        # Imported class/object methods.
        import_binding = _find_import_binding(file_imports, object_name)
        if import_binding:
            target_file, imported_symbol, status = _find_target_from_import(
                symbol_index, import_binding
            )
            resolution.target_file = target_file

            if status == "external":
                resolution.status = "external"
                resolution.reason = "external_imported_receiver"
                return resolution
            if status == "ambiguous":
                resolution.status = "ambiguous"
                resolution.reason = "ambiguous_imported_receiver"
                return resolution
            if status != "resolved":
                resolution.reason = f"imported_receiver_{status}"
                return resolution
            if _get(imported_symbol, "kind") != "class":
                resolution.reason = "imported_receiver_not_indexed_as_class"
                return resolution

            matches = _find_method_on_class(
                symbol_index,
                _get(imported_symbol, "file_path"),
                _get(imported_symbol, "qualified_name"),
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

        # Same-file class static/method call.
        same_file_classes = [
            s for s in _symbols_in_file(symbol_index, source_file)
            if _get(s, "kind") == "class" and _get(s, "name") == object_name
        ]
        if len(same_file_classes) == 1:
            class_symbol = same_file_classes[0]
            matches = _find_method_on_class(
                symbol_index,
                source_file,
                _get(class_symbol, "qualified_name"),
                function_name,
            )
            resolution.target_file = source_file
            if len(matches) == 1:
                resolution.target_symbol = matches[0]
                resolution.status = "resolved"
            elif len(matches) > 1:
                resolution.status = "ambiguous"
                resolution.reason = "multiple_class_method_matches"
            else:
                resolution.reason = "class_method_not_found"
            return resolution

        resolution.reason = "unknown_method_receiver"
        return resolution

    # Built-in global function.
    if _is_builtin_function(language, function_name):
        resolution.status = "external"
        resolution.reason = "builtin_function_call"
        return resolution

    # Imported direct function or class call.
    allow_class = language in {"python", "java", "cpp"}
    import_binding = _find_import_binding(file_imports, function_name)
    if import_binding:
        target_file, imported_symbol, status = _find_target_from_import(
            symbol_index, import_binding
        )
        resolution.target_file = target_file

        if status == "external":
            resolution.status = "external"
            resolution.reason = "external_import"
        elif status == "ambiguous":
            resolution.status = "ambiguous"
            resolution.reason = "ambiguous_import_target"
        elif status != "resolved":
            resolution.reason = f"import_{status}"
        elif imported_symbol and (
            _is_callable_or_class(imported_symbol)
            if allow_class else _is_callable(imported_symbol)
        ):
            resolution.target_symbol = imported_symbol
            resolution.status = "resolved"
        else:
            resolution.reason = "imported_declaration_not_indexed"
        return resolution

    # Same-file function/class.
    matches = _find_symbol_by_name(
        symbol_index,
        source_file,
        function_name,
        allow_class=allow_class,
    )
    if len(matches) == 1:
        resolution.target_file = source_file
        resolution.target_symbol = matches[0]
        resolution.status = "resolved"
        return resolution
    if len(matches) > 1:
        resolution.target_file = source_file
        resolution.status = "ambiguous"
        resolution.reason = "multiple_same_file_call_targets"
        return resolution

    # Java external static wildcard import fallback (`status()`, `model()`, `view()`)
    if language == "java" and ctx.has_external_static_wildcard.get(source_file, False):
        resolution.status = "external"
        resolution.reason = "external_static_wildcard_import"
        return resolution

    resolution.reason = "function_definition_not_found"
    return resolution


def resolve_calls(
    file_index: Any,
    symbol_index: Any,
    import_index: Any,
) -> CallResolutionIndex:
    """
    Resolve calls across JavaScript, TypeScript, Python, Java and C++.

    Only confirmed internal relationships receive status='resolved'.
    Unknown receivers remain unresolved; known library/platform receivers
    are classified as external.
    """
    result = CallResolutionIndex()
    ctx = _build_structure_context(file_index, import_index)
    indexed_files = _get(file_index, "files_by_path", {}) or {}

    for file_path, indexed_file in indexed_files.items():
        structure = _as_dict(_get(indexed_file, "structure", {}))
        language = _normalize_language(
            _get(indexed_file, "language", ""),
            file_path=file_path,
            structure=structure,
        )
        calls = structure.get("function_calls") or []
        if not calls:
            continue

        file_imports = _imports_from_file(import_index, file_path)
        for raw_call in calls:
            call = _as_dict(raw_call)
            resolution = _resolve_one_call(
                source_file=file_path,
                language=language,
                structure=structure,
                call=call,
                file_imports=file_imports,
                symbol_index=symbol_index,
                import_index=import_index,
                ctx=ctx,
            )
            _create_resolution(result, resolution)

    return result