from __future__ import annotations

from typing import Any

import tree_sitter_javascript as tsjavascript
from tree_sitter import Language, Parser


JAVASCRIPT_LANGUAGE = Language(tsjavascript.language())


def create_parser() -> Parser:
    return Parser(JAVASCRIPT_LANGUAGE)


def get_node_text(node: Any, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte:node.end_byte].decode(
        "utf-8", errors="replace"
    )


def _walk(node: Any):
    yield node
    for child in node.named_children:
        yield from _walk(child)


def _walk_all(node: Any):
    yield node
    for child in node.children:
        yield from _walk_all(child)


def _children(node: Any) -> list[Any]:
    return list(node.named_children) if node is not None else []


def _field(node: Any, name: str) -> Any:
    return node.child_by_field_name(name) if node is not None else None


def _field_text(node: Any, name: str, source: bytes) -> str | None:
    child = _field(node, name)
    return get_node_text(child, source) if child is not None else None


def _first_child(node: Any, types: set[str]) -> Any:
    return next((child for child in _children(node) if child.type in types), None)


def _position(node: Any) -> dict[str, int]:
    return {
        "start_line": node.start_point.row + 1,
        "end_line": node.end_point.row + 1,
        "start_byte": node.start_byte,
        "end_byte": node.end_byte,
    }


def _source_range(node: Any) -> dict[str, int]:
    return {
        "start_line": node.start_point.row + 1,
        "start_column": node.start_point.column + 1,
        "end_line": node.end_point.row + 1,
        "end_column": node.end_point.column + 1,
    }


def _module_path(node: Any, source: bytes) -> str | None:
    if node is None:
        return None
    value = get_node_text(node, source).strip()
    if len(value) >= 2 and value[0] in {"'", '"', "`"} and value[-1] == value[0]:
        value = value[1:-1]
    return value or None


def _node_name(node: Any, source: bytes) -> str | None:
    return _field_text(node, "name", source)


def _extract_decorators(node: Any, source: bytes) -> list[str]:
    return [
        get_node_text(child, source)
        for child in _children(node)
        if child.type == "decorator"
    ]


def _extract_binding_names(node: Any, source: bytes) -> list[str]:
    if node is None:
        return []
    if node.type in {"identifier", "shorthand_property_identifier_pattern"}:
        return [get_node_text(node, source)]
    if node.type == "pair_pattern":
        return _extract_binding_names(_field(node, "value"), source)
    if node.type in {"assignment_pattern", "object_assignment_pattern"}:
        return _extract_binding_names(_field(node, "left"), source)
    if node.type in {"object_pattern", "array_pattern", "rest_pattern"}:
        names: list[str] = []
        for child in _children(node):
            names.extend(_extract_binding_names(child, source))
        return names
    return []


FUNCTION_TYPES = {
    "function_declaration",
    "generator_function_declaration",
    "function_expression",
    "generator_function",
    "arrow_function",
    "method_definition",
}


def _object_owner_name(obj_node: Any, source: bytes) -> str | None:
    parent = obj_node.parent
    if parent is None:
        return None
    if parent.type == "variable_declarator":
        return _field_text(parent, "name", source)
    if parent.type == "assignment_expression":
        return _field_text(parent, "left", source)
    if parent.type == "pair":
        return _field_text(parent, "key", source)
    if parent.type == "field_definition":
        return _field_text(parent, "property", source)
    if parent.type == "export_statement":
        return "default"
    return None


def _function_name(node: Any, source: bytes) -> str | None:
    name = _node_name(node, source)
    if name:
        return name
    parent = node.parent
    if parent is None:
        return None
    if parent.type in {"variable_declarator", "assignment_expression"}:
        left = _field(parent, "name") or _field(parent, "left")
        if left is not None:
            return get_node_text(left, source)
    if parent.type == "pair":
        return _field_text(parent, "key", source)
    return None


def _qualified_name(node: Any, name: str, source: bytes) -> str:
    parts = []
    current = node.parent
    while current is not None:
        if current.type in {"class_declaration", "class"}:
            parent_name = _node_name(current, source)
            if not parent_name and current.parent is not None and current.parent.type == "variable_declarator":
                parent_name = _field_text(current.parent, "name", source)
            if parent_name:
                parts.append(parent_name)
        elif current.type in FUNCTION_TYPES:
            parent_name = _function_name(current, source)
            if parent_name:
                parts.append(parent_name)
        elif current.type == "field_definition":
            prop_name = _field_text(current, "property", source)
            if prop_name:
                parts.append(prop_name)
        elif current.type == "object":
            owner_name = _object_owner_name(current, source)
            if owner_name:
                parts.append(owner_name)
        current = current.parent
    parts.reverse()
    parts.append(name)
    return ".".join(parts)


