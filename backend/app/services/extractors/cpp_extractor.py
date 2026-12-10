
from __future__ import annotations

from typing import Any

import tree_sitter_cpp as tscpp
from tree_sitter import Language, Parser

CPP_LANGUAGE = Language(tscpp.language())


def create_parser() -> Parser:
    return Parser(CPP_LANGUAGE)


def get_node_text(node: Any, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte:node.end_byte].decode(
        "utf-8", errors="replace"
    )


def _range(node: Any) -> dict[str, int]:
    return {
        "start_line": node.start_point.row + 1,
        "start_column": node.start_point.column + 1,
        "end_line": node.end_point.row + 1,
        "end_column": node.end_point.column + 1,
    }


def _position_fields(node: Any) -> dict[str, int]:
    return {
        "start_line": node.start_point.row + 1,
        "end_line": node.end_point.row + 1,
        "start_byte": node.start_byte,
        "end_byte": node.end_byte,
    }


def _walk(node: Any):
    yield node
    for child in node.named_children:
        yield from _walk(child)


def _first_child(node: Any, types: set[str]):
    for child in node.named_children:
        if child.type in types:
            return child
    return None


def _declarator_name(node: Any, source_bytes: bytes) -> str | None:
    if node is None:
        return None

    if node.type in {
        "identifier",
        "field_identifier",
        "operator_name",
        "destructor_name",
        "qualified_identifier",
        "template_function",
    }:
        return get_node_text(node, source_bytes)

    for child in node.named_children:
        result = _declarator_name(child, source_bytes)
        if result:
            return result

    return None


def _get_function_name(node: Any, source_bytes: bytes) -> str | None:
    declarator = node.child_by_field_name("declarator")
    if declarator is None:
        return None

    name_node = declarator.child_by_field_name("declarator")
    if name_node is None:
        name_node = declarator

    if name_node.type == "destructor_name":
        child = name_node.named_children[0] if name_node.named_children else None
        return "~" + get_node_text(child, source_bytes) if child else None

    return _declarator_name(name_node, source_bytes)


def _scope_parts(node: Any, source_bytes: bytes) -> list[str]:
    """Return enclosing namespace and class names, from outermost to innermost."""
    ancestors = []
    current = node.parent

    while current is not None:
        if current.type in {
            "namespace_definition",
            "class_specifier",
            "struct_specifier",
        }:
            ancestors.append(current)
        current = current.parent

    parts = []

    for ancestor in reversed(ancestors):
        name_node = ancestor.child_by_field_name("name")
        if name_node is not None:
            parts.append(get_node_text(name_node, source_bytes))

    return parts


def _qualify_name(
    node: Any,
    name: str,
    source_bytes: bytes,
) -> str:
    # Out-of-class definitions may already contain a qualified name.
    if "::" in name:
        return name

    parts = _scope_parts(node, source_bytes)
    return "::".join([*parts, name]) if parts else name


