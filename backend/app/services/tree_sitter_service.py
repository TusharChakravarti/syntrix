
from __future__ import annotations

from typing import Any, Optional


import tree_sitter_python as tspython
from tree_sitter import Language, Parser


# --- parser setup ---------------------------------------------------------

PYTHON_LANGUAGE = Language(tspython.language())


def create_parser() -> Parser:
    # one parser per worker, Parser isn't safe to share across threads/tasks
    return Parser(PYTHON_LANGUAGE)


# --- tree-sitter helpers --------------------------------------------------

def get_node_text(node: Any, source_bytes: bytes) -> Optional[str]:
    if node is None:
        return None

    try:
        # slice bytes, not str. tree-sitter offsets are byte offsets
        return source_bytes[node.start_byte:node.end_byte].decode(
            "utf-8", errors="replace"
        )
    except (AttributeError, IndexError, TypeError):
        return None


def get_field(node: Any, field_name: str) -> Any:
    if node is None:
        return None
    try:
        return node.child_by_field_name(field_name)
    except (AttributeError, IndexError):
        return None


def get_field_children(node: Any, field_name: str) -> list[Any]:
    # for fields that can repeat, e.g. `import a, b, c`
    if node is None:
        return []
    try:
        return list(node.children_by_field_name(field_name))
    except (AttributeError, IndexError):
        child = get_field(node, field_name)
        return [child] if child is not None else []


def named_children(node: Any) -> list[Any]:
    if node is None:
        return []
    try:
        return list(node.named_children)
    except (AttributeError, TypeError):
        return []


def node_has_error(node: Any) -> bool:
    if node is None:
        return False
    try:
        return bool(node.has_error)
    except AttributeError:
        return False


def get_definition_and_decorators(
    node: Any, source_bytes: bytes
) -> tuple[Any, list[str]]:
    # decorated_definition wraps the real def/class, peel it off and keep the decorators
    decorators: list[str] = []
    current = node

    while current is not None and current.type == "decorated_definition":
        next_definition = None
        for child in named_children(current):
            if child.type == "decorator":
                decorator_text = get_node_text(child, source_bytes)
                if decorator_text:
                    decorators.append(decorator_text.lstrip("@").strip())
            elif child.type in ("function_definition", "class_definition"):
                next_definition = child
        if next_definition is None:
            break
        current = next_definition

    return current, decorators


def get_definition_name(node: Any, source_bytes: bytes) -> Optional[str]:
    return get_node_text(get_field(node, "name"), source_bytes)


def get_line_range(node: Any) -> dict[str, int]:
    # tree-sitter rows start at 0, editors and humans start at 1
    return {
        "start_line": node.start_point.row + 1,
        "end_line": node.end_point.row + 1,
    }


def get_source_range(node: Any) -> dict[str, int]:
    return {
        **get_line_range(node),
        "start_byte": node.start_byte,
        "end_byte": node.end_byte,
    }


def collect_syntax_errors(root_node: Any) -> list[dict[str, Any]]:
    # tree-sitter recovers from bad syntax by inserting ERROR / MISSING nodes
    errors: list[dict[str, Any]] = []
    stack = [root_node]

    while stack:
        node = stack.pop()

        if node.type == "ERROR" or getattr(node, "is_missing", False):
            errors.append({
                "type": "missing" if getattr(node, "is_missing", False) else "error",
                "node_type": node.type,
                **get_source_range(node),
            })

        # reversed so pops come out in source order
        stack.extend(reversed(named_children(node)))

    return errors


# --- parameters -----------------------------------------------------------

def _parameter_name(parameter_node: Any, source_bytes: bytes) -> Optional[str]:
    name_node = get_field(parameter_node, "name")
    if name_node is not None:
        return get_node_text(name_node, source_bytes)

    # *args / **kwargs patterns have no `name` field, so go find the identifier
    stack = list(reversed(named_children(parameter_node)))
    while stack:
        candidate = stack.pop()
        if candidate.type == "identifier":
            return get_node_text(candidate, source_bytes)
        # don't dig into annotations/defaults, an identifier there isn't the param
        if candidate.type in ("type", "expression"):
            continue
        stack.extend(reversed(named_children(candidate)))

    if parameter_node.type == "identifier":
        return get_node_text(parameter_node, source_bytes)

    return None

def _get_parameter_splat_type(parameter_node: Any) -> Optional[str]:
    if parameter_node.type in (
        "list_splat_pattern",
        "dictionary_splat_pattern",
    ):
        return parameter_node.type

    for child in named_children(parameter_node):
        if child.type in (
            "list_splat_pattern",
            "dictionary_splat_pattern",
        ):
            return child.type

    return None