def _extract_parameters(parameter_list: Any, source: bytes) -> list[dict[str, Any]]:
    parameters: list[dict[str, Any]] = []
    if parameter_list is None:
        return parameters

    def add(node: Any) -> None:
        if node.type in {"identifier", "shorthand_property_identifier_pattern"}:
            parameters.append({
                "name": get_node_text(node, source),
                "kind": "positional",
                "annotation": None,
                "default": None,
                "required": True,
            })
        elif node.type == "assignment_pattern":
            left, right = _field(node, "left"), _field(node, "right")
            if left is not None:
                parameters.append({
                    "name": get_node_text(left, source),
                    "kind": "destructured" if left.type in {"object_pattern", "array_pattern"} else "positional",
                    "annotation": None,
                    "default": get_node_text(right, source) if right is not None else None,
                    "required": False,
                })
        elif node.type == "rest_pattern":
            child = _children(node)
            if child:
                parameters.append({
                    "name": get_node_text(child[0], source),
                    "kind": "rest",
                    "annotation": None,
                    "default": None,
                    "required": False,
                })
        elif node.type in {"object_pattern", "array_pattern"}:
            parameters.append({
                "name": get_node_text(node, source),
                "kind": "destructured",
                "annotation": None,
                "default": None,
                "required": True,
            })
        else:
            for child in _children(node):
                add(child)

    if parameter_list.type == "identifier":
        add(parameter_list)
        return parameters

    for child in _children(parameter_list):
        add(child)
    return parameters


def _is_async(node: Any) -> bool:
    return any(not c.is_named and c.type == "async" for c in node.children)


def _is_static(node: Any, source: bytes) -> bool:
    return any(not c.is_named and get_node_text(c, source) == "static" for c in node.children)


def _is_generator_method(node: Any, source: bytes) -> bool:
    return any(not c.is_named and c.type == "*" for c in node.children) or (
        "*" in get_node_text(node, source).split("(", 1)[0]
    )


def _extract_functions(root: Any, source: bytes) -> list[dict[str, Any]]:
    result = []
    for node in _walk(root):
        if node.type not in FUNCTION_TYPES:
            continue

        parent = node.parent
        # Class methods and class field functions belong under ClassInfo.methods
        if node.type == "method_definition" and (parent is None or parent.type != "object"):
            continue
        if parent is not None and parent.type == "field_definition":
            continue

        name = _function_name(node, source)
        if not name:
            continue

        is_object_method = (
            (node.type == "method_definition" and parent is not None and parent.type == "object")
            or (parent is not None and parent.type == "pair" and parent.parent is not None and parent.parent.type == "object")
        )
        params = _field(node, "parameters") or _field(node, "parameter")
        body = _field(node, "body")
        metadata: dict[str, Any] = {
            "language": "javascript",
            "is_generator": (
                _is_generator_method(node, source)
                if node.type == "method_definition"
                else "generator" in node.type
            ),
            "is_arrow_function": node.type == "arrow_function",
            "is_declaration": node.type in {"function_declaration", "generator_function_declaration"},
            "is_definition": body is not None,
        }
        if is_object_method:
            metadata["member_kind"] = "object_method"

        result.append({
            "name": name,
            "qualified_name": _qualified_name(node, name, source),
            "parameters": _extract_parameters(params, source),
            "type": "object_method" if is_object_method else None,
            "is_async": _is_async(node),
            "decorators": [],
            **_position(node),
            "nested_functions": [],
            "local_classes": [],
            "metadata": metadata,
        })
    return result


