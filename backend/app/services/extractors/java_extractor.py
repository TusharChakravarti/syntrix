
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


def _node_name(node: Any, source_bytes: bytes) -> str | None:
    name_node = node.child_by_field_name("name")
    if name_node is None:
        return None
    return get_node_text(name_node, source_bytes)


def _package_name(root: Any, source_bytes: bytes) -> str:
    package = _first_child(root, {"package_declaration"})
    if package is None:
        return ""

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


def _enclosing_class_names(node: Any, source_bytes: bytes) -> list[str]:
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

    parameters: list[dict[str, Any]] = []

    for child in parameter_list.named_children:
        if child.type == "formal_parameter":
            name_node = child.child_by_field_name("name")
            type_node = child.child_by_field_name("type")

            name = (
                get_node_text(name_node, source_bytes)
                if name_node is not None else None
            )

            if not name:
                continue

            parameters.append({
                "name": name,
                "kind": "positional",
                "annotation": (
                    get_node_text(type_node, source_bytes)
                    if type_node is not None else None
                ),
                "default": None,
                "required": True,
            })

        elif child.type == "spread_parameter":
            declarator = _first_child(child, {"variable_declarator"})
            name_node = (
                declarator.child_by_field_name("name")
                if declarator is not None else None
            )

            if name_node is None:
                name_node = child.child_by_field_name("name")

            type_node = child.child_by_field_name("type")

            if type_node is None:
                type_node = next(
                    (
                        c for c in child.named_children
                        if c.type not in {
                            "modifiers",
                            "variable_declarator",
                            "annotation",
                            "marker_annotation",
                        }
                    ),
                    None,
                )

            name = (
                get_node_text(name_node, source_bytes)
                if name_node is not None else None
            )

            if not name:
                continue

            parameters.append({
                "name": name,
                "kind": "rest",
                "annotation": (
                    get_node_text(type_node, source_bytes)
                    if type_node is not None else None
                ),
                "default": None,
                "required": False,
            })

        elif child.type == "receiver_parameter":
            type_node = next(
                (
                    c for c in child.named_children
                    if c.type not in {
                        "modifiers",
                        "this",
                        "annotation",
                        "marker_annotation",
                    }
                ),
                None,
            )

            parameters.append({
                "name": "this",
                "kind": "receiver",
                "annotation": (
                    get_node_text(type_node, source_bytes)
                    if type_node is not None else None
                ),
                "default": None,
                "required": False,
            })

    return parameters


# -------------------------------------------------------------------------
# Variable extraction
# -------------------------------------------------------------------------


def _extract_variable_declaration(
    node: Any,
    source_bytes: bytes,
    *,
    scope: str,
) -> list[dict[str, Any]]:
    """
    Extract variables from Java field/local variable declarations.

    Supports declarations such as:
        private OwnerRepository owners;
        Pet pet = getPet(id);
        Map<String, Owner> owners = new HashMap<>();
        int first = 1, second = 2;
    """
    type_node = node.child_by_field_name("type")

    if type_node is None:
        return []

    variable_type = get_node_text(type_node, source_bytes)
    annotations, modifiers = _annotations_and_modifiers(node, source_bytes)

    variables = []

    for child in node.named_children:
        if child.type != "variable_declarator":
            continue

        name_node = child.child_by_field_name("name")
        value_node = child.child_by_field_name("value")

        if name_node is None:
            continue

        variables.append({
            "name": get_node_text(name_node, source_bytes),
            "type": variable_type,
            "initializer": (
                get_node_text(value_node, source_bytes)
                if value_node is not None else None
            ),
            "scope": scope,
            **_position_fields(child),
            "metadata": {
                "language": "java",
                "modifiers": modifiers,
                "annotations": annotations,
                "declaration_type": node.type,
            },
        })

    return variables