def extract_parameters(
    parameter_node: Any, source_bytes: bytes
) -> list[dict[str, Any]]:
    # kinds: positional_only, positional_or_keyword, var_positional,
    #        keyword_only, var_keyword
    if parameter_node is None:
        return []

    parameters: list[dict[str, Any]] = []
    keyword_only = False
    positional_only_boundary: Optional[int] = None

    for parameter in named_children(parameter_node):
        parameter_type = parameter.type

        # `/` marker. Everything before it is positional-only, fixed up after the loop
        # (second name is kept in case the grammar renames the node again)
        if parameter_type in ("positional_separator", "positional_only_separator"):
            positional_only_boundary = len(parameters)
            continue

        # bare `*`, anything after it is keyword-only
        if parameter_type in ("keyword_separator",):
            keyword_only = True
            continue

        splat_type = _get_parameter_splat_type(parameter)

        if splat_type == "list_splat_pattern":
            keyword_only = True
            kind = "var_positional"

        elif splat_type == "dictionary_splat_pattern":
            kind = "var_keyword"

        else:
            kind = "keyword_only" if keyword_only else "positional_or_keyword"
        


     

        name = _parameter_name(parameter, source_bytes)
        if not name:
            # broken/half-typed param from error recovery, skip it
            continue

        annotation_node = get_field(parameter, "type")
        default_node = get_field(parameter, "value")

        # some grammar versions don't expose type/value as fields. not guessing
        # here, they just come back as None
        item: dict[str, Any] = {
            "name": name,
            "kind": kind,
            "annotation": get_node_text(annotation_node, source_bytes),
            "default": get_node_text(default_node, source_bytes),
            "required": (
            default_node is None
            and kind not in ("var_positional", "var_keyword")
        ),
        }
        parameters.append(item)

    if positional_only_boundary is not None:
        for index in range(min(positional_only_boundary, len(parameters))):
            if parameters[index]["kind"] == "positional_or_keyword":
                parameters[index]["kind"] = "positional_only"

    return parameters


# --- functions and classes ------------------------------------------------

def _make_function_info(
    definition_node: Any,
    wrapper_node: Any,
    decorators: list[str],
    source_bytes: bytes,
    qualified_name: str,
) -> dict[str, Any]:
    name = get_definition_name(definition_node, source_bytes) or "<anonymous>"
    parameters_node = get_field(definition_node, "parameters")
    body_node = get_field(definition_node, "body")

    # use the decorated wrapper for the range so decorators are included
    full_range_node = wrapper_node or definition_node
    return {
        "name": name,
        "qualified_name": qualified_name,
        "is_async": any(
            child.type == "async" for child in getattr(definition_node, "children", [])
        ),
        "decorators": decorators,
        "parameters": extract_parameters(parameters_node, source_bytes),
        **get_source_range(full_range_node),
        "nested_functions": [],
        "local_classes": [],
        # internal only, stripped by _strip_internal_nodes before we return
        "body_node": body_node,
    }


def _make_class_info(
    definition_node: Any,
    wrapper_node: Any,
    decorators: list[str],
    source_bytes: bytes,
    qualified_name: str,
) -> dict[str, Any]:
    name = get_definition_name(definition_node, source_bytes) or "<anonymous>"
    superclass_node = get_field(definition_node, "superclasses")
    bases = [
    get_node_text(child, source_bytes)
    for child in named_children(superclass_node)
    if child.type != "keyword_argument"
    and get_node_text(child, source_bytes)
]
    return {
        "name": name,
        "qualified_name": qualified_name,
        "bases": bases,
        "decorators": decorators,
        **get_source_range(wrapper_node or definition_node),
        "methods": [],
        "nested_classes": [],
        "body_node": get_field(definition_node, "body"),
    }


def _definition_children_in_scope(scope_node: Any) -> list[Any]:
    """
    Collect function/class definitions belonging to this scope.

    Traverse all intermediate syntax nodes, including blocks and
    conditional branches, but stop when a nested function or class
    definition is encountered.
    """
    found: list[Any] = []

    def walk(node: Any) -> None:
        for child in named_children(node):
            if child.type in (
                "function_definition",
                "class_definition",
                "decorated_definition",
            ):
                found.append(child)
                continue

            walk(child)

    walk(scope_node)
    return found