def _extract_classes(root: Any, source: bytes) -> list[dict[str, Any]]:
    classes = []
    for node in _walk(root):
        if node.type not in {"class_declaration", "class"}:
            continue
        name = _node_name(node, source)
        if not name and node.parent is not None and node.parent.type == "variable_declarator":
            name = _field_text(node.parent, "name", source)
        if not name:
            continue

        qualified = _qualified_name(node, name, source)
        body = _field(node, "body")
        heritage = _first_child(node, {"class_heritage"})
        bases = []
        if heritage is not None:
            for child in _children(heritage):
                if child.type in {"identifier", "member_expression", "call_expression"}:
                    bases.append(get_node_text(child, source))

        methods = []
        for member in _children(body):
            if member.type == "method_definition":
                method_name = _node_name(member, source)
                if not method_name:
                    continue
                methods.append({
                    "name": method_name,
                    "qualified_name": f"{qualified}.{method_name}",
                    "parameters": _extract_parameters(_field(member, "parameters"), source),
                    "type": "constructor" if method_name == "constructor" else "method",
                    "is_async": _is_async(member),
                    "decorators": _extract_decorators(member, source),
                    **_position(member),
                    "nested_functions": [],
                    "local_classes": [],
                    "metadata": {
                        "language": "javascript",
                        "member_kind": "method",
                        "is_static": _is_static(member, source),
                        "is_generator": _is_generator_method(member, source),
                    },
                })
            elif member.type == "field_definition":
                value = _field(member, "value")
                if value is None or value.type not in {"arrow_function", "function_expression", "generator_function"}:
                    continue
                prop_name = _field_text(member, "property", source)
                if not prop_name:
                    continue
                params = _field(value, "parameters") or _field(value, "parameter")
                methods.append({
                    "name": prop_name,
                    "qualified_name": f"{qualified}.{prop_name}",
                    "parameters": _extract_parameters(params, source),
                    "type": "method",
                    "is_async": _is_async(value),
                    "decorators": _extract_decorators(member, source),
                    **_position(member),
                    "nested_functions": [],
                    "local_classes": [],
                    "metadata": {
                        "language": "javascript",
                        "member_kind": "field_function",
                        "is_static": _is_static(member, source),
                        "is_arrow_function": value.type == "arrow_function",
                        "is_generator": "generator" in value.type,
                    },
                })

        classes.append({
            "name": name,
            "qualified_name": qualified,
            "bases": bases,
            "methods": methods,
            "nested_classes": [],
            **_position(node),
            "decorators": _extract_decorators(node, source),
            "metadata": {"language": "javascript", "kind": "class"},
        })
    return classes


def _extract_import_names(clause: Any, source: bytes) -> list[dict[str, Any]]:
    names = []
    for child in _children(clause):
        if child.type == "identifier":
            local = get_node_text(child, source)
            names.append({"name": "default", "alias": local, "kind": "default", "is_type_only": False})
        elif child.type == "namespace_import":
            identifiers = [n for n in _children(child) if n.type == "identifier"]
            names.append({
                "name": "*",
                "alias": get_node_text(identifiers[-1], source) if identifiers else None,
                "kind": "namespace",
                "is_type_only": False,
            })
        elif child.type == "named_imports":
            for specifier in _children(child):
                if specifier.type != "import_specifier":
                    continue
                imported = _field_text(specifier, "name", source)
                local = _field_text(specifier, "alias", source)
                ids = [n for n in _children(specifier) if n.type in {"identifier", "property_identifier"}]
                if imported is None and ids:
                    imported = get_node_text(ids[0], source)
                if local is None and len(ids) > 1:
                    local = get_node_text(ids[-1], source)
                if imported:
                    names.append({"name": imported, "alias": local or imported, "kind": "named", "is_type_only": False})
    return names


def _extract_export_specifiers(clause: Any, source: bytes) -> list[dict[str, Any]]:
    names = []
    for specifier in _children(clause):
        if specifier.type == "export_specifier":
            local = _field_text(specifier, "name", source)
            exported = _field_text(specifier, "alias", source)
            ids = [n for n in _children(specifier) if n.type in {"identifier", "property_identifier"}]
            if local is None and ids:
                local = get_node_text(ids[0], source)
            if exported is None and len(ids) > 1:
                exported = get_node_text(ids[-1], source)
            if local:
                names.append({"name": local, "alias": exported or local, "kind": "named", "is_type_only": False})
        elif specifier.type == "namespace_export":
            ids = [n for n in _children(specifier) if n.type == "identifier"]
            names.append({
                "name": "*",
                "alias": get_node_text(ids[-1], source) if ids else None,
                "kind": "namespace",
                "is_type_only": False,
            })
    return names


def _extract_declaration_export_names(declaration: Any, source: bytes) -> list[dict[str, Any]]:
    if declaration is None:
        return []
    kinds = {
        "function_declaration": "function",
        "generator_function_declaration": "function",
        "class_declaration": "class",
    }
    if declaration.type in kinds:
        name = _field_text(declaration, "name", source)
        return [{"name": name, "alias": name, "kind": kinds[declaration.type], "is_type_only": False}] if name else []
    if declaration.type in {"lexical_declaration", "variable_declaration"}:
        result = []
        for child in _children(declaration):
            if child.type != "variable_declarator":
                continue
            for name in _extract_binding_names(_field(child, "name"), source):
                result.append({
                    "name": name,
                    "alias": name,
                    "kind": "variable",
                    "is_type_only": False,
                })
        return result
    return []


