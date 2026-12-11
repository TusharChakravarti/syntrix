from __future__ import annotations

from typing import Any

import tree_sitter_typescript as tstypescript
from tree_sitter import Language, Parser


TYPESCRIPT_LANGUAGE = Language(tstypescript.language_typescript())
TSX_LANGUAGE = Language(tstypescript.language_tsx())


def create_parser(tsx: bool = False) -> Parser:
    return Parser(TSX_LANGUAGE if tsx else TYPESCRIPT_LANGUAGE)


def get_node_text(node: Any, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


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
        if current.type in {"class_declaration", "interface_declaration", "enum_declaration"}:
            parent_name = _node_name(current, source)
            if parent_name:
                parts.append(parent_name)
        current = current.parent
    parts.reverse()
    parts.append(name)
    return ".".join(parts)


def _extract_parameters(parameter_list: Any, source: bytes) -> list[dict[str, Any]]:
    parameters = []
    for node in _children(parameter_list):
        if node.type not in {"required_parameter", "optional_parameter", "rest_parameter"}:
            continue
        pattern = _field(node, "pattern") or _field(node, "name")
        type_node = _field(node, "type")
        value_node = _field(node, "value")
        is_rest = node.type == "rest_parameter"
        is_optional = node.type == "optional_parameter" or any(
            not child.is_named and child.type == "?" for child in node.children
        )
        parameters.append({
            "name": get_node_text(pattern, source) if pattern is not None else get_node_text(node, source),
            "kind": (
                "rest" if is_rest
                else "destructured" if pattern is not None and pattern.type in {"object_pattern", "array_pattern"}
                else "positional"
            ),
            "annotation": get_node_text(type_node, source) if type_node is not None else None,
            "default": get_node_text(value_node, source) if value_node is not None else None,
            "required": not is_optional and not is_rest and value_node is None,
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


def _function_name(node: Any, source: bytes) -> str | None:
    name = _node_name(node, source)
    if name:
        return name
    parent = node.parent
    if parent is not None and parent.type == "variable_declarator":
        return _field_text(parent, "name", source)
    if parent is not None and parent.type == "assignment_expression":
        return _field_text(parent, "left", source)
    return None


def _contains_jsx(node: Any) -> bool:
    return any(n.type in {"jsx_element", "jsx_self_closing_element", "jsx_fragment"} for n in _walk(node))


def _extract_functions(root: Any, source: bytes) -> list[dict[str, Any]]:
    functions = []
    for node in _walk(root):
        if node.type not in FUNCTION_TYPES or node.type == "method_definition":
            continue
        name = _function_name(node, source)
        if not name:
            continue
        body = _field(node, "body")
        return_type = _field(node, "return_type")
        functions.append({
            "name": name,
            "qualified_name": _qualified_name(node, name, source),
            "parameters": _extract_parameters(_field(node, "parameters"), source),
            "type": None,
            "is_async": any(not c.is_named and c.type == "async" for c in node.children),
            "decorators": [],
            **_position(node),
            "nested_functions": [],
            "local_classes": [],
            "metadata": {
                "language": "typescript",
                "return_type": get_node_text(return_type, source) if return_type is not None else None,
                "type_parameters": _field_text(node, "type_parameters", source),
                "is_arrow_function": node.type == "arrow_function",
                "is_generator": "generator" in node.type,
                "is_declaration": node.type in {"function_declaration", "generator_function_declaration"},
                "is_definition": body is not None,
                "contains_jsx": _contains_jsx(node),
            },
        })
    return functions


def _extract_class_methods(body: Any, qualified: str, source: bytes) -> list[dict[str, Any]]:
    methods = []
    for member in _children(body):
        if member.type != "method_definition":
            continue
        name = _node_name(member, source)
        if not name:
            continue
        return_type = _field(member, "return_type")
        methods.append({
            "name": name,
            "qualified_name": f"{qualified}.{name}",
            "parameters": _extract_parameters(_field(member, "parameters"), source),
            "type": "constructor" if name == "constructor" else "method",
            "is_async": any(not c.is_named and c.type == "async" for c in member.children),
            "decorators": [],
            **_position(member),
            "nested_functions": [],
            "local_classes": [],
            "metadata": {
                "language": "typescript",
                "return_type": get_node_text(return_type, source) if return_type is not None else None,
                "type_parameters": _field_text(member, "type_parameters", source),
                "is_static": any(not c.is_named and c.type == "static" for c in member.children),
                "is_generator": "generator" in member.type,
            },
        })
    return methods


def _heritage_types(node: Any, source: bytes) -> list[str]:
    return [
        get_node_text(child, source)
        for child in _children(node)
        if child.type in {"extends_clause", "implements_clause"}
    ]


def _extract_classes(root: Any, source: bytes) -> list[dict[str, Any]]:
    classes = []
    declaration_types = {
        "class_declaration": "class",
        "interface_declaration": "interface",
        "enum_declaration": "enum",
    }
    for node in _walk(root):
        if node.type not in declaration_types:
            continue
        name = _node_name(node, source)
        if not name:
            continue
        body = _field(node, "body")
        qualified = _qualified_name(node, name, source)
        kind = declaration_types[node.type]
        metadata: dict[str, Any] = {"language": "typescript", "kind": kind}
        type_parameters = _field_text(node, "type_parameters", source)
        if type_parameters:
            metadata["type_parameters"] = type_parameters
        if kind == "interface" and body is not None:
            metadata["members"] = [
                get_node_text(m, source) for m in _children(body)
                if m.type in {"property_signature", "method_signature", "call_signature", "index_signature"}
            ]
        if kind == "enum" and body is not None:
            metadata["members"] = [get_node_text(m, source) for m in _children(body)]
        classes.append({
            "name": name,
            "qualified_name": qualified,
            "bases": _heritage_types(node, source),
            "methods": _extract_class_methods(body, qualified, source),
            "nested_classes": [],
            **_position(node),
            "decorators": [],
            "metadata": metadata,
        })
    return classes


def _extract_type_aliases(root: Any, source: bytes) -> list[dict[str, Any]]:
    aliases = []
    for node in _walk(root):
        if node.type != "type_alias_declaration":
            continue
        name = _node_name(node, source)
        value = _field(node, "value")
        if name:
            aliases.append({
                "name": name,
                "value": get_node_text(value, source) if value is not None else None,
                "type_parameters": _field_text(node, "type_parameters", source),
                **_position(node),
            })
    return aliases


def _extract_import_names(clause: Any, source: bytes, statement_type_only: bool = False) -> list[dict[str, Any]]:
    names = []
    for child in _children(clause):
        if child.type in {"identifier", "type_identifier"}:
            local = get_node_text(child, source)
            names.append({"name": "default", "alias": local, "kind": "default", "is_type_only": statement_type_only})
        elif child.type == "namespace_import":
            ids = [n for n in _children(child) if n.type in {"identifier", "type_identifier"}]
            names.append({
                "name": "*",
                "alias": get_node_text(ids[-1], source) if ids else None,
                "kind": "namespace",
                "is_type_only": statement_type_only,
            })
        elif child.type == "named_imports":
            for specifier in _children(child):
                if specifier.type != "import_specifier":
                    continue
                imported = _field_text(specifier, "name", source)
                local = _field_text(specifier, "alias", source)
                ids = [n for n in _children(specifier) if n.type in {"identifier", "type_identifier", "property_identifier"}]
                if imported is None and ids:
                    imported = get_node_text(ids[0], source)
                if local is None and len(ids) > 1:
                    local = get_node_text(ids[-1], source)
                specifier_type_only = get_node_text(specifier, source).lstrip().startswith("type ")
                if imported:
                    names.append({
                        "name": imported,
                        "alias": local or imported,
                        "kind": "named",
                        "is_type_only": statement_type_only or specifier_type_only,
                    })
    return names


def _extract_export_specifiers(clause: Any, source: bytes, statement_type_only: bool = False) -> list[dict[str, Any]]:
    names = []
    for specifier in _children(clause):
        if specifier.type == "export_specifier":
            local = _field_text(specifier, "name", source)
            exported = _field_text(specifier, "alias", source)
            ids = [n for n in _children(specifier) if n.type in {"identifier", "type_identifier", "property_identifier"}]
            if local is None and ids:
                local = get_node_text(ids[0], source)
            if exported is None and len(ids) > 1:
                exported = get_node_text(ids[-1], source)
            is_type = get_node_text(specifier, source).lstrip().startswith("type ")
            if local:
                names.append({
                    "name": local,
                    "alias": exported or local,
                    "kind": "named",
                    "is_type_only": statement_type_only or is_type,
                })
        elif specifier.type == "namespace_export":
            ids = [n for n in _children(specifier) if n.type in {"identifier", "type_identifier"}]
            names.append({
                "name": "*",
                "alias": get_node_text(ids[-1], source) if ids else None,
                "kind": "namespace",
                "is_type_only": statement_type_only,
            })
    return names


def _extract_declaration_names(declaration: Any, source: bytes) -> list[dict[str, Any]]:
    if declaration is None:
        return []
    kinds = {
        "function_declaration": "function",
        "generator_function_declaration": "function",
        "class_declaration": "class",
        "interface_declaration": "interface",
        "enum_declaration": "enum",
        "type_alias_declaration": "type",
    }
    if declaration.type in kinds:
        name = _field_text(declaration, "name", source)
        if not name:
            return []
        kind = kinds[declaration.type]
        return [{
            "name": name,
            "alias": name,
            "kind": kind,
            "is_type_only": kind in {"interface", "type"},
        }]
    if declaration.type in {"lexical_declaration", "variable_declaration"}:
        result = []
        for child in _children(declaration):
            if child.type != "variable_declarator":
                continue
            name_node = _field(child, "name")
            if name_node is not None:
                name = get_node_text(name_node, source)
                result.append({"name": name, "alias": name, "kind": "variable", "is_type_only": False})
        return result
    return []


def _extract_imports_and_exports(root: Any, source: bytes):
    imports, exports = [], []
    for node in _walk(root):
        if node.type == "import_statement":
            statement = get_node_text(node, source)
            stripped = statement.lstrip()
            is_type_only = stripped.startswith("import type ")
            module = _module_path(_field(node, "source"), source)
            clause = _first_child(node, {"import_clause"})
            imports.append({
                "type": "import",
                "module": module,
                "names": _extract_import_names(clause, source, is_type_only),
                "alias": None,
                "is_relative": bool(module and module.startswith(".")),
                "is_type_only": is_type_only,
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "source_range": _source_range(node),
                "metadata": {"language": "typescript", "statement": statement},
            })

        elif node.type == "export_statement":
            statement = get_node_text(node, source)
            stripped = statement.lstrip()
            declaration = _field(node, "declaration")
            module = _module_path(_field(node, "source"), source)
            clause = _first_child(node, {"export_clause"})
            normalized_statement = " ".join(stripped.split())
            is_default = normalized_statement.startswith("export default")
            is_type_only = normalized_statement.startswith("export type ")

            names = (
                _extract_export_specifiers(clause, source, is_type_only)
                if clause is not None
                else _extract_declaration_names(declaration, source)
            )

            if not names and stripped.startswith("export *"):
                names = [{
                    "name": "*",
                    "alias": None,
                    "kind": "namespace",
                    "is_type_only": is_type_only,
                }]

            if is_default:
                if names:
                    names[0]["alias"] = "default"
                    names[0]["is_default"] = True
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
                "is_type_only": is_type_only,
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "source_range": _source_range(node),
                "metadata": {"language": "typescript", "statement": statement},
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
            "metadata": {"language": "typescript", "resolution": "unresolved"},
        })
    return calls


def parse_typescript_source(
    source_code: str,
    file_path: str | None = None,
    parser: Parser | None = None,
    tsx: bool = False,
) -> dict[str, Any]:
    source = source_code.encode("utf-8")
    tree = (parser or create_parser(tsx=tsx)).parse(source)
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
            "message": "TypeScript syntax error detected",
            "source_range": _source_range(root),
            "node_type": "ERROR",
        })

    imports, exports = _extract_imports_and_exports(root, source)
    return {
        "file_path": file_path,
        "language": "typescript",
        "has_syntax_errors": bool(syntax_errors),
        "syntax_errors": syntax_errors,
        "functions": _extract_functions(root, source),
        "classes": _extract_classes(root, source),
        "imports": imports,
        "exports": exports,
        "function_calls": _extract_calls(root, source),
        "metadata": {
            "parser": "tree-sitter-tsx" if tsx else "tree-sitter-typescript",
            "type_aliases": _extract_type_aliases(root, source),
        },
    }
