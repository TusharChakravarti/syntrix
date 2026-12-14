
from __future__ import annotations

from typing import Any

import tree_sitter_cpp as tscpp
from tree_sitter import Language, Parser

CPP_LANGUAGE = Language(tscpp.language())

CLASS_KIND_MAP = {
    "class_specifier": "class",
    "struct_specifier": "struct",
    "union_specifier": "union",
}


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


def _walk_all(node: Any):
    yield node
    for child in node.children:
        yield from _walk_all(child)


def _first_child(node: Any, types: set[str]):
    for child in node.named_children:
        if child.type in types:
            return child
    return None


def _is_function_pointer_declarator(func_decl: Any) -> bool:
    inner = func_decl.child_by_field_name("declarator")
    if inner is None or inner.type != "parenthesized_declarator":
        return False

    stack = list(inner.named_children)
    has_ptr_or_ref = False

    while stack:
        current = stack.pop()

        if current.type == "function_declarator":
            return False

        if current.type in {
            "pointer_declarator",
            "reference_declarator",
            "abstract_pointer_declarator",
        }:
            has_ptr_or_ref = True

        stack.extend(current.named_children)

    return has_ptr_or_ref


def _unwrap_function_declarator(node: Any) -> Any:
    current = node

    while current is not None:
        if current.type == "function_declarator":
            if _is_function_pointer_declarator(current):
                return None
            return current

        if current.type in {
            "pointer_declarator",
            "reference_declarator",
            "parenthesized_declarator",
        }:
            inner = current.child_by_field_name("declarator")

            if inner is None and current.named_children:
                inner = current.named_children[-1]

            current = inner
        else:
            return None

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
    func_decl = _find_function_declarator(node)

    if func_decl is None:
        return None

    name_node = func_decl.child_by_field_name("declarator") or func_decl

    if name_node.type == "destructor_name":
        child = name_node.named_children[0] if name_node.named_children else None
        return "~" + get_node_text(child, source_bytes) if child else None

    return _declarator_name(name_node, source_bytes)

def _get_parameters_node(node: Any):
    func_decl = _find_function_declarator(node)

    if func_decl is None:
        return None

    return func_decl.child_by_field_name("parameters")

def _find_function_declarator(node: Any) -> Any | None:
    """Find a function declarator inside a C++ declaration."""
    if node is None:
        return None

    for current in _walk(node):
        if current.type == "function_declarator":
            if not _is_function_pointer_declarator(current):
                return current

    return None

def _is_inline_namespace(node: Any) -> bool:
    return any(child.type == "inline" for child in node.children)


def _scope_parts(node: Any, source_bytes: bytes) -> list[str]:
    ancestors = []
    current = node.parent

    while current is not None:
        if current.type in {
            "namespace_definition",
            "class_specifier",
            "struct_specifier",
            "union_specifier",
        }:
            if not (
                current.type == "namespace_definition"
                and _is_inline_namespace(current)
            ):
                ancestors.append(current)

        current = current.parent

    parts = []

    for ancestor in reversed(ancestors):
        name_node = ancestor.child_by_field_name("name")

        if name_node is not None:
            parts.append(get_node_text(name_node, source_bytes))

    return parts


def _qualify_name(node: Any, name: str, source_bytes: bytes) -> str:
    if "::" in name:
        return name

    parts = _scope_parts(node, source_bytes)

    return "::".join([*parts, name]) if parts else name


def _is_inside_class_body(node: Any) -> bool:
    parent = node.parent

    if parent is None:
        return False

    if parent.type == "field_declaration_list":
        return True

    if parent.type == "template_declaration" and parent.parent is not None:
        return parent.parent.type == "field_declaration_list"

    return False


def _template_parameters(node: Any, source_bytes: bytes) -> str | None:
    parent = node.parent

    if parent is not None and parent.type == "template_declaration":
        params = parent.child_by_field_name("parameters")

        if params is not None:
            return get_node_text(params, source_bytes)

    return None