def _extract_imports_and_exports(root: Any, source: bytes):
    imports, exports = [], []
    for node in _walk(root):
        if node.type == "import_statement":
            statement = get_node_text(node, source)
            module = _module_path(_field(node, "source"), source)
            clause = _first_child(node, {"import_clause"})
            imports.append({
                "type": "import",
                "name": None,
                "alias": None,
                "module": module,
                "imports": _extract_import_names(clause, source),
                "is_relative": bool(module and module.startswith(".")),
                "is_type_only": False,
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "metadata": {
                    "language": "javascript",
                    "statement": statement,
                    "source_range": _source_range(node),
                },
            })

        elif node.type == "export_statement":
            statement = get_node_text(node, source)
            stripped = statement.lstrip()
            declaration = _field(node, "declaration")
            clause = _first_child(node, {"export_clause"})
            namespace_export = _first_child(node, {"namespace_export"})
            module = _module_path(_field(node, "source"), source)
            normalized_statement = " ".join(stripped.split())
            is_default = normalized_statement.startswith("export default")

            if clause is not None:
                symbols = _extract_export_specifiers(clause, source)
            elif namespace_export is not None:
                ids = [n for n in _children(namespace_export) if n.type == "identifier"]
                symbols = [{
                    "name": "*",
                    "alias": get_node_text(ids[-1], source) if ids else None,
                    "kind": "namespace",
                    "is_type_only": False,
                }]
            else:
                symbols = _extract_declaration_export_names(declaration, source)

            if not symbols and stripped.startswith("export *"):
                symbols = [{"name": "*", "alias": None, "kind": "namespace", "is_type_only": False}]

            if is_default:
                if symbols:
                    symbols[0]["alias"] = "default"
                else:
                    local_name = next(
                        (
                            get_node_text(child, source)
                            for child in _children(node)
                            if child.type == "identifier"
                        ),
                        None,
                    )
                    symbols = [{
                        "name": local_name or "default",
                        "alias": "default",
                        "kind": "default",
                        "is_type_only": False,
                    }]

            for sym in symbols:
                exports.append({
                    "name": sym["name"],
                    "kind": sym["kind"],
                    "alias": sym["alias"],
                    "module": module,
                    "is_default": is_default,
                    "is_reexport": module is not None,
                    "is_type_only": sym.get("is_type_only", False),
                    "start_line": node.start_point.row + 1,
                    "end_line": node.end_point.row + 1,
                    "metadata": {
                        "language": "javascript",
                        "statement": statement,
                        "source_range": _source_range(node),
                    },
                })
    return imports, exports


def _enclosing_caller(node: Any, source: bytes) -> str | None:
    current = node.parent
    while current is not None:
        if current.type in FUNCTION_TYPES:
            name = _function_name(current, source)
            if name:
                return _qualified_name(current, name, source)
        elif current.type == "field_definition":
            prop_name = _field_text(current, "property", source)
            if prop_name:
                return _qualified_name(current, prop_name, source)
        current = current.parent
    return None


def _extract_calls(root: Any, source: bytes) -> list[dict[str, Any]]:
    calls = []
    for node in _walk(root):
        if node.type not in {"call_expression", "new_expression"}:
            continue
        is_new = node.type == "new_expression"
        callee_node = _field(node, "constructor") if is_new else _field(node, "function")
        if callee_node is None:
            continue
        function_name = get_node_text(callee_node, source)
        object_name = None
        call_type = "constructor" if is_new else "direct"
        if callee_node.type == "member_expression":
            object_node = _field(callee_node, "object")
            property_node = _field(callee_node, "property")
            object_name = get_node_text(object_node, source) if object_node is not None else None
            if property_node is not None:
                function_name = get_node_text(property_node, source)
            call_type = "constructor" if is_new else "method"
        calls.append({
            "function": function_name,
            "object": object_name,
            "call_type": call_type,
            "expression": get_node_text(node, source),
            "caller": _enclosing_caller(node, source),
            "line": node.start_point.row + 1,
            "start_byte": node.start_byte,
            "end_byte": node.end_byte,
            "metadata": {"language": "javascript", "resolution": "unresolved"},
        })
    return calls


def parse_javascript_source(
    source_code: str,
    file_path: str | None = None,
    parser: Parser | None = None,
) -> dict[str, Any]:
    source = source_code.encode("utf-8")
    tree = (parser or create_parser()).parse(source)
    root = tree.root_node

    syntax_errors = []
    for node in _walk_all(root):
        if node.type == "ERROR" or node.is_missing:
            syntax_errors.append({
                "type": "missing" if node.is_missing else "error",
                "node_type": node.type,
                **_position(node),
            })
    if root.has_error and not syntax_errors:
        syntax_errors.append({
            "type": "error",
            "node_type": "ERROR",
            **_position(root),
        })

    imports, exports = _extract_imports_and_exports(root, source)
    return {
        "file_path": file_path,
        "language": "javascript",
        "has_syntax_errors": bool(syntax_errors),
        "syntax_errors": syntax_errors,
        "functions": _extract_functions(root, source),
        "classes": _extract_classes(root, source),
        "imports": imports,
        "exports": exports,
        "function_calls": _extract_calls(root, source),
        "metadata": {"parser": "tree-sitter-javascript"},
    }