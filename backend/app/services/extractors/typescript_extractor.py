
from __future__ import annotations

from typing import Any

import tree_sitter_typescript as tstypescript
from tree_sitter import Language, Parser


TYPESCRIPT_LANGUAGE = Language(tstypescript.language_typescript())
TSX_LANGUAGE = Language(tstypescript.language_tsx())


def create_parser(tsx: bool = False) -> Parser:
    return Parser(TSX_LANGUAGE if tsx else TYPESCRIPT_LANGUAGE)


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


def _field_text(
    node: Any,
    field: str,
    source_bytes: bytes,
) -> str | None:
    child = node.child_by_field_name(field)
    return get_node_text(child, source_bytes) if child else None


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


def _node_name(node: Any, source_bytes: bytes) -> str | None:
    name = node.child_by_field_name("name")
    return get_node_text(name, source_bytes) if name else None


def _qualified_name(
    node: Any,
    name: str,
    source_bytes: bytes,
) -> str:
    parts = []
    current = node.parent

    while current is not None:
        if current.type in {
            "class_declaration",
            "interface_declaration",
            "enum_declaration",
        }:
            parent_name = _node_name(current, source_bytes)
            if parent_name:
                parts.append(parent_name)

        current = current.parent

    parts.reverse()
    parts.append(name)
    return ".".join(parts)


def _parameter_name(node: Any, source_bytes: bytes) -> str:
    pattern = node.child_by_field_name("pattern")

    if pattern is not None:
        return get_node_text(pattern, source_bytes)

    name = node.child_by_field_name("name")

    if name is not None:
        return get_node_text(name, source_bytes)

    return get_node_text(node, source_bytes)


def _extract_parameters(
    parameter_list: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    if parameter_list is None:
        return []

    parameters = []

    for node in parameter_list.named_children:
        if node.type not in {
            "required_parameter",
            "optional_parameter",
            "rest_parameter",
        }:
            continue

        pattern = node.child_by_field_name("pattern")
        if pattern is None:
            pattern = node.child_by_field_name("name")

        type_node = node.child_by_field_name("type")
        value_node = node.child_by_field_name("value")

        is_rest = node.type == "rest_parameter"
        is_optional = (
            node.type == "optional_parameter"
            or any(
                not child.is_named and child.type == "?"
                for child in node.children
            )
        )

        parameters.append({
            "name": (
                get_node_text(pattern, source_bytes)
                if pattern else get_node_text(node, source_bytes)
            ),
            "kind": (
                "rest" if is_rest
                else "destructured" if pattern and pattern.type in {
                    "object_pattern", "array_pattern"
                }
                else "positional"
            ),
            "annotation": (
                get_node_text(type_node, source_bytes)
                if type_node else None
            ),
            "default": (
                get_node_text(value_node, source_bytes)
                if value_node else None
            ),
            "required": not is_optional and not is_rest
            and value_node is None,
        })

    return parameters


FUNCTION_TYPES = {
    "function_declaration",
    "generator_function_declaration",
    "function_expression",
    "generator_function",
    "arrow_function",
    "method_definition",
}


def _function_name(
    node: Any,
    source_bytes: bytes,
) -> str | None:
    name = _node_name(node, source_bytes)

    if name:
        return name

    parent = node.parent

    if parent is not None and parent.type == "variable_declarator":
        name_node = parent.child_by_field_name("name")
        if name_node is not None:
            return get_node_text(name_node, source_bytes)

    if parent is not None and parent.type == "assignment_expression":
        left = parent.child_by_field_name("left")
        if left is not None:
            return get_node_text(left, source_bytes)

    return None


def _contains_jsx(node: Any) -> bool:
    return any(
        child.type in {
            "jsx_element",
            "jsx_self_closing_element",
            "jsx_fragment",
        }
        for child in _walk(node)
    )


def _extract_functions(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    functions = []

    for node in _walk(root):
        if node.type not in FUNCTION_TYPES:
            continue

        # Class methods are collected under their class.
        if node.type == "method_definition":
            continue

        name = _function_name(node, source_bytes)

        if not name:
            continue

        parameters_node = node.child_by_field_name("parameters")
        body = node.child_by_field_name("body")
        return_type = node.child_by_field_name("return_type")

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
                not child.is_named and child.type == "async"
                for child in node.children
            ),
            "decorators": [],
            **_position_fields(node),
            "nested_functions": [],
            "local_classes": [],
            "metadata": {
                "language": "typescript",
                "return_type": (
                    get_node_text(return_type, source_bytes)
                    if return_type else None
                ),
                "type_parameters": _field_text(
                    node, "type_parameters", source_bytes
                ),
                "is_arrow_function": node.type == "arrow_function",
                "is_generator": "generator" in node.type,
                "is_declaration": node.type in {
                    "function_declaration",
                    "generator_function_declaration",
                },
                "is_definition": body is not None,
                "contains_jsx": _contains_jsx(node),
            },
        })

    return functions


