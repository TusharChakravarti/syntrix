from __future__ import annotations

import posixpath
import re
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

EXTENSION_TO_LANGUAGE = {
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".py": "python",
    ".java": "java",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".c": "cpp",
    ".h": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".hxx": "cpp",
}

LANGUAGE_ALIASES = {
    "js": "javascript",
    "jsx": "javascript",
    "ts": "typescript",
    "tsx": "typescript",
    "py": "python",
    "c++": "cpp",
    "cxx": "cpp",
    "cc": "cpp",
}

# --- Language-specific built-ins ------------------------------------------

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
    "tuple", "type", "vars", "zip", "__import__",
    "Exception", "ValueError", "TypeError", "KeyError", "IndexError",
    "AttributeError", "RuntimeError", "NotImplementedError", "OSError",
    "IOError", "FileNotFoundError", "AssertionError", "StopIteration",
}

JAVA_BUILTIN_OBJECTS = {
    "System", "System.out", "System.err", "Math", "Arrays", "Collections",
    "Objects", "Optional", "String", "Integer", "Long", "Double", "Float",
    "Boolean", "Character", "Byte", "Short", "List", "Map", "Set", "Stream",
    "Thread", "Runtime", "Files", "Paths", "StringBuilder", "StringBuffer",
    "Collectors", "Comparator", "UUID", "Instant", "LocalDate", "LocalDateTime",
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


# --- O(1) index accessors -------------------------------------------------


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


def _symbols_in_file(symbol_index: Any, file_path: str) -> list[Any]:
    if hasattr(symbol_index, "find_in_file"):
        return symbol_index.find_in_file(file_path)
    return [
        s
        for s in (_get(symbol_index, "symbols", []) or [])
        if _get(s, "file_path") == file_path
    ]


def _symbols_by_qualified_name(
    symbol_index: Any, qualified_name: str
) -> list[Any]:
    if hasattr(symbol_index, "find_by_qualified_name"):
        return symbol_index.find_by_qualified_name(qualified_name)
    return [
        s
        for s in (_get(symbol_index, "symbols", []) or [])
        if _get(s, "qualified_name") == qualified_name
    ]


def _imports_from_file(import_index: Any, source_file: str) -> list[Any]:
    if hasattr(import_index, "find_from_file"):
        return import_index.find_from_file(source_file)
    return [
        r
        for r in (_get(import_index, "resolutions", []) or [])
        if _get(r, "source_file") == source_file
    ]


def _is_callable(symbol: Any) -> bool:
    return _get(symbol, "kind") in CALLABLE_KINDS


def _is_callable_or_class(symbol: Any) -> bool:
    return _is_callable(symbol) or _get(symbol, "kind") == "class"


def _strip_type_args(name: str) -> str:
    return _GENERIC_ARGS_RE.sub("", name).strip()


def _find_caller_symbol(
    symbol_index: Any,
    file_path: str,
    caller_name: str | None,
) -> Any | None:
    if not caller_name:
        return None

    in_file = _symbols_in_file(symbol_index, file_path)
    exact = [
        s
        for s in in_file
        if _is_callable(s) and _get(s, "qualified_name") == caller_name
    ]
    if len(exact) == 1:
        return exact[0]

    by_name = [
        s
        for s in in_file
        if _is_callable(s) and _get(s, "name") == caller_name
    ]
    return by_name[0] if len(by_name) == 1 else None


def _find_import_binding(
    file_imports: list[Any],
    local_name: str,
) -> Any | None:
    matches = [
        r for r in file_imports if _get(r, "local_name") == local_name
    ]
    return matches[0] if len(matches) == 1 else None


def _find_namespace_binding(
    file_imports: list[Any],
    namespace_name: str,
) -> Any | None:
    matches = [
        r
        for r in file_imports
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
    """
    Match Python namespace imports using Python's actual binding rules.

    Examples:
        import app.services.auth
        app.services.auth.login()

        import app.services.auth as auth
        auth.login()

        from app import auth
        auth.login()
    """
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

        # Normal binding: alias imports and from-import submodules.
        if local_name == object_name:
            matches.append(binding)
            continue

        # Unaliased dotted import:
        # import app.services.auth -> local_name="app", object_name="app.services.auth"
        if (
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
    pred = _is_callable_or_class if allow_class else _is_callable
    return [
        s
        for s in _symbols_in_file(symbol_index, file_path)
        if _get(s, "name") == name and pred(s)
    ]


def _find_method_on_class(
    symbol_index: Any,
    class_file: str,
    class_qualified_name: str,
    method_name: str,
) -> list[Any]:
    return [
        s
        for s in _symbols_in_file(symbol_index, class_file)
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
        s
        for s in _symbols_in_file(symbol_index, target_file)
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


# --- Language-specific helpers --------------------------------------------


def _resolve_self_method(
    resolution: CallResolution,
    symbol_index: Any,
    source_file: str,
    function_name: str,
) -> bool:
    """Resolve `self.foo()` / `this.foo()` / `cls.foo()` against enclosing class."""
    caller_sym = resolution.caller_symbol
    enclosing_class = (
        _get(caller_sym, "parent_qualified_name") if caller_sym else None
    )
    if not enclosing_class:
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


def _resolve_java_special_call(
    *,
    resolution: CallResolution,
    source_file: str,
    structure: dict[str, Any],
    function_name: str,
    call_type: str | None,
    file_imports: list[Any],
    symbol_index: Any,
) -> bool:
    """Handle Java constructors, same-class methods, same-package classes, and wildcards."""
    clean_name = _strip_type_args(function_name)
    package = (structure.get("metadata") or {}).get("package") or ""

    # 1. Constructor call: `new UserService(...)`
    if call_type == "constructor":
        # Check explicit import
        binding = _find_import_binding(file_imports, clean_name)
        if binding:
            target_file, sym, status = _find_target_from_import(
                symbol_index, binding
            )
            resolution.target_file = target_file
            if status == "external":
                resolution.status = "external"
                resolution.reason = "external_constructor"
            elif status == "resolved" and sym is not None:
                resolution.target_symbol = sym
                resolution.status = "resolved"
            else:
                resolution.status = (
                    status if status == "ambiguous" else "unresolved"
                )
                resolution.reason = f"constructor_{status}"
            return True

        # Check same-file or same-package class
        fqn = f"{package}.{clean_name}" if package else clean_name
        matches = [
            s
            for s in _symbols_by_qualified_name(symbol_index, fqn)
            if _get(s, "kind") == "class"
        ]
        if len(matches) == 1:
            resolution.target_file = _get(matches[0], "file_path")
            resolution.target_symbol = matches[0]
            resolution.status = "resolved"
            return True

        # Check wildcard-imported packages (collect all to detect ambiguity)
        wildcard_matches = []
        for imp in file_imports:
            if _get(imp, "reason") == "wildcard_package_import":
                pkg = _get(imp, "module_specifier")
                wildcard_matches.extend(
                    s
                    for s in _symbols_by_qualified_name(
                        symbol_index, f"{pkg}.{clean_name}"
                    )
                    if _get(s, "kind") == "class"
                )
        if len(wildcard_matches) == 1:
            resolution.target_file = _get(wildcard_matches[0], "file_path")
            resolution.target_symbol = wildcard_matches[0]
            resolution.status = "resolved"
            return True
        if len(wildcard_matches) > 1:
            resolution.status = "ambiguous"
            resolution.reason = "multiple_wildcard_constructor_targets"
            return True

        if clean_name in JAVA_BUILTIN_OBJECTS:
            resolution.status = "external"
            resolution.reason = "builtin_constructor"
            return True

        return False

    # 2. Unqualified call inside a Java class: `helper()` -> `this.helper()`
    if call_type == "direct" and not resolution.object_name:
        if _resolve_self_method(
            resolution, symbol_index, source_file, clean_name
        ):
            return True

    return False


def _resolve_cpp_special_call(
    *,
    resolution: CallResolution,
    source_file: str,
    function_name: str,
    call_type: str | None,
    file_imports: list[Any],
    symbol_index: Any,
) -> bool:
    """Handle C++ qualified calls (`ns::fn`), constructors, and `#include`d symbols."""
    clean_name = _strip_type_args(function_name)

    # 1. Qualified call: `Math::add()` or `app::util::run()`
    if call_type == "qualified":
        matches = [
            s
            for s in _symbols_by_qualified_name(symbol_index, clean_name)
            if _is_callable_or_class(s)
        ]
        if len(matches) == 1:
            resolution.target_file = _get(matches[0], "file_path")
            resolution.target_symbol = matches[0]
            resolution.status = "resolved"
            return True
        if len(matches) > 1:
            # Prefer a definition over a header declaration when both exist.
            defs = [
                m
                for m in matches
                if (_get(m, "metadata") or {}).get("is_definition")
            ]
            if len(defs) == 1:
                resolution.target_file = _get(defs[0], "file_path")
                resolution.target_symbol = defs[0]
                resolution.status = "resolved"
                return True
            resolution.status = "ambiguous"
            resolution.reason = "multiple_qualified_call_targets"
            return True
        return False

    # 2. Gather included repository files
    included_files = [
        _get(imp, "target_file")
        for imp in file_imports
        if _get(imp, "status") == "resolved" and _get(imp, "target_file")
    ]

    # 3. Constructor call: `new Foo()` or `Foo x(10);`
    if call_type == "constructor":
        search_files = [source_file, *included_files]
        matches = []
        for path in search_files:
            matches.extend(
                s
                for s in _symbols_in_file(symbol_index, path)
                if _get(s, "kind") == "class"
                and (
                    _get(s, "name") == clean_name
                    or _get(s, "qualified_name") == clean_name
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

    # 4. Direct call: check enclosing class first, then same file, then included headers
    if call_type == "direct" and not resolution.object_name:
        if _resolve_self_method(
            resolution, symbol_index, source_file, clean_name
        ):
            return True

        same_file = _find_symbol_by_name(
            symbol_index, source_file, clean_name, allow_class=True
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
        for inc_file in included_files:
            included_matches.extend(
                _find_symbol_by_name(
                    symbol_index, inc_file, clean_name, allow_class=True
                )
            )
        if len(included_matches) == 1:
            resolution.target_file = _get(included_matches[0], "file_path")
            resolution.target_symbol = included_matches[0]
            resolution.status = "resolved"
            return True
        if len(included_matches) > 1:
            resolution.status = "ambiguous"
            resolution.reason = "multiple_included_call_targets"
            return True

    return False


# --- Core call resolver ---------------------------------------------------


def _resolve_one_call(
    *,
    source_file: str,
    language: str,
    structure: dict[str, Any],
    call: dict[str, Any],
    file_imports: list[Any],
    symbol_index: Any,
) -> CallResolution:
    function_name = (
        call.get("function")
        or call.get("function_name")
        or call.get("name")
    )
    object_name = call.get("object")
    caller_name = call.get("caller")
    call_type = call.get("call_type")

    resolution = CallResolution(
        source_file=source_file,
        function_name=function_name or "<unknown>",
        caller_name=caller_name,
        caller_symbol=_find_caller_symbol(
            symbol_index, source_file, caller_name
        ),
        object_name=object_name,
        call_type=call_type,
        expression=call.get("expression"),
        line=call.get("line"),
        start_byte=call.get("start_byte"),
        end_byte=call.get("end_byte"),
    )

    if not function_name:
        resolution.reason = "call_name_missing"
        return resolution

    # 1. Built-in object method calls (Date.now(), System.out.println(), std::...)
    if object_name and _is_builtin_object(language, object_name):
        resolution.status = "external"
        resolution.reason = "builtin_method_call"
        return resolution

    # 2. Language-specific self/this/cls method calls
    if object_name and object_name in SELF_RECEIVERS.get(language, set()):
        if _resolve_self_method(
            resolution, symbol_index, source_file, function_name
        ):
            return resolution
        resolution.reason = "enclosing_class_method_not_found"
        return resolution

    # 3. Language-specific Java / C++ rules (constructors, qualified, includes)
    if language == "java" and _resolve_java_special_call(
        resolution=resolution,
        source_file=source_file,
        structure=structure,
        function_name=function_name,
        call_type=call_type,
        file_imports=file_imports,
        symbol_index=symbol_index,
    ):
        return resolution

    if language == "cpp" and _resolve_cpp_special_call(
        resolution=resolution,
        source_file=source_file,
        function_name=function_name,
        call_type=call_type,
        file_imports=file_imports,
        symbol_index=symbol_index,
    ):
        return resolution

    # 4. Calls with an explicit receiver (`obj.method()`)
    if object_name:
        # 4a. Namespace imports (including Python `import pkg.mod; pkg.mod.fn()`)
        namespace_binding = None

        if language == "python":
            namespace_matches = _find_python_namespace_bindings(
                file_imports, object_name
            )
        else:
            namespace_binding = _find_namespace_binding(
                file_imports, object_name
            )
            namespace_matches = (
                [namespace_binding] if namespace_binding else []
            )

        if len(namespace_matches) > 1:
            resolution.status = "ambiguous"
            resolution.reason = "multiple_namespace_import_bindings"
            return resolution

        if namespace_matches:
            namespace_binding = namespace_matches[0]

        if namespace_binding:
            binding_status = _get(namespace_binding, "status")
            target_file = _get(namespace_binding, "target_file") or _get(
                namespace_binding, "module_file"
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

        # 4b. Imported object/class methods (`User.findOne()`, `AuthService.verify()`)
        import_binding = _find_import_binding(file_imports, object_name)
        if import_binding:
            target_file, imported_symbol, binding_status = (
                _find_target_from_import(symbol_index, import_binding)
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
                resolution.reason = f"imported_receiver_{binding_status}"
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

        # 4c. Same-file class static/method call (`MyClass.helper()`)
        same_file_classes = [
            s
            for s in _symbols_in_file(symbol_index, source_file)
            if _get(s, "kind") == "class" and _get(s, "name") == object_name
        ]
        if len(same_file_classes) == 1:
            cls_sym = same_file_classes[0]
            matches = _find_method_on_class(
                symbol_index,
                source_file,
                _get(cls_sym, "qualified_name"),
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

    # 5. Built-in global function calls
    if _is_builtin_function(language, function_name):
        resolution.status = "external"
        resolution.reason = "builtin_function_call"
        return resolution

    # 6. Imported direct function or class instantiation calls
    allow_class = language in {"python", "java", "cpp"}
    import_binding = _find_import_binding(file_imports, function_name)
    if import_binding:
        target_file, imported_symbol, binding_status = (
            _find_target_from_import(symbol_index, import_binding)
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
        elif imported_symbol and (
            _is_callable_or_class(imported_symbol)
            if allow_class
            else _is_callable(imported_symbol)
        ):
            resolution.target_symbol = imported_symbol
            resolution.status = "resolved"
        else:
            resolution.reason = "imported_declaration_not_indexed"
        return resolution

    # 7. Same-file function (or class instantiation) calls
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
    Resolve function calls across all supported languages (JS/TS, Python, Java, C++).
    """
    result = CallResolutionIndex()
    indexed_files = _get(file_index, "files_by_path", {})

    for file_path, indexed_file in indexed_files.items():
        structure = _as_dict(_get(indexed_file, "structure", {}))
        language = _normalize_language(
            _get(indexed_file, "language", ""),
            file_path=file_path,
            structure=structure,
        )
        calls = structure.get("function_calls", []) or []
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
            )
            _create_resolution(result, resolution)

    return result