def _extract_parameters(
    parameter_list: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    parameters = []

    for child in parameter_list.named_children:
        if child.type not in {
            "parameter_declaration",
            "optional_parameter_declaration",
            "variadic_parameter",
        }:
            continue

        type_node = child.child_by_field_name("type")
        declarator = child.child_by_field_name("declarator")

        parameters.append({
            "name": (
                _declarator_name(declarator, source_bytes)
                if declarator else None
            ),
            "kind": (
                "variadic"
                if child.type == "variadic_parameter"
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


def _get_parameters_node(node: Any):
    declarator = node.child_by_field_name("declarator")
    if declarator is None:
        return None
    return declarator.child_by_field_name("parameters")


def _extract_functions(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    functions = []

    for node in _walk(root):
        if node.type not in {"function_definition", "declaration"}:
            continue

        # Class methods are extracted as part of their owning class.
        if node.parent and node.parent.type == "field_declaration_list":
            continue

        name = _get_function_name(node, source_bytes)
        parameters_node = _get_parameters_node(node)

        # Exclude ordinary variable declarations.
        if not name or parameters_node is None:
            continue

        body = _first_child(node, {"compound_statement"})
        type_node = node.child_by_field_name("type")

        functions.append({
            "name": name,
            "qualified_name": _qualify_name(node, name, source_bytes),
            **_position_fields(node),
            "parameters": _extract_parameters(parameters_node, source_bytes),
            "type": (
                get_node_text(type_node, source_bytes)
                if type_node else None
            ),
            "is_async": False,
            "is_declaration": body is None,
            "is_definition": body is not None,
            "source_range": _range(node),
            "decorators": [],
            "metadata": {
                "language": "cpp",
                "node_type": node.type,
            },
        })

    return functions


def _get_cpp_member_kind(name: str, class_name: str) -> str:
    if name == f"~{class_name}":
        return "destructor"
    if name == class_name:
        return "constructor"
    return "method"


def _extract_classes(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    classes = []

    for node in _walk(root):
        if node.type not in {"class_specifier", "struct_specifier"}:
            continue

        name_node = node.child_by_field_name("name")
        if name_node is None:
            continue

        class_name = get_node_text(name_node, source_bytes)
        qualified_class_name = _qualify_name(
            node, class_name, source_bytes
        )

        bases = []
        base_clause = _first_child(node, {"base_class_clause"})

        if base_clause:
            for child in base_clause.named_children:
                if child.type != "access_specifier":
                    bases.append(get_node_text(child, source_bytes))

        methods = []
        body = node.child_by_field_name("body")

        if body:
            for member in body.named_children:
                if member.type not in {
                    "function_definition",
                    "declaration",
                    "field_declaration",
                }:
                    continue

                member_declarator = member.child_by_field_name("declarator")

                if (
                    member_declarator is None
                    or member_declarator.type != "function_declarator"
                ):
                    continue

                name = _get_function_name(member, source_bytes)
                if not name:
                    continue

                parameters_node = _get_parameters_node(member)
                type_node = member.child_by_field_name("type")
                method_body = _first_child(member, {"compound_statement"})

                methods.append({
                    "name": name,
                    "qualified_name": (
                        f"{qualified_class_name}::{name}"
                        if "::" not in name else name
                    ),
                    "parameters": (
                        _extract_parameters(parameters_node, source_bytes)
                        if parameters_node else []
                    ),
                    "type": (
                        get_node_text(type_node, source_bytes)
                        if type_node else None
                    ),
                    "is_async": False,
                    "decorators": [],
                    **_position_fields(member),
                    "nested_functions": [],
                    "local_classes": [],
                    "metadata": {
                        "language": "cpp",
                        "member_kind": _get_cpp_member_kind(
                            name, class_name
                        ),
                        "is_declaration": method_body is None,
                        "is_definition": method_body is not None,
                    },
                })

        classes.append({
            "name": class_name,
            "qualified_name": qualified_class_name,
            "bases": bases,
            "methods": methods,
            **_position_fields(node),
            "decorators": [],
            "metadata": {
                "language": "cpp",
                "kind": (
                    "class"
                    if node.type == "class_specifier"
                    else "struct"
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
        if node.type != "preproc_include":
            continue

        path_node = _first_child(
            node, {"string_literal", "system_lib_string"}
        )

        imports.append({
            "type": "include",
            "module": (
                get_node_text(path_node, source_bytes)
                if path_node else get_node_text(node, source_bytes)
            ),
            "names": [],
            "alias": None,
            "is_relative": False,
            "start_line": node.start_point.row + 1,
            "end_line": node.end_point.row + 1,
            "source_range": _range(node),
            "metadata": {
                "language": "cpp",
                "directive": "include",
            },
        })

    return imports




def _get_enclosing_caller(
    node: Any,
    source_bytes: bytes,
) -> str | None:
    current = node.parent
    function_node = None

    while current is not None:
        if current.type == "function_definition":
            function_node = current
            break
        current = current.parent

    if function_node is None:
        return None

    function_name = _get_function_name(function_node, source_bytes)
    if not function_name:
        return None

    return _qualify_name(function_node, function_name, source_bytes)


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

        expression = get_node_text(function_node, source_bytes)
        function_name = expression
        object_name = None
        call_type = "direct"

        if function_node.type == "field_expression":
            call_type = "method"
            argument = function_node.child_by_field_name("argument")
            field = function_node.child_by_field_name("field")

            object_name = (
                get_node_text(argument, source_bytes)
                if argument else None
            )
            function_name = (
                get_node_text(field, source_bytes)
                if field else expression
            )

        elif function_node.type == "qualified_identifier":
            call_type = "qualified"

        calls.append({
            "function": function_name,
            "object": object_name,
            "call_type": call_type,
            "expression": expression,
            "caller": _get_enclosing_caller(node, source_bytes),
            "line": node.start_point.row + 1,
            "start_byte": node.start_byte,
            "end_byte": node.end_byte,
            "metadata": {
                "language": "cpp",
                "resolution": "unresolved",
            },
        })

    return calls


def parse_cpp_source(
    source_code: str,
    file_path: str | None = None,
    parser: Parser | None = None,
) -> dict[str, Any]:
    source_bytes = source_code.encode("utf-8")
    parser = parser or create_parser()

    tree = parser.parse(source_bytes)
    root = tree.root_node

    syntax_errors = []

    for node in _walk(root):
        if node.type == "ERROR" or node.is_missing:
            syntax_errors.append({
                "message": (
                    "Missing syntax element"
                    if node.is_missing else "Syntax error"
                ),
                "source_range": _range(node),
                "node_type": node.type,
            })

    return {
        "file_path": file_path,
        "language": "cpp",
        "has_syntax_errors": bool(syntax_errors),
        "syntax_errors": syntax_errors,
        "functions": _extract_functions(root, source_bytes),
        "classes": _extract_classes(root, source_bytes),
        "imports": _extract_imports(root, source_bytes),
        "exports": [],
        "function_calls": _extract_calls(root, source_bytes),
        "metadata": {
            "parser": "tree-sitter-cpp",
        },
    }