def _extract_parameters(
    parameter_list: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    if parameter_list is None:
        return []

    parameters = []

    for child in parameter_list.named_children:
        if child.type == "variadic_parameter":
            parameters.append({
                "name": "...",
                "kind": "rest",
                "annotation": None,
                "default": None,
                "required": False,
            })
            continue

        if child.type not in {
            "parameter_declaration",
            "optional_parameter_declaration",
            "variadic_parameter_declaration",
        }:
            continue

        type_node = child.child_by_field_name("type")
        declarator = child.child_by_field_name("declarator")
        default_node = child.child_by_field_name("default_value")
        is_rest = child.type == "variadic_parameter_declaration"

        name = (
            _declarator_name(declarator, source_bytes)
            if declarator else None
        )

        annotation = (
            get_node_text(type_node, source_bytes)
            if type_node else None
        )

        declarator_text = (
            get_node_text(declarator, source_bytes)
            if declarator else ""
        )

        if annotation:
            if "*" in declarator_text:
                annotation += "*"
            if "&" in declarator_text:
                annotation += "&"

        parameters.append({
            "name": name or "<unnamed>",
            "kind": "rest" if is_rest else "positional",
            "annotation": annotation,
            "default": (
                get_node_text(default_node, source_bytes)
                if default_node else None
            ),
            "required": not is_rest and default_node is None,
          
        })

    return parameters


def _extract_macro_parameters(
    params_node: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    if params_node is None:
        return []

    parameters = []

    for child in params_node.named_children:
        text = get_node_text(child, source_bytes).strip()

        if not text:
            continue

        is_rest = text == "..."

        parameters.append({
            "name": text,
            "kind": "rest" if is_rest else "positional",
            "annotation": None,
            "default": None,
            "required": not is_rest,
        })

    return parameters


def _variable_type(
    type_node: Any,
    declarator: Any,
    source_bytes: bytes,
) -> str | None:
    if type_node is None:
        return None

    base_type = get_node_text(type_node, source_bytes).strip()
    declarator_text = (
        get_node_text(declarator, source_bytes)
        if declarator is not None else ""
    )

    pointer_count = declarator_text.count("*")
    reference_count = declarator_text.count("&")

    return base_type + ("*" * pointer_count) + ("&" * reference_count)


def _extract_variable_declarations(
    declaration: Any,
    source_bytes: bytes,
    scope: str,
) -> list[dict[str, Any]]:
    type_node = declaration.child_by_field_name("type")

    if type_node is None:
        return []

    variables = []

    declarators = []

    for child in declaration.named_children:
        if child.type == "init_declarator":
            declarators.append(child)
        elif child.type in {
            "identifier",
            "field_identifier",
            "pointer_declarator",
            "reference_declarator",
            "array_declarator",
            "parenthesized_declarator",
        }:
            declarators.append(child)

    for item in declarators:
        declarator = (
            item.child_by_field_name("declarator")
            if item.type == "init_declarator"
            else item
        )

        if declarator is None:
            continue

        if _unwrap_function_declarator(declarator) is not None:
            continue

        name = _declarator_name(declarator, source_bytes)

        if not name:
            continue

        value_node = (
            item.child_by_field_name("value")
            if item.type == "init_declarator"
            else None
        )

        variable_type = _variable_type(
            type_node,
            declarator,
            source_bytes,
        )

        declarator_text = get_node_text(declarator, source_bytes)

        variables.append({
            "name": name,
            "type": variable_type,
            "initializer": (
                get_node_text(value_node, source_bytes)
                if value_node else None
            ),
            "scope": scope,
            **_position_fields(item),
            "metadata": {
                "is_pointer": "*" in declarator_text,
                "is_reference": "&" in declarator_text,
                "is_array": "array_declarator" in declarator_text,
            },
        })

    return variables


def _extract_local_variables(
    body: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    if body is None:
        return []

    variables = []

    def visit(node: Any) -> None:
        for child in node.named_children:
            if child.type in {
                "class_specifier",
                "struct_specifier",
                "union_specifier",
            }:
                continue

            if child.type == "declaration":
                variables.extend(
                    _extract_variable_declarations(
                        child,
                        source_bytes,
                        "function",
                    )
                )

            visit(child)

    visit(body)

    return variables


def _extract_class_fields(
    body: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    if body is None:
        return []

    fields = []

    for member in body.named_children:
        declaration = member

        if member.type == "template_declaration":
            declaration = next(
                (
                    child for child in member.named_children
                    if child.type == "field_declaration"
                ),
                None,
            )

        if declaration is None or declaration.type != "field_declaration":
            continue

        fields.extend(
            _extract_variable_declarations(
                declaration,
                source_bytes,
                "class",
            )
        )

    return fields


def _extract_functions(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    functions = []

    for node in _walk(root):
        if node.type == "preproc_function_def":
            name_node = node.child_by_field_name("name")

            if name_node is None:
                continue

            macro_name = get_node_text(name_node, source_bytes).strip()

            if not macro_name:
                continue

            params_node = node.child_by_field_name("parameters")

            functions.append({
                "name": macro_name,
                "qualified_name": macro_name,
                **_position_fields(node),
                "parameters": _extract_macro_parameters(
                    params_node,
                    source_bytes,
                ),
                "local_variables": [],
                "type": None,
                "is_async": False,
                "decorators": [],
                "nested_functions": [],
                "local_classes": [],
                "metadata": {
                    "language": "cpp",
                    "node_type": "preproc_function_def",
                    "member_kind": "macro",
                    "is_declaration": False,
                    "is_definition": True,
                    "source_range": _range(node),
                },
            })
            continue

        if node.type not in {"function_definition", "declaration"}:
            continue

        if _is_inside_class_body(node):
            continue

        name = _get_function_name(node, source_bytes)
        parameters_node = _get_parameters_node(node)

        if not name or parameters_node is None:
            continue

        body = _first_child(node, {"compound_statement"})
        type_node = node.child_by_field_name("type")

        range_node = (
            node.parent
            if node.parent is not None
            and node.parent.type == "template_declaration"
            else node
        )

        metadata: dict[str, Any] = {
            "language": "cpp",
            "node_type": node.type,
            "return_type": (
                get_node_text(type_node, source_bytes)
                if type_node else None
            ),
            "is_declaration": body is None,
            "is_definition": body is not None,
            "source_range": _range(range_node),
        }

        template_params = _template_parameters(node, source_bytes)

        if template_params:
            metadata["template_parameters"] = template_params

        functions.append({
            "name": name,
            "qualified_name": _qualify_name(
                node,
                name,
                source_bytes,
            ),
            **_position_fields(range_node),
            "parameters": _extract_parameters(
                parameters_node,
                source_bytes,
            ),
            "local_variables": _extract_local_variables(
                body,
                source_bytes,
            ),
            "type": None,
            "is_async": False,
            "decorators": [],
            "nested_functions": [],
            "local_classes": [],
            "metadata": metadata,
        })

    return functions


def _get_cpp_member_kind(name: str, class_name: str) -> str:
    if name == f"~{class_name}":
        return "destructor"

    if name == class_name:
        return "constructor"

    return "method"


def _is_extractable_class_node(node: Any) -> bool:
    if node.child_by_field_name("name") is None:
        return False

    if node.child_by_field_name("body") is not None:
        return True

    parent = node.parent

    if parent is not None and parent.type in {
        "declaration",
        "field_declaration",
        "parameter_declaration",
        "optional_parameter_declaration",
        "type_descriptor",
    }:
        if parent.child_by_field_name("declarator") is not None:
            return False

        if parent.type in {
            "parameter_declaration",
            "optional_parameter_declaration",
            "type_descriptor",
        }:
            return False

    return True




def _find_class_nodes_in_scope(scope_node: Any) -> list[Any]:
    found: list[Any] = []

    def walk(node: Any) -> None:
        for child in node.named_children:
            if child.type in CLASS_KIND_MAP:
                if _is_extractable_class_node(child):
                    found.append(child)
                continue

            if child.type in {"function_definition", "compound_statement"}:
                continue

            walk(child)

    walk(scope_node)

    return found


def _build_class_info(node: Any, source_bytes: bytes) -> dict[str, Any]:
    name_node = node.child_by_field_name("name")
    class_name = get_node_text(name_node, source_bytes)
    qualified_class_name = _qualify_name(
        node,
        class_name,
        source_bytes,
    )

    bases = []
    base_clause = _first_child(node, {"base_class_clause"})

    if base_clause:
        for child in base_clause.named_children:
            if child.type in {"access_specifier", "virtual_specifier"}:
                continue

            text = get_node_text(child, source_bytes).strip()

            if text and text != "virtual":
                bases.append(text)

    methods = []
    nested_classes = []

    body = node.child_by_field_name("body")
    fields = _extract_class_fields(body, source_bytes)

    if body is not None:
        for member in body.named_children:
            template_params = None
            target = member

            if member.type == "template_declaration":
                params_node = member.child_by_field_name("parameters")

                template_params = (
                    get_node_text(params_node, source_bytes)
                    if params_node is not None else None
                )

                target = next(
                    (
                        child for child in member.named_children
                        if child.type in {
                            "function_definition",
                            "declaration",
                            "field_declaration",
                        }
                        and _find_function_declarator(child) is not None
                    ),
                    None,
                )

                if target is None:
                    continue

            elif member.type not in {
                "function_definition",
                "declaration",
                "field_declaration",
            }:
                continue

            if _find_function_declarator(target) is None:
                continue

            name = _get_function_name(target, source_bytes)

            if not name:
                continue

            parameters_node = _get_parameters_node(target)
            type_node = target.child_by_field_name("type")
            method_body = _first_child(target, {"compound_statement"})

            member_kind = _get_cpp_member_kind(name, class_name)

            method_meta: dict[str, Any] = {
                "language": "cpp",
                "member_kind": member_kind,
                "return_type": (
                    get_node_text(type_node, source_bytes)
                    if type_node else None
                ),
                "is_declaration": method_body is None,
                "is_definition": method_body is not None,
            }

            if template_params:
                method_meta["template_parameters"] = template_params

            methods.append({
                "name": name,
                "qualified_name": (
                    f"{qualified_class_name}::{name}"
                    if "::" not in name else name
                ),
                "parameters": _extract_parameters(
                    parameters_node,
                    source_bytes,
                ),
                "local_variables": _extract_local_variables(
                    method_body,
                    source_bytes,
                ),
                "type": member_kind,
                "is_async": False,
                "decorators": [],
                **_position_fields(member),
                "nested_functions": [],
                "local_classes": [],
                "metadata": method_meta,
            })

        nested_classes = _extract_classes_in_scope(
            body,
            source_bytes,
        )

    range_node = (
        node.parent
        if node.parent is not None
        and node.parent.type == "template_declaration"
        else node
    )

    class_meta: dict[str, Any] = {
        "language": "cpp",
        "kind": CLASS_KIND_MAP[node.type],
    }

    template_params = _template_parameters(node, source_bytes)

    if template_params:
        class_meta["template_parameters"] = template_params

    return {
        "name": class_name,
        "qualified_name": qualified_class_name,
        "bases": bases,
        "fields": fields,
        "methods": methods,
        "nested_classes": nested_classes,
        **_position_fields(range_node),
        "decorators": [],
        "metadata": class_meta,
    }


def _extract_classes_in_scope(
    scope_node: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    return [
        _build_class_info(class_node, source_bytes)
        for class_node in _find_class_nodes_in_scope(scope_node)
    ]


def _extract_classes(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    return _extract_classes_in_scope(root, source_bytes)


def _extract_imports(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    imports = []

    for node in _walk(root):
        if node.type != "preproc_include":
            continue

        path_node = _first_child(
            node,
            {"string_literal", "system_lib_string"},
        )

        raw_path = (
            get_node_text(path_node, source_bytes).strip()
            if path_node else get_node_text(node, source_bytes).strip()
        )

        is_relative = (
            path_node is not None
            and path_node.type == "string_literal"
        )

        module = raw_path

        if len(module) >= 2 and (
            (module[0] == '"' and module[-1] == '"')
            or (module[0] == "<" and module[-1] == ">")
        ):
            module = module[1:-1]

        imports.append({
            "type": "include",
            "name": None,
            "alias": None,
            "module": module,
            "imports": [],
            "is_relative": is_relative,
            "is_type_only": False,
            "start_line": node.start_point.row + 1,
            "end_line": node.end_point.row + 1,
            "metadata": {
                "language": "cpp",
                "directive": "include",
                "raw_path": raw_path,
                "source_range": _range(node),
            },
        })

    return imports


def _get_enclosing_caller(node: Any, source_bytes: bytes) -> str | None:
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

    return _qualify_name(
        function_node,
        function_name,
        source_bytes,
    )


def _argument_type_hint(node: Any, source_bytes: bytes) -> dict[str, Any]:
    text = get_node_text(node, source_bytes).strip()
    node_type = node.type

    hint: dict[str, Any] = {
        "expression": text,
        "kind": "unknown",
        "type": None,
    }

    if node_type in {
        "number_literal",
        "integer_literal",
    }:
        lowered = text.lower()

        if any(char in lowered for char in ".e"):
            hint.update(kind="literal", type="floating")
        else:
            hint.update(kind="literal", type="integer")

    elif node_type in {
        "string_literal",
        "concatenated_string",
    }:
        hint.update(kind="literal", type="string")

    elif node_type == "char_literal":
        hint.update(kind="literal", type="character")

    elif node_type in {
        "true",
        "false",
    }:
        hint.update(kind="literal", type="boolean")

    elif text in {"true", "false"}:
        hint.update(kind="literal", type="boolean")

    elif text == "nullptr":
        hint.update(kind="literal", type="nullptr")

    elif node_type == "new_expression":
        type_node = node.child_by_field_name("type")
        hint.update(
            kind="constructor",
            type=(
                get_node_text(type_node, source_bytes)
                if type_node else None
            ),
        )

    elif node_type == "identifier":
        hint.update(kind="identifier", type=None)

    elif node_type == "call_expression":
        function = node.child_by_field_name("function")
        hint.update(
            kind="call",
            type=None,
            called_function=(
                get_node_text(function, source_bytes)
                if function else None
            ),
        )

    return hint


def _extract_argument_info(
    call_node: Any,
    source_bytes: bytes,
) -> tuple[int, list[dict[str, Any]]]:
    arguments_node = call_node.child_by_field_name("arguments")

    if arguments_node is None:
        return 0, []

    arguments = [
        child
        for child in arguments_node.named_children
        if child.type != "comment"
    ]

    return (
        len(arguments),
        [
            _argument_type_hint(argument, source_bytes)
            for argument in arguments
        ],
    )


def _extract_calls(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    calls = []

    for node in _walk(root):
        if node.type == "call_expression":
            function_node = node.child_by_field_name("function")

            if function_node is None:
                continue

            expression = get_node_text(function_node, source_bytes)
            function_name = expression
            object_name = None
            call_type = "direct"

            target_node = function_node

            if target_node.type == "template_function":
                inner_name = target_node.child_by_field_name("name")

                if inner_name is not None:
                    target_node = inner_name
                    function_name = get_node_text(
                        target_node,
                        source_bytes,
                    )

            if target_node.type == "field_expression":
                call_type = "method"

                argument = target_node.child_by_field_name("argument")
                field = target_node.child_by_field_name("field")

                object_name = (
                    get_node_text(argument, source_bytes)
                    if argument else None
                )

                function_name = (
                    get_node_text(field, source_bytes)
                    if field else expression
                )

            elif target_node.type == "qualified_identifier":
                call_type = "qualified"
                function_name = get_node_text(
                    target_node,
                    source_bytes,
                )

            arg_count, arg_hints = _extract_argument_info(
                node,
                source_bytes,
            )

            calls.append({
                "function": function_name,
                "object": object_name,
                "call_type": call_type,
                "expression": expression,
                "caller": _get_enclosing_caller(
                    node,
                    source_bytes,
                ),
                "arg_count": arg_count,
                "arg_hints": arg_hints,
                "line": node.start_point.row + 1,
                "start_byte": node.start_byte,
                "end_byte": node.end_byte,
                "metadata": {
                    "language": "cpp",
                    "resolution": "unresolved",
                },
            })

        elif node.type == "new_expression":
            type_node = node.child_by_field_name("type")

            if type_node is None:
                continue

            arguments_node = node.child_by_field_name("arguments")
            arg_count = (
                len(arguments_node.named_children)
                if arguments_node is not None else 0
            )

            arg_hints = (
                [
                    _argument_type_hint(child, source_bytes)
                    for child in arguments_node.named_children
                ]
                if arguments_node is not None else []
            )

            calls.append({
                "function": get_node_text(type_node, source_bytes),
                "object": None,
                "call_type": "constructor",
                "expression": get_node_text(node, source_bytes),
                "caller": _get_enclosing_caller(
                    node,
                    source_bytes,
                ),
                "arg_count": arg_count,
                "arg_hints": arg_hints,
                "line": node.start_point.row + 1,
                "start_byte": node.start_byte,
                "end_byte": node.end_byte,
                "metadata": {
                    "language": "cpp",
                    "resolution": "unresolved",
                },
            })

        elif node.type == "declaration":
            type_node = node.child_by_field_name("type")

            if type_node is None or type_node.type not in {
                "type_identifier",
                "qualified_identifier",
                "template_type",
            }:
                continue

            caller = _get_enclosing_caller(node, source_bytes)

            if caller is None:
                continue

            for child in node.named_children:
                if child.type != "init_declarator":
                    continue

                value = child.child_by_field_name("value")

                if value is None or value.type not in {
                    "argument_list",
                    "initializer_list",
                }:
                    continue

                arguments = list(value.named_children)

                calls.append({
                    "function": get_node_text(type_node, source_bytes),
                    "object": None,
                    "call_type": "constructor",
                    "expression": get_node_text(node, source_bytes),
                    "caller": caller,
                    "arg_count": len(arguments),
                    "arg_hints": [
                        _argument_type_hint(argument, source_bytes)
                        for argument in arguments
                    ],
                    "line": node.start_point.row + 1,
                    "start_byte": node.start_byte,
                    "end_byte": node.end_byte,
                    "metadata": {
                        "language": "cpp",
                        "resolution": "unresolved",
                        "heuristic": True,
                        "initialization_kind": "direct_or_brace",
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
