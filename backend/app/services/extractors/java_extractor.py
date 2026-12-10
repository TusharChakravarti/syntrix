
from __future__ import annotations

from typing import Any

import tree_sitter_java as tsjava
from tree_sitter import Language, Parser

JAVA_LANGUAGE = Language(tsjava.language())


def create_parser() -> Parser:
    return Parser(JAVA_LANGUAGE)


def get_node_text(node: Any, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte:node.end_byte].decode(
        "utf-8", errors="replace"
    )


def _walk(node: Any):
    yield node
    for child in node.named_children:
        yield from _walk(child)



def _walk_all(node: Any):
    """Traverse every CST child, including anonymous and missing nodes."""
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

def _package_name(root: Any, source_bytes: bytes) -> str:
    package = _first_child(root, {"package_declaration"})

    if package is None:
        return ""

    # Java grammar stores the package name as a scoped_identifier,
    # rather than a field named "name".
    for child in package.named_children:
        if child.type in {"identifier", "scoped_identifier"}:
            return get_node_text(child, source_bytes)

    return ""




CLASS_TYPES = {
    "class_declaration",
    "interface_declaration",
    "enum_declaration",
    "record_declaration",
    "annotation_type_declaration",
}


def _enclosing_class_names(
    node: Any,
    source_bytes: bytes,
) -> list[str]:
    ancestors = []
    current = node.parent

    while current is not None:
        if current.type in CLASS_TYPES:
            name = _node_name(current, source_bytes)
            if name:
                ancestors.append(name)

        current = current.parent

    return list(reversed(ancestors))


def _qualified_name(
    node: Any,
    name: str,
    package: str,
    source_bytes: bytes,
) -> str:
    parts = []

    if package:
        parts.append(package)

    parts.extend(_enclosing_class_names(node, source_bytes))
    parts.append(name)

    return ".".join(parts)



def _annotations_and_modifiers(
    node: Any,
    source_bytes: bytes,
) -> tuple[list[str], list[str]]:
    modifiers_node = _first_child(node, {"modifiers"})

    if modifiers_node is None:
        return [], []

    annotations = []
    modifiers = []

    for child in modifiers_node.children:
        value = get_node_text(child, source_bytes)

        if child.type in {"annotation", "marker_annotation"}:
            annotations.append(value)
        elif not child.is_named and value.strip():
            modifiers.append(value.strip())

    return annotations, modifiers



