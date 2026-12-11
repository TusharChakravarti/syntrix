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


def _qualified_name(node: Any, name: str, source: bytes) -> str:
    parts = []
    current = node.parent
    while current is not None:
        if current.type == "class_declaration":
            parent_name = _node_name(current, source)
            if parent_name:
                parts.append(parent_name)
        current = current.parent
    parts.reverse()
    parts.append(name)
    return ".".join(parts)


def _parameter_name(node: Any, source: bytes) -> str:
    if node.type in {"object_pattern", "array_pattern"}:
        return get_node_text(node, source)
    return get_node_text(node, source)


def _extract_parameters(parameter_list: Any, source: bytes) -> list[dict[str, Any]]:
    parameters: list[dict[str, Any]] = []
    if parameter_list is None:
        return parameters

    def add(node: Any) -> None:
        if node.type in {"identifier", "shorthand_property_identifier_pattern"}:
            parameters.append({
                "name": _parameter_name(node, source),
                "kind": "positional",
                "annotation": None,
                "default": None,
                "required": True,
            })
        elif node.type == "assignment_pattern":
            left, right = _field(node, "left"), _field(node, "right")
            if left is not None:
                parameters.append({
                    "name": _parameter_name(left, source),
                    "kind": "destructured" if left.type in {"object_pattern", "array_pattern"} else "positional",
                    "annotation": None,
                    "default": get_node_text(right, source) if right is not None else None,
                    "required": False,
                })
        elif node.type == "rest_pattern":
            child = _children(node)
            if child:
                parameters.append({
                    "name": _parameter_name(child[0], source),
                    "kind": "variadic",
                    "annotation": None,
                    "default": None,
                    "required": False,
                })
        elif node.type in {"object_pattern", "array_pattern"}:
            parameters.append({
                "name": _parameter_name(node, source),
                "kind": "destructured",
                "annotation": None,
                "default": None,
                "required": True,
            })
        else:
            for child in _children(node):
                add(child)

    for child in _children(parameter_list):
        add(child)
    return parameters


FUNCTION_TYPES = {
    "function_declaration",
    "generator_function_declaration",
    "function_expression",
    "generator_function",
    "arrow_function",
    "method_definition",
}


def _function_name(node: Any, source: bytes) -> str | None:
    name = _node_name(node, source)
    if name:
        return name
    parent = node.parent
    if parent is not None and parent.type in {"variable_declarator", "assignment_expression"}:
        left = _field(parent, "name") or _field(parent, "left")
        if left is not None:
            return get_node_text(left, source)
    return None