def _extract_fields(
    body: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    """Extract fields declared directly inside a Java class body."""
    fields = []

    for member in _iter_body_members(body):
        if member.type == "field_declaration":
            fields.extend(
                _extract_variable_declaration(
                    member,
                    source_bytes,
                    scope="class",
                )
            )

    return fields
def _extract_local_variables(
    method_body: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    """
    Extract local variables inside a method or constructor body.

    Includes standard locals, enhanced-for variables, try-with-resources,
    and catch parameters. Excludes nested/anonymous class bodies and lambdas.
    """
    if method_body is None:
        return []

    variables: list[dict[str, Any]] = []

    def visit(node: Any) -> None:
        for child in node.named_children:
            if child.type in CLASS_TYPES or child.type in {
                "lambda_expression",
                "class_body",
            }:
                continue

            if child.type == "local_variable_declaration":
                variables.extend(
                    _extract_variable_declaration(
                        child,
                        source_bytes,
                        scope="method",
                    )
                )

            elif child.type == "enhanced_for_statement":
                type_node = child.child_by_field_name("type")
                name_node = child.child_by_field_name("name")
                if type_node is not None and name_node is not None:
                    variables.append({
                        "name": get_node_text(name_node, source_bytes),
                        "type": get_node_text(type_node, source_bytes),
                        "initializer": None,
                        "scope": "method",
                        **_position_fields(name_node),
                        "metadata": {
                            "language": "java",
                            "declaration_type": "enhanced_for_statement",
                        },
                    })

            elif child.type == "resource":
                type_node = child.child_by_field_name("type")
                name_node = child.child_by_field_name("name")
                value_node = child.child_by_field_name("value")
                if type_node is not None and name_node is not None:
                    variables.append({
                        "name": get_node_text(name_node, source_bytes),
                        "type": get_node_text(type_node, source_bytes),
                        "initializer": (
                            get_node_text(value_node, source_bytes)
                            if value_node is not None else None
                        ),
                        "scope": "method",
                        **_position_fields(child),
                        "metadata": {
                            "language": "java",
                            "declaration_type": "resource",
                        },
                    })

            elif child.type == "catch_formal_parameter":
                name_node = child.child_by_field_name("name")
                catch_type = _first_child(child, {"catch_type"})
                if name_node is not None and catch_type is not None:
                    variables.append({
                        "name": get_node_text(name_node, source_bytes),
                        "type": get_node_text(catch_type, source_bytes),
                        "initializer": None,
                        "scope": "method",
                        **_position_fields(child),
                        "metadata": {
                            "language": "java",
                            "declaration_type": "catch_formal_parameter",
                        },
                    })

            visit(child)

    visit(method_body)
    return variables




# -------------------------------------------------------------------------
# Methods and constructors
# -------------------------------------------------------------------------


def _extract_method(
    node: Any,
    qualified_class: str,
    source_bytes: bytes,
) -> dict[str, Any] | None:
    name = _node_name(node, source_bytes)

    if not name:
        return None

    parameters_node = node.child_by_field_name("parameters")
    body = node.child_by_field_name("body")
    return_type = node.child_by_field_name("type")
    type_params = node.child_by_field_name("type_parameters")

    annotations, modifiers = _annotations_and_modifiers(node, source_bytes)

    return {
        "name": name,
        "qualified_name": f"{qualified_class}.{name}",
        "parameters": _extract_parameters(parameters_node, source_bytes),
        "local_variables": _extract_local_variables(body, source_bytes),
        "type": "method",
        "is_async": False,
        "decorators": annotations,
        **_position_fields(node),
        "nested_functions": [],
        "local_classes": [],
        "metadata": {
            "language": "java",
            "member_kind": "method",
            "return_type": (
                get_node_text(return_type, source_bytes)
                if return_type else None
            ),
            "modifiers": modifiers,
            "annotations": annotations,
            "is_declaration": body is None,
            "is_definition": body is not None,
            "type_parameters": (
                get_node_text(type_params, source_bytes)
                if type_params else None
            ),
        },
    }


def _extract_constructor(
    node: Any,
    qualified_class: str,
    class_name: str,
    source_bytes: bytes,
) -> dict[str, Any] | None:
    name = _node_name(node, source_bytes)

    if not name and node.type == "compact_constructor_declaration":
        ident = _first_child(node, {"identifier"})
        name = (
            get_node_text(ident, source_bytes)
            if ident is not None else class_name
        )

    if not name:
        return None

    parameters_node = node.child_by_field_name("parameters")
    body = node.child_by_field_name("body")
    annotations, modifiers = _annotations_and_modifiers(node, source_bytes)

    return {
        "name": name,
        "qualified_name": f"{qualified_class}.{name}",
        "parameters": _extract_parameters(parameters_node, source_bytes),
        "local_variables": _extract_local_variables(body, source_bytes),
        "type": "constructor",
        "is_async": False,
        "decorators": annotations,
        **_position_fields(node),
        "nested_functions": [],
        "local_classes": [],
        "metadata": {
            "language": "java",
            "member_kind": "constructor",
            "is_compact": (
                node.type == "compact_constructor_declaration"
            ),
            "modifiers": modifiers,
            "annotations": annotations,
            "is_declaration": body is None,
            "is_definition": body is not None,
        },
    }


# -------------------------------------------------------------------------
# Classes and inheritance
# -------------------------------------------------------------------------


def _extract_bases(node: Any, source_bytes: bytes) -> list[str]:
    bases: list[str] = []

    superclass = node.child_by_field_name("superclass")

    if superclass is not None:
        for child in superclass.named_children:
            bases.append(get_node_text(child, source_bytes))

    for field_name in ("interfaces", "permits"):
        clause = node.child_by_field_name(field_name)

        if clause is not None:
            for child in clause.named_children:
                if child.type == "type_list":
                    bases.extend(
                        get_node_text(t, source_bytes)
                        for t in child.named_children
                    )
                else:
                    bases.append(get_node_text(child, source_bytes))

    extends_interfaces = _first_child(node, {"extends_interfaces"})

    if extends_interfaces is not None:
        for child in extends_interfaces.named_children:
            if child.type == "type_list":
                bases.extend(
                    get_node_text(t, source_bytes)
                    for t in child.named_children
                )
            else:
                bases.append(get_node_text(child, source_bytes))

    return bases


def _iter_body_members(body: Any):
    if body is None:
        return

    for member in body.named_children:
        if member.type == "enum_body_declarations":
            yield from member.named_children
        else:
            yield member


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
            node,
            name,
            package,
            source_bytes,
        )

        annotations, modifiers = _annotations_and_modifiers(
            node,
            source_bytes,
        )

        bases = _extract_bases(node, source_bytes)
        methods = []
        body = node.child_by_field_name("body")

        for member in _iter_body_members(body):
            if member.type == "method_declaration":
                method = _extract_method(
                    member,
                    qualified,
                    source_bytes,
                )

                if method:
                    methods.append(method)

            elif member.type in {
                "constructor_declaration",
                "compact_constructor_declaration",
            }:
                constructor = _extract_constructor(
                    member,
                    qualified,
                    name,
                    source_bytes,
                )

                if constructor:
                    methods.append(constructor)

        fields = _extract_fields(body, source_bytes)

        type_parameters = node.child_by_field_name("type_parameters")

        metadata: dict[str, Any] = {
            "language": "java",
            "kind": node.type.removesuffix("_declaration"),
            "modifiers": modifiers,
            "annotations": annotations,
            "type_parameters": (
                get_node_text(type_parameters, source_bytes)
                if type_parameters else None
            ),
        }

        if node.type == "record_declaration":
            record_params = _extract_parameters(
                node.child_by_field_name("parameters"),
                source_bytes,
            )

            metadata["record_components"] = [
                {
                    "name": p["name"],
                    "type": p["annotation"],
                }
                for p in record_params
            ]

            # Record components behave like fields for receiver resolution.
            fields.extend({
                "name": p["name"],
                "type": p["annotation"],
                "initializer": None,
                "scope": "class",
                **_position_fields(node),
                "metadata": {
                    "language": "java",
                    "declaration_type": "record_component",
                },
            } for p in record_params)

        classes.append({
            "name": name,
            "qualified_name": qualified,
            "bases": bases,
            "fields": fields,
            "methods": methods,
            "nested_classes": [],
            **_position_fields(node),
            "decorators": annotations,
            "metadata": metadata,
        })

    return classes


# -------------------------------------------------------------------------
# Imports
# -------------------------------------------------------------------------


def _extract_imports(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    imports = []

    for node in _walk(root):
        if node.type != "import_declaration":
            continue

        statement = get_node_text(node, source_bytes).strip()

        is_static = any(
            not c.is_named and c.type == "static"
            for c in node.children
        )

        is_wildcard = (
            any(c.type in {"asterisk", "*"} for c in node.children)
            or statement.rstrip().removesuffix(";").endswith(".*")
        )

        target_node = _first_child(
            node,
            {"scoped_identifier", "identifier"},
        )

        target = (
            get_node_text(target_node, source_bytes)
            if target_node is not None else None
        )

        if target:
            if is_wildcard:
                module = target
                imported_name = "*"
            elif "." in target:
                module, imported_name = target.rsplit(".", 1)
            else:
                module, imported_name = None, target
        else:
            module, imported_name = None, None

        imports.append({
            "type": "import",
            "name": imported_name,
            "alias": None,
            "module": module,
            "imports": (
                [{
                    "name": imported_name,
                    "alias": None,
                    "kind": "wildcard" if is_wildcard else "named",
                }]
                if imported_name else []
            ),
            "is_relative": False,
            "is_type_only": False,
            "start_line": node.start_point.row + 1,
            "end_line": node.end_point.row + 1,
            "metadata": {
                "language": "java",
                "statement": statement,
                "source_range": _source_range(node),
                "is_static": is_static,
                "is_wildcard": is_wildcard,
            },
        })

    return imports


# -------------------------------------------------------------------------
# Function calls
# -------------------------------------------------------------------------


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
        }:
            name = _node_name(current, source_bytes)

            if (
                not name
                and current.type == "compact_constructor_declaration"
            ):
                enclosing = _enclosing_class_names(
                    current,
                    source_bytes,
                )
                name = enclosing[-1] if enclosing else None

            if not name:
                return None

            return _qualified_name(
                current,
                name,
                package,
                source_bytes,
            )

        current = current.parent

    return None



def _call_scope(node: Any) -> str:
    """Classify the execution scope containing a Java call."""
    current = node.parent

    while current is not None:
        if current.type in {
            "method_declaration",
            "constructor_declaration",
            "compact_constructor_declaration",
            "lambda_expression",
        }:
            return "function"

        if current.type == "field_declaration":
            return "field_initializer"

        if current.type in {
            "static_initializer",
            "instance_initializer",
        }:
            return "initializer_block"

        if current.type in {
            "class_declaration",
            "interface_declaration",
            "enum_declaration",
            "record_declaration",
        }:
            return "class_scope"

        current = current.parent

    return "module_scope"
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

            calls.append({
                "function": get_node_text(name_node, source_bytes),
                "object": (
                    get_node_text(object_node, source_bytes)
                    if object_node else None
                ),
                "call_type": "method" if object_node else "direct",
                "expression": get_node_text(node, source_bytes),
                "caller": _enclosing_caller(
                    node,
                    package,
                    source_bytes,
                ),
                "caller_scope": _call_scope(node),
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
                    node,
                    package,
                    source_bytes,
                ),
                "caller_scope": _call_scope(node),
                "line": node.start_point.row + 1,
                "start_byte": node.start_byte,
                "end_byte": node.end_byte,
                "metadata": {
                    "language": "java",
                    "resolution": "unresolved",
                },
            })

    return calls


# -------------------------------------------------------------------------
# Public API
# -------------------------------------------------------------------------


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
                "type": "missing" if node.is_missing else "error",
                "node_type": node.type,
                **_position_fields(node),
            })

    if root.has_error and not syntax_errors:
        syntax_errors.append({
            "type": "error",
            "node_type": "ERROR",
            **_position_fields(root),
        })

    package = _package_name(root, source_bytes)

    return {
        "file_path": file_path,
        "language": "java",
        "has_syntax_errors": bool(syntax_errors),
        "syntax_errors": syntax_errors,
        "functions": [],
        "classes": _extract_classes(
            root,
            package,
            source_bytes,
        ),
        "imports": _extract_imports(root, source_bytes),
        "exports": [],
        "function_calls": _extract_calls(
            root,
            package,
            source_bytes,
        ),
        "metadata": {
            "parser": "tree-sitter-java",
            "package": package,
        },
    }