def _extract_parameters(
    parameter_list: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    if parameter_list is None:
        return []

    parameters = []

    parameter_types = {
        "formal_parameter",
        "spread_parameter",
        "receiver_parameter",
    }

    for child in parameter_list.named_children:
        if child.type not in parameter_types:
            continue

        name_node = child.child_by_field_name("name")
        type_node = child.child_by_field_name("type")

        # Receiver parameters can have a different CST shape.
        if name_node is None:
            name_node = _field_or_descendant(child, "name")

        if type_node is None:
            type_node = _field_or_descendant(child, "type")

        parameters.append({
            "name": (
                get_node_text(name_node, source_bytes)
                if name_node else None
            ),
            "kind": (
                "variadic"
                if child.type == "spread_parameter"
                else "positional"
            ),
            "annotation": (
                get_node_text(type_node, source_bytes)
                if type_node else None
            ),
            "default": None,
            "required": True,
        })

    return parameters


def _extract_method(
    node: Any,
    package: str,
    source_bytes: bytes,
    class_name: str,
) -> dict[str, Any] | None:
    name = _node_name(node, source_bytes)

    if not name:
        return None

    parameters_node = node.child_by_field_name("parameters")
    body = node.child_by_field_name("body")
    return_type = node.child_by_field_name("type")
    annotations, modifiers = _annotations_and_modifiers(
        node, source_bytes
    )

    qualified_class = _qualified_name(
        node.parent.parent,
        class_name,
        package,
        source_bytes,
    )

    return {
        "name": name,
        "qualified_name": f"{qualified_class}.{name}",
        "parameters": _extract_parameters(
            parameters_node, source_bytes
        ),
        "type": (
            get_node_text(return_type, source_bytes)
            if return_type else None
        ),
        "is_async": False,
        "decorators": annotations,
        **_position_fields(node),
        "nested_functions": [],
        "local_classes": [],
        "metadata": {
            "language": "java",
            "member_kind": "method",
            "modifiers": modifiers,
            "annotations": annotations,
            "is_declaration": body is None,
            "is_definition": body is not None,
            "type_parameters": (
                get_node_text(
                    node.child_by_field_name("type_parameters"),
                    source_bytes,
                )
                if node.child_by_field_name("type_parameters")
                else None
            ),
        },
    }


def _extract_constructor(
    node: Any,
    package: str,
    source_bytes: bytes,
    class_name: str,
) -> dict[str, Any] | None:
    name = _node_name(node, source_bytes)

    if not name:
        return None

    parameters_node = node.child_by_field_name("parameters")
    body = node.child_by_field_name("body")
    annotations, modifiers = _annotations_and_modifiers(
        node, source_bytes
    )

    qualified_class = _qualified_name(
        node.parent.parent,
        class_name,
        package,
        source_bytes,
    )

    return {
        "name": name,
        "qualified_name": f"{qualified_class}.{name}",
        "parameters": _extract_parameters(
            parameters_node, source_bytes
        ),
        "type": None,
        "is_async": False,
        "decorators": annotations,
        **_position_fields(node),
        "nested_functions": [],
        "local_classes": [],
        "metadata": {
            "language": "java",
            "member_kind": "constructor",
            "modifiers": modifiers,
            "annotations": annotations,
            "is_declaration": body is None,
            "is_definition": body is not None,
        },
    }


def _extract_classes(
    root: Any,
    package: str,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    classes = []

    for node in _walk(root):
        if node.type not in CLASS_TYPES:
            continue

        name = _node_name(node, source_bytes)
        if not name:
            continue

        qualified = _qualified_name(
            node, name, package, source_bytes
        )

        annotations, modifiers = _annotations_and_modifiers(
            node, source_bytes
        )

        bases = []

        superclass = node.child_by_field_name("superclass")
        if superclass is not None:
            bases.append(get_node_text(superclass, source_bytes))

        interfaces = node.child_by_field_name("interfaces")
        if interfaces is not None:
            for child in interfaces.named_children:
                bases.append(get_node_text(child, source_bytes))

        methods = []
        body = node.child_by_field_name("body")

        if body is not None:
            for member in body.named_children:
                if member.type == "method_declaration":
                    method = _extract_method(
                        member, package, source_bytes, name
                    )
                    if method:
                        methods.append(method)

                elif member.type in {
                    "constructor_declaration",
                    "compact_constructor_declaration",
                }:
                    constructor = _extract_constructor(
                        member, package, source_bytes, name
                    )
                    if constructor:
                        methods.append(constructor)

        type_parameters = node.child_by_field_name("type_parameters")

        classes.append({
            "name": name,
            "qualified_name": qualified,
            "bases": bases,
            "methods": methods,
            "nested_classes": [],
            **_position_fields(node),
            "decorators": annotations,
            "metadata": {
                "language": "java",
                "kind": node.type.removesuffix("_declaration"),
                "modifiers": modifiers,
                "annotations": annotations,
                "type_parameters": (
                    get_node_text(type_parameters, source_bytes)
                    if type_parameters else None
                ),
            },
        })

    return classes


def _extract_imports(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    imports = []

    for node in _walk(root):
        if node.type != "import_declaration":
            continue

        imports.append({
            "type": "import",
            "module": get_node_text(node, source_bytes),
            "names": [],
            "alias": None,
            "is_relative": False,
            "start_line": node.start_point.row + 1,
            "end_line": node.end_point.row + 1,
            "source_range": _source_range(node),
            "metadata": {
                "language": "java",
                "is_static": "static" in get_node_text(node, source_bytes),
                "is_wildcard": "*" in get_node_text(node, source_bytes),
            },
        })

    return imports


def _enclosing_caller(
    node: Any,
    package: str,
    source_bytes: bytes,
) -> str | None:
    current = node.parent

    while current is not None:
        if current.type in {
            "method_declaration",
            "constructor_declaration",
            "compact_constructor_declaration",
            "lambda_expression",
        }:
            if current.type == "lambda_expression":
                current = current.parent
                continue

            name = _node_name(current, source_bytes)
            if not name:
                return None

            return _qualified_name(
                current, name, package, source_bytes
            )

        current = current.parent

    return None


def _extract_calls(
    root: Any,
    package: str,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    calls = []

    for node in _walk(root):
        if node.type == "method_invocation":
            name_node = node.child_by_field_name("name")
            object_node = node.child_by_field_name("object")

            if name_node is None:
                continue

            function_name = get_node_text(name_node, source_bytes)
            object_name = (
                get_node_text(object_node, source_bytes)
                if object_node else None
            )

            calls.append({
                "function": function_name,
                "object": object_name,
                "call_type": "method" if object_node else "direct",
                "expression": get_node_text(node, source_bytes),
                "caller": _enclosing_caller(
                    node, package, source_bytes
                ),
                "line": node.start_point.row + 1,
                "start_byte": node.start_byte,
                "end_byte": node.end_byte,
                "metadata": {
                    "language": "java",
                    "resolution": "unresolved",
                },
            })

        elif node.type == "object_creation_expression":
            type_node = node.child_by_field_name("type")

            if type_node is None:
                continue

            calls.append({
                "function": get_node_text(type_node, source_bytes),
                "object": None,
                "call_type": "constructor",
                "expression": get_node_text(node, source_bytes),
                "caller": _enclosing_caller(
                    node, package, source_bytes
                ),
                "line": node.start_point.row + 1,
                "start_byte": node.start_byte,
                "end_byte": node.end_byte,
                "metadata": {
                    "language": "java",
                    "resolution": "unresolved",
                },
            })

    return calls


def parse_java_source(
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
                if node.is_missing
                else "Syntax error"
            ),
            "source_range": _source_range(node),
            "node_type": node.type,
        })

        # Defensive fallback: Tree-sitter reports an error but no
        # individual ERROR or missing node was collected.
        if root.has_error and not syntax_errors:
            syntax_errors.append({
                "message": "Java syntax error detected",
                "source_range": _source_range(root),
                "node_type": "ERROR",
            })


    package = _package_name(root, source_bytes)

    return {
        "file_path": file_path,
        "language": "java",
        "has_syntax_errors": bool(syntax_errors),
        "syntax_errors": syntax_errors,
        "functions": [],
        "classes": _extract_classes(root, package, source_bytes),
        "imports": _extract_imports(root, source_bytes),
        "exports": [],
        "function_calls": _extract_calls(
            root, package, source_bytes
        ),
        "metadata": {
            "parser": "tree-sitter-java",
            "package": package,
        },
    }
