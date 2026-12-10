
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


def _first_child(node: Any, types: set[str]):
    for child in node.named_children:
        if child.type in types:
            return child
    return None


def _position_fields(node: Any) -> dict[str, int]:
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


def _field_or_descendant(node: Any, field: str):
    result = node.child_by_field_name(field)

    if result is not None:
        return result

    for child in node.named_children:
        result = _field_or_descendant(child, field)
        if result is not None:
            return result

    return None


def _node_name(node: Any, source_bytes: bytes) -> str | None:
    name_node = node.child_by_field_name("name")

    if name_node is None:
        return None

    return get_node_text(name_node, source_bytes)


def _qualified_name(
    node: Any,
    name: str,
    source_bytes: bytes,
) -> str:
    parts = []
    current = node.parent

    while current is not None:
        if current.type == "class_declaration":
            class_name = _node_name(current, source_bytes)

            if class_name:
                parts.append(class_name)

        current = current.parent

    parts.reverse()
    parts.append(name)

    return ".".join(parts)


def _extract_parameters(
    parameter_list: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    if parameter_list is None:
        return []

    parameters = []

    def add_parameter(node: Any) -> None:
        if node.type in {
            "identifier",
            "shorthand_property_identifier_pattern",
        }:
            parameters.append({
                "name": get_node_text(node, source_bytes),
                "kind": "positional",
                "annotation": None,
                "default": None,
                "required": True,
            })
            return

        if node.type == "assignment_pattern":
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")

            if left is not None:
                parameters.append({
                    "name": get_node_text(left, source_bytes),
                    "kind": "positional",
                    "annotation": None,
                    "default": (
                        get_node_text(right, source_bytes)
                        if right else None
                    ),
                    "required": False,
                })
            return

        if node.type == "rest_pattern":
            argument = node.named_children[0] if node.named_children else None

            if argument is not None:
                parameters.append({
                    "name": get_node_text(argument, source_bytes),
                    "kind": "variadic",
                    "annotation": None,
                    "default": None,
                    "required": False,
                })
            return

        # Destructured parameters are retained as source expressions.
        if node.type in {
            "object_pattern",
            "array_pattern",
        }:
            parameters.append({
                "name": get_node_text(node, source_bytes),
                "kind": "destructured",
                "annotation": None,
                "default": None,
                "required": True,
            })
            return

        for child in node.named_children:
            add_parameter(child)

    for child in parameter_list.named_children:
        add_parameter(child)

    return parameters


def _function_name(
    node: Any,
    source_bytes: bytes,
) -> str | None:
    name = _node_name(node, source_bytes)

    if name:
        return name

    parent = node.parent

    if parent is not None and parent.type in {
        "variable_declarator",
        "assignment_expression",
    }:
        left = parent.child_by_field_name("name")
        if left is None:
            left = parent.child_by_field_name("left")

        if left is not None:
            return get_node_text(left, source_bytes)

    return None


def _extract_functions(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    functions = []

    function_types = {
        "function_declaration",
        "generator_function_declaration",
        "function_expression",
        "generator_function",
        "arrow_function",
        "method_definition",
    }

    for node in _walk(root):
        if node.type not in function_types:
            continue

        name = _function_name(node, source_bytes)

        # Class methods are stored under their class, not as top-level functions.
        if node.type == "method_definition":
            continue

        if not name:
            continue

        parameters_node = node.child_by_field_name("parameters")

        if parameters_node is None:
            parameters_node = node.child_by_field_name("parameter")

        if parameters_node is None and node.type == "arrow_function":
            parameters_node = node.child_by_field_name("parameter")

        body = node.child_by_field_name("body")

        functions.append({
            "name": name,
            "qualified_name": _qualified_name(
                node, name, source_bytes
            ),
            "parameters": _extract_parameters(
                parameters_node, source_bytes
            ),
            "type": None,
            "is_async": any(
                child.type == "async"
                for child in node.children
            ),
            "decorators": [],
            **_position_fields(node),
            "nested_functions": [],
            "local_classes": [],
            "metadata": {
                "language": "javascript",
                "is_generator": "generator" in node.type,
                "is_arrow_function": node.type == "arrow_function",
                "is_declaration": node.type in {
                    "function_declaration",
                    "generator_function_declaration",
                },
                "is_definition": body is not None,
            },
        })

    return functions


CLASS_TYPES = {
    "class_declaration",
    "class",
}


def _extract_classes(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    classes = []

    for node in _walk(root):
        if node.type not in CLASS_TYPES:
            continue

        name = _node_name(node, source_bytes)

        if not name:
            parent = node.parent

            if parent is not None and parent.type == "variable_declarator":
                name_node = parent.child_by_field_name("name")
                name = (
                    get_node_text(name_node, source_bytes)
                    if name_node else None
                )

        if not name:
            continue

        qualified = _qualified_name(node, name, source_bytes)

        body = node.child_by_field_name("body")

        heritage = _first_child(node, {"class_heritage"})

        bases = []

        if heritage is not None:
            for child in heritage.named_children:
                if child.type == "identifier":
                    bases.append(get_node_text(child, source_bytes))
                elif child.type in {
                    "member_expression",
                    "call_expression",
                    "generic_type",
                }:
                    bases.append(get_node_text(child, source_bytes))

       

        methods = []

        if body is not None:
            for member in body.named_children:
                if member.type != "method_definition":
                    continue

                method_name = _node_name(member, source_bytes)

                if not method_name:
                    continue

                parameters_node = member.child_by_field_name(
                    "parameters"
                )

                methods.append({
                    "name": method_name,
                    "qualified_name": f"{qualified}.{method_name}",
                    "parameters": _extract_parameters(
                        parameters_node, source_bytes
                    ),
                    "type": None,
                    "is_async": any(
                        child.type == "async"
                        for child in member.children
                    ),
                    "decorators": [],
                    **_position_fields(member),
                    "nested_functions": [],
                    "local_classes": [],
                    "metadata": {
                        "language": "javascript",
                        "member_kind": "method",
                        "is_static": any(
                            get_node_text(child, source_bytes) == "static"
                            for child in member.children
                            if not child.is_named
                        ),
                        "is_generator": "*" in get_node_text(
                            member, source_bytes
                        ).split("(", 1)[0],
                    },
                })

        classes.append({
            "name": name,
            "qualified_name": qualified,
            "bases": bases,
            "methods": methods,
            "nested_classes": [],
            **_position_fields(node),
            "decorators": [],
            "metadata": {
                "language": "javascript",
                "kind": "class",
            },
        })

    return classes


def _extract_imports_and_exports(
    root: Any,
    source_bytes: bytes,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    imports = []
    exports = []

    for node in _walk(root):
        if node.type == "import_statement":
            source = node.child_by_field_name("source")

            imports.append({
                "type": "import",
                "module": (
                    get_node_text(source, source_bytes)
                    if source else get_node_text(node, source_bytes)
                ),
                "names": [],
                "alias": None,
                "is_relative": (
                    get_node_text(source, source_bytes).startswith(".")
                    if source else False
                ),
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "source_range": _source_range(node),
                "metadata": {
                    "language": "javascript",
                    "statement": get_node_text(node, source_bytes),
                },
            })

        elif node.type == "export_statement":
            declaration = node.child_by_field_name("declaration")

            exports.append({
                "name": (
                    get_node_text(declaration, source_bytes)
                    if declaration else get_node_text(node, source_bytes)
                ),
                "type": "export",
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "source_range": _source_range(node),
                "metadata": {
                    "language": "javascript",
                    "statement": get_node_text(node, source_bytes),
                },
            })

    return imports, exports


def _enclosing_caller(
    node: Any,
    source_bytes: bytes,
) -> str | None:
    current = node.parent

    while current is not None:
        if current.type in {
            "function_declaration",
            "function_expression",
            "generator_function",
            "arrow_function",
            "method_definition",
        }:
            name = _function_name(current, source_bytes)

            if name:
                return _qualified_name(current, name, source_bytes)

        current = current.parent

    return None


def _extract_calls(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    calls = []

    for node in _walk(root):
        if node.type != "call_expression":
            continue

        function_node = node.child_by_field_name("function")

        if function_node is None:
            continue

        object_name = None
        function_name = get_node_text(function_node, source_bytes)
        call_type = "direct"

        if function_node.type == "member_expression":
            object_node = function_node.child_by_field_name("object")
            property_node = function_node.child_by_field_name("property")

            object_name = (
                get_node_text(object_node, source_bytes)
                if object_node else None
            )

            if property_node is not None:
                function_name = get_node_text(
                    property_node, source_bytes
                )

            call_type = "method"

        calls.append({
            "function": function_name,
            "object": object_name,
            "call_type": call_type,
            "expression": get_node_text(node, source_bytes),
            "caller": _enclosing_caller(node, source_bytes),
            "line": node.start_point.row + 1,
            "start_byte": node.start_byte,
            "end_byte": node.end_byte,
            "metadata": {
                "language": "javascript",
                "resolution": "unresolved",
            },
        })

    return calls


def parse_javascript_source(
    source_code: str,
    file_path: str | None = None,
    parser: Parser | None = None,
) -> dict[str, Any]:
    source_bytes = source_code.encode("utf-8")
    parser = parser or create_parser()

    tree = parser.parse(source_bytes)
    root = tree.root_node

    syntax_errors = []

    for node in _walk_all(root):
        if node.type == "ERROR" or node.is_missing:
            syntax_errors.append({
                "message": (
                    f"Missing syntax element: {node.type}"
                    if node.is_missing else "Syntax error"
                ),
                "source_range": _source_range(node),
                "node_type": node.type,
            })

    if root.has_error and not syntax_errors:
        syntax_errors.append({
            "message": "JavaScript syntax error detected",
            "source_range": _source_range(root),
            "node_type": "ERROR",
        })

    imports, exports = _extract_imports_and_exports(
        root, source_bytes
    )

    return {
        "file_path": file_path,
        "language": "javascript",
        "has_syntax_errors": bool(syntax_errors),
        "syntax_errors": syntax_errors,
        "functions": _extract_functions(root, source_bytes),
        "classes": _extract_classes(root, source_bytes),
        "imports": imports,
        "exports": exports,
        "function_calls": _extract_calls(root, source_bytes),
        "metadata": {
            "parser": "tree-sitter-javascript",
        },
    }