def _extract_class_methods(
    body: Any,
    class_qualified_name: str,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    methods = []

    if body is None:
        return methods

    for member in body.named_children:
        if member.type != "method_definition":
            continue

        name = _node_name(member, source_bytes)

        if not name:
            continue

        parameters = member.child_by_field_name("parameters")
        return_type = member.child_by_field_name("return_type")

        methods.append({
            "name": name,
            "qualified_name": f"{class_qualified_name}.{name}",
            "parameters": _extract_parameters(
                parameters, source_bytes
            ),
            "type": (
                "constructor" if name == "constructor" else "method"
            ),
            "is_async": any(
                not child.is_named and child.type == "async"
                for child in member.children
            ),
            "decorators": [],
            **_position_fields(member),
            "nested_functions": [],
            "local_classes": [],
            "metadata": {
                "language": "typescript",
                "return_type": (
                    get_node_text(return_type, source_bytes)
                    if return_type else None
                ),
                "type_parameters": _field_text(
                    member, "type_parameters", source_bytes
                ),
                "is_static": any(
                    child.type == "static"
                    for child in member.children
                ),
                "is_generator": "generator" in member.type,
            },
        })

    return methods


def _heritage_types(
    node: Any,
    source_bytes: bytes,
) -> list[str]:
    result = []

    for child in node.named_children:
        if child.type in {
            "extends_clause",
            "implements_clause",
        }:
            result.append(get_node_text(child, source_bytes))

    return result


def _extract_classes(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    classes = []

    declaration_types = {
        "class_declaration",
        "interface_declaration",
        "enum_declaration",
    }

    for node in _walk(root):
        if node.type not in declaration_types:
            continue

        name = _node_name(node, source_bytes)

        if not name:
            continue

        body = node.child_by_field_name("body")
        qualified = _qualified_name(node, name, source_bytes)

        methods = _extract_class_methods(
            body, qualified, source_bytes
        )

        kind = {
            "class_declaration": "class",
            "interface_declaration": "interface",
            "enum_declaration": "enum",
        }[node.type]

        metadata = {
            "language": "typescript",
            "kind": kind,
        }

        type_parameters = _field_text(
            node, "type_parameters", source_bytes
        )

        if type_parameters:
            metadata["type_parameters"] = type_parameters

        if kind == "interface" and body is not None:
            metadata["members"] = [
                get_node_text(member, source_bytes)
                for member in body.named_children
                if member.type in {
                    "property_signature",
                    "method_signature",
                    "call_signature",
                    "index_signature",
                }
            ]

        if kind == "enum" and body is not None:
            metadata["members"] = [
                get_node_text(member, source_bytes)
                for member in body.named_children
            ]

        classes.append({
            "name": name,
            "qualified_name": qualified,
            "bases": _heritage_types(node, source_bytes),
            "methods": methods,
            "nested_classes": [],
            **_position_fields(node),
            "decorators": [],
            "metadata": metadata,
        })

    return classes


def _extract_type_aliases(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    aliases = []

    for node in _walk(root):
        if node.type != "type_alias_declaration":
            continue

        name = _node_name(node, source_bytes)
        value = node.child_by_field_name("value")

        if not name:
            continue

        aliases.append({
            "name": name,
            "value": (
                get_node_text(value, source_bytes)
                if value else None
            ),
            "type_parameters": _field_text(
                node, "type_parameters", source_bytes
            ),
            **_position_fields(node),
        })

    return aliases


def _extract_imports_and_exports(
    root: Any,
    source_bytes: bytes,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    imports = []
    exports = []

    for node in _walk(root):
        if node.type == "import_statement":
            source = node.child_by_field_name("source")
            clause = _first_child(node, {"import_clause"})

            imported_names = []

            if clause is not None:
                for child in _walk(clause):
                    if child.type == "import_specifier":
                        original = child.child_by_field_name("name")
                        alias = child.child_by_field_name("alias")

                        imported_names.append({
                            "name": (
                                get_node_text(original, source_bytes)
                                if original else None
                            ),
                            "alias": (
                                get_node_text(alias, source_bytes)
                                if alias else None
                            ),
                        })
                    elif child.type == "namespace_import":
                        imported_names.append({
                            "name": get_node_text(child, source_bytes),
                            "alias": None,
                            "kind": "namespace",
                        })

            module = (
                get_node_text(source, source_bytes)
                if source else None
            )

            imports.append({
                "type": "import",
                "module": module,
                "imports": imported_names,
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "metadata": {
                    "language": "typescript",
                    "statement": get_node_text(node, source_bytes),
                    "is_type_only": "type" in get_node_text(
                        node, source_bytes
                    ).split(),
                },
            })

        elif node.type == "export_statement":
            declaration = node.child_by_field_name("declaration")

            if declaration is not None:
                name = _node_name(declaration, source_bytes)

                if name is None and declaration.type == "lexical_declaration":
                    declarator = _first_child(
                        declaration, {"variable_declarator"}
                    )
                    name = (
                        _field_text(declarator, "name", source_bytes)
                        if declarator else None
                    )

                exports.append({
                    "name": name or get_node_text(
                        declaration, source_bytes
                    ),
                    "kind": declaration.type,
                    "start_line": node.start_point.row + 1,
                    "end_line": node.end_point.row + 1,
                    "metadata": {
                        "language": "typescript",
                        "statement": get_node_text(node, source_bytes),
                        "is_default": "default" in get_node_text(
                            node, source_bytes
                        ).split(),
                    },
                })
            else:
                exports.append({
                    "name": get_node_text(node, source_bytes),
                    "kind": "export_clause",
                    "start_line": node.start_point.row + 1,
                    "end_line": node.end_point.row + 1,
                    "metadata": {
                        "language": "typescript",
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
        if current.type in FUNCTION_TYPES:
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

        function_name = get_node_text(function_node, source_bytes)
        object_name = None
        call_type = "direct"

        if function_node.type in {
            "member_expression",
            "optional_chain",
        }:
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
                "language": "typescript",
                "resolution": "unresolved",
            },
        })

    return calls


def parse_typescript_source(
    source_code: str,
    file_path: str | None = None,
    parser: Parser | None = None,
    tsx: bool = False,
) -> dict[str, Any]:
    source_bytes = source_code.encode("utf-8")
    parser = parser or create_parser(tsx=tsx)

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
            "message": "TypeScript syntax error detected",
            "source_range": _source_range(root),
            "node_type": "ERROR",
        })

    imports, exports = _extract_imports_and_exports(
        root, source_bytes
    )

    return {
        "file_path": file_path,
        "language": "typescript",
        "has_syntax_errors": bool(syntax_errors),
        "syntax_errors": syntax_errors,
        "functions": _extract_functions(root, source_bytes),
        "classes": _extract_classes(root, source_bytes),
        "imports": imports,
        "exports": exports,
        "function_calls": _extract_calls(root, source_bytes),
        "metadata": {
            "parser": (
                "tree-sitter-tsx" if tsx
                else "tree-sitter-typescript"
            ),
            "type_aliases": _extract_type_aliases(
                root, source_bytes
            ),
        },
    }
