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
    """Return True for function-pointer/reference variables like `void (*cb)(int)`."""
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
    """Unwrap pointer/reference/parenthesized declarators to find a true function_declarator."""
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
    declarator = node.child_by_field_name("declarator")
    func_decl = _unwrap_function_declarator(declarator)
    if func_decl is None:
        return None

    name_node = func_decl.child_by_field_name("declarator") or func_decl

    if name_node.type == "destructor_name":
        child = name_node.named_children[0] if name_node.named_children else None
        return "~" + get_node_text(child, source_bytes) if child else None

    return _declarator_name(name_node, source_bytes)


def _get_parameters_node(node: Any):
    declarator = node.child_by_field_name("declarator")
    func_decl = _unwrap_function_declarator(declarator)
    if func_decl is None:
        return None
    return func_decl.child_by_field_name("parameters")


def _scope_parts(node: Any, source_bytes: bytes) -> list[str]:
    """Return enclosing namespace and class/struct/union names, outermost to innermost."""
    ancestors = []
    current = node.parent

    while current is not None:
        if current.type in {
            "namespace_definition",
            "class_specifier",
            "struct_specifier",
            "union_specifier",
        }:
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

        name = _declarator_name(declarator, source_bytes) if declarator else None
        parameters.append({
            "name": name or "<unnamed>",
            "kind": "rest" if is_rest else "positional",
            "annotation": get_node_text(type_node, source_bytes) if type_node else None,
            "default": get_node_text(default_node, source_bytes) if default_node else None,
            "required": not is_rest and default_node is None,
        })

    return parameters


def _extract_functions(
    root: Any,
    source_bytes: bytes,
) -> list[dict[str, Any]]:
    functions = []

    for node in _walk(root):
        if node.type not in {"function_definition", "declaration"}:
            continue

        # Class/struct/union methods (including templated ones) belong under ClassInfo.methods.
        if _is_inside_class_body(node):
            continue

        name = _get_function_name(node, source_bytes)
        parameters_node = _get_parameters_node(node)

        # Exclude ordinary variable declarations and function-pointer variables.
        if not name or parameters_node is None:
            continue

        body = _first_child(node, {"compound_statement"})
        type_node = node.child_by_field_name("type")
        range_node = (
            node.parent
            if node.parent is not None and node.parent.type == "template_declaration"
            else node
        )
        metadata: dict[str, Any] = {
            "language": "cpp",
            "node_type": node.type,
            "return_type": get_node_text(type_node, source_bytes) if type_node else None,
            "is_declaration": body is None,
            "is_definition": body is not None,
            "source_range": _range(range_node),
        }
        template_params = _template_parameters(node, source_bytes)
        if template_params:
            metadata["template_parameters"] = template_params

        functions.append({
            "name": name,
            "qualified_name": _qualify_name(node, name, source_bytes),
            **_position_fields(range_node),
            "parameters": _extract_parameters(parameters_node, source_bytes),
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

    # Without a body, ignore type references inside field/variable/parameter declarations
    # (e.g. `struct Node *next;`).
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
    """Find class/struct/union nodes directly belonging to `scope_node` without descending into nested class or function bodies."""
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
    qualified_class_name = _qualify_name(node, class_name, source_bytes)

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
                        c for c in member.named_children
                        if c.type in {"function_definition", "declaration", "field_declaration"}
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

            if _unwrap_function_declarator(target.child_by_field_name("declarator")) is None:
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
                "return_type": get_node_text(type_node, source_bytes) if type_node else None,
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
                "parameters": _extract_parameters(parameters_node, source_bytes),
                "type": member_kind,
                "is_async": False,
                "decorators": [],
                **_position_fields(member),
                "nested_functions": [],
                "local_classes": [],
                "metadata": method_meta,
            })

        nested_classes = _extract_classes_in_scope(body, source_bytes)

    range_node = (
        node.parent
        if node.parent is not None and node.parent.type == "template_declaration"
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

        path_node = _first_child(node, {"string_literal", "system_lib_string"})
        raw_path = (
            get_node_text(path_node, source_bytes).strip()
            if path_node else get_node_text(node, source_bytes).strip()
        )
        is_relative = path_node is not None and path_node.type == "string_literal"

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

    return _qualify_name(function_node, function_name, source_bytes)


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

            if function_node.type == "field_expression":
                call_type = "method"
                argument = function_node.child_by_field_name("argument")
                field = function_node.child_by_field_name("field")

                object_name = get_node_text(argument, source_bytes) if argument else None
                function_name = get_node_text(field, source_bytes) if field else expression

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

        elif node.type == "new_expression":
            type_node = node.child_by_field_name("type")
            if type_node is None:
                continue

            calls.append({
                "function": get_node_text(type_node, source_bytes),
                "object": None,
                "call_type": "constructor",
                "expression": get_node_text(node, source_bytes),
                "caller": _get_enclosing_caller(node, source_bytes),
                "line": node.start_point.row + 1,
                "start_byte": node.start_byte,
                "end_byte": node.end_byte,
                "metadata": {
                    "language": "cpp",
                    "resolution": "unresolved",
                },
            })

        elif node.type == "declaration":
            # Heuristic direct/brace initialization: `Calculator calc(10);` or `Calculator calc{10};`.
            # Kept unresolved until the dependency resolver verifies the target type.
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
                if value is None or value.type not in {"argument_list", "initializer_list"}:
                    continue
                calls.append({
                    "function": get_node_text(type_node, source_bytes),
                    "object": None,
                    "call_type": "constructor",
                    "expression": get_node_text(node, source_bytes),
                    "caller": caller,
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