def _extract_function_tree(
    scope_node: Any,
    source_bytes: bytes,
    parent_qualified_name: Optional[str] = None,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []

    for candidate in _definition_children_in_scope(scope_node):
        definition, decorators = get_definition_and_decorators(candidate, source_bytes)
        if definition is None or definition.type != "function_definition":
            continue

        name = get_definition_name(definition, source_bytes) or "<anonymous>"
        qualified = (
            f"{parent_qualified_name}.{name}"
            if parent_qualified_name else name
        )
        info = _make_function_info(
            definition, candidate, decorators, source_bytes, qualified
        )

        body = info["body_node"]
        if body is not None:
            info["nested_functions"] = _extract_function_tree(
                body, source_bytes, qualified
            )
            # a class defined inside a function hangs off the function,
            # it is not a nested class of anything
            info["local_classes"] = _extract_class_tree(
                body, source_bytes, qualified, allow_conditional=True
            )

        results.append(info)

    return results


def _extract_class_tree(
    scope_node: Any,
    source_bytes: bytes,
    parent_qualified_name: Optional[str] = None,
    allow_conditional: bool = True,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []

    # allow_conditional=False means scope_node is a _SingleNodeScope (see below),
    # so its children are already the exact nodes we want
    candidates = (
        _definition_children_in_scope(scope_node)
        if allow_conditional else named_children(scope_node)
    )

    for candidate in candidates:
        definition, decorators = get_definition_and_decorators(candidate, source_bytes)
        if definition is None or definition.type != "class_definition":
            continue

        name = get_definition_name(definition, source_bytes) or "<anonymous>"
        qualified = (
            f"{parent_qualified_name}.{name}"
            if parent_qualified_name else name
        )
        info = _make_class_info(
            definition, candidate, decorators, source_bytes, qualified
        )

        body = info["body_node"]
        if body is not None:
            # methods, including ones under class-level if/try
            method_candidates = _definition_children_in_scope(body)
            for method_candidate in method_candidates:
                method_definition, method_decorators = get_definition_and_decorators(
                    method_candidate, source_bytes
                )
                if (
                    method_definition is None
                    or method_definition.type != "function_definition"
                ):
                    continue

                method_name = (
                    get_definition_name(method_definition, source_bytes)
                    or "<anonymous>"
                )
                method_qualified = f"{qualified}.{method_name}"
                method_info = _make_function_info(
                    method_definition,
                    method_candidate,
                    method_decorators,
                    source_bytes,
                    method_qualified,
                )
                method_info["type"] = (
                    "constructor" if method_name == "__init__" else "method"
                )
                method_body = method_info["body_node"]

                if method_body is not None:
                    method_info["nested_functions"] = _extract_function_tree(
                        method_body, source_bytes, method_qualified
                    )
                    method_info["local_classes"] = _extract_class_tree(
                        method_body, source_bytes, method_qualified,
                        allow_conditional=True,
                    )

                info["methods"].append(method_info)

            # nested classes: only those directly in the class body.
            # classes inside methods are local_classes, handled above
            nested_candidates = _definition_children_in_scope(body)
            for nested_candidate in nested_candidates:
                nested_definition, _ = get_definition_and_decorators(
                    nested_candidate, source_bytes
                )
                if nested_definition is not None and nested_definition.type == "class_definition":
                    info["nested_classes"].extend(
                        _extract_class_tree(
                            _single_node_scope(nested_candidate),
                            source_bytes,
                            qualified,
                            allow_conditional=False,
                        )
                    )

        results.append(info)

    return results


class _SingleNodeScope:
    # Fake "scope" that holds exactly one node. Lets us push a single nested
    # class back through _extract_class_tree without re-walking the whole body.
    def __init__(self, node: Any) -> None:
        self.named_children = [node]


def _single_node_scope(node: Any) -> _SingleNodeScope:
    return _SingleNodeScope(node)


def _strip_internal_nodes(value: Any) -> Any:
    # body_node is a tree-sitter Node, not JSON serializable. Drop it recursively.
    if isinstance(value, dict):
        return {
            key: _strip_internal_nodes(item)
            for key, item in value.items()
            if key != "body_node"
        }
    if isinstance(value, list):
        return [_strip_internal_nodes(item) for item in value]
    return value


# --- imports --------------------------------------------------------------

def _extract_import_alias(node: Any, source_bytes: bytes) -> dict[str, Any]:
    if node.type == "aliased_import":
        actual = get_field(node, "name")
        alias = get_field(node, "alias")
        return {
            "name": get_node_text(actual, source_bytes),
            "alias": get_node_text(alias, source_bytes),
        }
    return {"name": get_node_text(node, source_bytes), "alias": None}


def extract_imports(root_node: Any, source_bytes: bytes) -> list[dict[str, Any]]:
    imports: list[dict[str, Any]] = []
    stack = [root_node]

    while stack:
        node = stack.pop()

        if node.type == "import_statement":
            import_nodes = get_field_children(node, "name")
            for import_node in import_nodes:
                imports.append({
                    "type": "import",
                    **_extract_import_alias(import_node, source_bytes),
                    **get_line_range(node),
                })

        elif node.type == "import_from_statement":
            module_node = get_field(node, "module_name")
            imported_nodes = get_field_children(node, "name")
            imported_names = [
                _extract_import_alias(item, source_bytes)
                for item in imported_nodes
            ]

            # `from x import *` has no name field, so look for it by node type
            for child in named_children(node):
                if child.type == "wildcard_import":
                    imported_names.append({"name": "*", "alias": None})

            imports.append({
                "type": "from",
                "module": get_node_text(module_node, source_bytes),
                "imports": imported_names,
                **get_line_range(node),
            })

        # keep going, imports can sit inside functions, classes and if blocks
        stack.extend(reversed(named_children(node)))

    return imports


# --- calls ----------------------------------------------------------------

def _describe_call_target(function_node: Any, source_bytes: bytes) -> dict[str, Any]:
    if function_node is None:
        return {
            "function": None,
            "object": None,
            "call_type": "unknown",
            "expression": None,
        }

    expression = get_node_text(function_node, source_bytes)

    if function_node.type == "identifier":
        return {
            "function": expression,
            "object": None,
            "call_type": "direct",
            "expression": expression,
        }

    if function_node.type == "attribute":
        object_node = get_field(function_node, "object")
        attribute_node = get_field(function_node, "attribute")
        return {
            "function": get_node_text(attribute_node, source_bytes),
            "object": get_node_text(object_node, source_bytes),
            "call_type": "method",
            "expression": expression,
        }

    # things like foo()(), handlers[k](), (lambda: 1)(). Keep the raw
    # expression so the call isn't silently dropped
    return {
        "function": expression,
        "object": None,
        "call_type": "expression",
        "expression": expression,
    }


def extract_function_calls(root_node: Any, source_bytes: bytes) -> list[dict[str, Any]]:
    # `caller` is the full dotted scope, e.g. "Service.method.inner".
    # Module-level calls get caller=None.
    calls: list[dict[str, Any]] = []

    def walk(node: Any, scope_stack: tuple[str, ...] = ()) -> None:
        if node is None:
            return

        if node.type == "decorated_definition":
            definition, _ = get_definition_and_decorators(node, source_bytes)
            # decorators run when the def is evaluated, so they belong to the
            # outer scope, not the function they decorate
            for child in named_children(node):
                if child.type == "decorator":
                    walk(child, scope_stack)
                elif child == definition:
                    walk(child, scope_stack)
            return

        if node.type == "class_definition":
            name = get_definition_name(node, source_bytes) or "<anonymous>"
            class_scope = scope_stack + (name,)
            body = get_field(node, "body")

            # base class expressions are evaluated in the parent scope,
            # only the body gets the class scope
            for child in named_children(node):
                if body is not None and child == body:
                    walk(child, class_scope)
                else:
                    walk(child, scope_stack)
            return

        if node.type == "function_definition":
            name = get_definition_name(node, source_bytes) or "<anonymous>"
            body = get_field(node, "body")

            # same idea: default values and annotations run in the enclosing
            # scope, e.g. def f(x=load()) calls load() from outside f
            for child in named_children(node):
                if body is not None and child == body:
                    walk(child, scope_stack + (name,))
                else:
                    walk(child, scope_stack)
            return

        if node.type == "call":
            target = _describe_call_target(
                get_field(node, "function"), source_bytes
            )
            caller = ".".join(scope_stack) if scope_stack else None
            calls.append({
                **target,
                "caller": caller,
                "line": node.start_point.row + 1,
                "start_byte": node.start_byte,
                "end_byte": node.end_byte,
            })

        # no return above for calls on purpose, args can contain more calls
        for child in named_children(node):
            walk(child, scope_stack)

    walk(root_node)
    return calls


# --- public api -----------------------------------------------------------

def extract_code_structure(
    root_node: Any,
    source_bytes: bytes,
    file_path: Optional[str] = None,
) -> dict[str, Any]:
    top_level_functions = _extract_function_tree(root_node, source_bytes)
    top_level_classes = _extract_class_tree(
        root_node, source_bytes, allow_conditional=True
    )

    result = {
        "file_path": file_path,
        "language": "python",
        "has_syntax_errors": node_has_error(root_node),
        "syntax_errors": collect_syntax_errors(root_node),
        "functions": _strip_internal_nodes(top_level_functions),
        "classes": _strip_internal_nodes(top_level_classes),
        "imports": extract_imports(root_node, source_bytes),
        "function_calls": extract_function_calls(root_node, source_bytes),
    }
    return result


def parse_python_source(
    source_code: str,
    file_path: Optional[str] = None,
    parser: Optional[Parser] = None,
) -> dict[str, Any]:
    active_parser = parser or create_parser()
    source_bytes = source_code.encode("utf-8")
    tree = active_parser.parse(source_bytes)
    return extract_code_structure(tree.root_node, source_bytes, file_path)