def _extract_functions(root: Any, source: bytes) -> list[dict[str, Any]]:
    result = []
    for node in _walk(root):
        if node.type not in FUNCTION_TYPES or node.type == "method_definition":
            continue
        name = _function_name(node, source)
        if not name:
            continue
        params = _field(node, "parameters") or _field(node, "parameter")
        body = _field(node, "body")
        result.append({
            "name": name,
            "qualified_name": _qualified_name(node, name, source),
            "parameters": _extract_parameters(params, source),
            "type": None,
            "is_async": any(not c.is_named and c.type == "async" for c in node.children),
            "decorators": [],
            **_position(node),
            "nested_functions": [],
            "local_classes": [],
            "metadata": {
                "language": "javascript",
                "is_generator": "generator" in node.type,
                "is_arrow_function": node.type == "arrow_function",
                "is_declaration": node.type in {"function_declaration", "generator_function_declaration"},
                "is_definition": body is not None,
            },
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
            if member.type != "method_definition":
                continue
            method_name = _node_name(member, source)
            if not method_name:
                continue
            methods.append({
                "name": method_name,
                "qualified_name": f"{qualified}.{method_name}",
                "parameters": _extract_parameters(_field(member, "parameters"), source),
                "type": "constructor" if method_name == "constructor" else "method",
                "is_async": any(not c.is_named and c.type == "async" for c in member.children),
                "decorators": [],
                **_position(member),
                "nested_functions": [],
                "local_classes": [],
                "metadata": {
                    "language": "javascript",
                    "member_kind": "method",
                    "is_static": any(not c.is_named and get_node_text(c, source) == "static" for c in member.children),
                    "is_generator": "*" in get_node_text(member, source).split("(", 1)[0],
                },
            })

        classes.append({
            "name": name,
            "qualified_name": qualified,
            "bases": bases,
            "methods": methods,
            "nested_classes": [],
            **_position(node),
            "decorators": [],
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
            if child.type == "variable_declarator":
                name_node = _field(child, "name")
                if name_node is not None:
                    name = get_node_text(name_node, source)
                    result.append({"name": name, "alias": name, "kind": "variable", "is_type_only": False})
        return result
    return []


def _extract_imports_and_exports(root: Any, source: bytes):
    imports, exports = [], []
    for node in _walk(root):
        statement = get_node_text(node, source)
        stripped = statement.lstrip()

        if node.type == "import_statement":
            module = _module_path(_field(node, "source"), source)
            clause = _first_child(node, {"import_clause"})
            imports.append({
                "type": "import",
                "module": module,
                "names": _extract_import_names(clause, source),
                "alias": None,
                "is_relative": bool(module and module.startswith(".")),
                "is_type_only": False,
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "source_range": _source_range(node),
                "metadata": {"language": "javascript", "statement": statement},
            })

        elif node.type == "export_statement":
            declaration = _field(node, "declaration")
            clause = _first_child(node, {"export_clause"})
            module = _module_path(_field(node, "source"), source)
            normalized_statement = " ".join(stripped.split())
            is_default = normalized_statement.startswith("export default")

            names = (
                _extract_export_specifiers(clause, source)
                if clause is not None
                else _extract_declaration_export_names(declaration, source)
            )
            if not names and stripped.startswith("export *"):
                names = [{"name": "*", "alias": None, "kind": "namespace", "is_type_only": False}]

            if is_default:
                if names:
                    names[0]["alias"] = "default"
                    names[0]["is_default"] = True
                else:
                    # Handles: export default User
                    named_children = [
                        child for child in _children(node)
                        if child.type not in {
                            "export_clause",
                            "comment",
                        }
                    ]

                    local_name = None

                    for child in named_children:
                        if child.type == "identifier":
                            local_name = get_node_text(child, source)
                            break

                    if local_name:
                        names = [{
                            "name": local_name,
                            "alias": "default",
                            "kind": "default",
                            "is_type_only": False,
                            "is_default": True,
                        }]
                    else:
                        names = [{
                            "name": "default",
                            "alias": "default",
                            "kind": "default",
                            "is_type_only": False,
                            "is_default": True,
                        }]
            

            exports.append({
                "name": (names[0].get("alias") or names[0]["name"]) if names else None,
                "type": "export",
                "names": names,
                "module": module,
                "is_default": is_default,
                "is_reexport": module is not None,
                "is_type_only": False,
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "source_range": _source_range(node),
                "metadata": {"language": "javascript", "statement": statement},
            })
    return imports, exports


def _enclosing_caller(node: Any, source: bytes) -> str | None:
    current = node.parent
    while current is not None:
        if current.type in FUNCTION_TYPES:
            name = _function_name(current, source)
            if name:
                return _qualified_name(current, name, source)
        current = current.parent
    return None


def _extract_calls(root: Any, source: bytes) -> list[dict[str, Any]]:
    calls = []
    for node in _walk(root):
        if node.type != "call_expression":
            continue
        function_node = _field(node, "function")
        if function_node is None:
            continue
        function_name = get_node_text(function_node, source)
        object_name, call_type = None, "direct"
        if function_node.type == "member_expression":
            object_node = _field(function_node, "object")
            property_node = _field(function_node, "property")
            object_name = get_node_text(object_node, source) if object_node is not None else None
            if property_node is not None:
                function_name = get_node_text(property_node, source)
            call_type = "method"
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
                "message": f"Missing syntax element: {node.type}" if node.is_missing else "Syntax error",
                "source_range": _source_range(node),
                "node_type": node.type,
            })
    if root.has_error and not syntax_errors:
        syntax_errors.append({
            "message": "JavaScript syntax error detected",
            "source_range": _source_range(root),
            "node_type": "ERROR",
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
