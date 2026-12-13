
from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import resolve_imports
from app.services.dependency_resolver.call_resolver import resolve_calls


def make_file(file_path, structure):
    return {
        "file_path": file_path,
        "language": "python",
        "structure": {
            "language": "python",
            "functions": [],
            "classes": [],
            "imports": [],
            "exports": [],
            "function_calls": [],
            **structure,
        },
    }


def make_function(name, qualified_name):
    return {
        "name": name,
        "qualified_name": qualified_name,
        "start_line": 1,
        "end_line": 5,
        "start_byte": 0,
        "end_byte": 50,
    }


def make_call(function, *, object_name=None, caller=None, call_type="direct"):
    return {
        "function": function,
        "object": object_name,
        "caller": caller,
        "call_type": call_type,
        "expression": (
            f"{object_name}.{function}"
            if object_name
            else function
        ),
        "line": 10,
        "start_byte": 100,
        "end_byte": 120,
    }


def resolve_repository(files):
    file_index = build_file_index(files)
    symbol_index = build_symbol_index(file_index)
    import_index = resolve_imports(file_index, symbol_index)
    call_index = resolve_calls(file_index, symbol_index, import_index)
    return file_index, symbol_index, import_index, call_index


def test_resolves_same_file_function_call():
    files = [
        make_file(
            "app/main.py",
            {
                "functions": [
                    make_function("login", "login"),
                    make_function("main", "main"),
                ],
                "function_calls": [
                    make_call("login", caller="main"),
                ],
            },
        )
    ]

    _, _, _, call_index = resolve_repository(files)

    resolutions = call_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "resolved"
    assert resolutions[0].target_file == "app/main.py"
    assert resolutions[0].target_symbol.name == "login"


def test_resolves_imported_function_call():
    files = [
        make_file(
            "app/main.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "app.services.auth",
                        "imports": [{"name": "login", "alias": None}],
                    }
                ],
                "functions": [make_function("main", "main")],
                "function_calls": [
                    make_call("login", caller="main"),
                ],
            },
        ),
        make_file(
            "app/services/auth.py",
            {
                "functions": [
                    make_function("login", "login"),
                ]
            },
        ),
    ]

    _, _, _, call_index = resolve_repository(files)

    resolutions = call_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "resolved"
    assert resolutions[0].target_file == "app/services/auth.py"
    assert resolutions[0].target_symbol.name == "login"


def test_resolves_aliased_imported_function_call():
    files = [
        make_file(
            "app/main.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "app.services.auth",
                        "imports": [
                            {"name": "login", "alias": "authenticate"}
                        ],
                    }
                ],
                "function_calls": [
                    make_call("authenticate"),
                ],
            },
        ),
        make_file(
            "app/services/auth.py",
            {
                "functions": [
                    make_function("login", "login"),
                ]
            },
        ),
    ]

    _, _, _, call_index = resolve_repository(files)

    resolutions = call_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "resolved"
    assert resolutions[0].target_file == "app/services/auth.py"
    assert resolutions[0].target_symbol.name == "login"


def test_resolves_namespace_import_function_call():
    files = [
        make_file(
            "app/main.py",
            {
                "imports": [
                    {
                        "type": "import",
                        "name": "app.services.auth",
                        "alias": None,
                    }
                ],
                "function_calls": [
                    make_call(
                        "login",
                        object_name="app.services.auth",
                        call_type="method",
                    )
                ],
            },
        ),
        make_file(
            "app/services/auth.py",
            {
                "functions": [
                    make_function("login", "login"),
                ]
            },
        ),
    ]

    _, _, _, call_index = resolve_repository(files)

    resolutions = call_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "resolved"
    assert resolutions[0].target_file == "app/services/auth.py"
    assert resolutions[0].target_symbol.name == "login"


def test_resolves_aliased_namespace_import_function_call():
    files = [
        make_file(
            "app/main.py",
            {
                "imports": [
                    {
                        "type": "import",
                        "name": "app.services.auth",
                        "alias": "auth",
                    }
                ],
                "function_calls": [
                    make_call(
                        "login",
                        object_name="auth",
                        call_type="method",
                    )
                ],
            },
        ),
        make_file(
            "app/services/auth.py",
            {
                "functions": [
                    make_function("login", "login"),
                ]
            },
        ),
    ]

    _, _, _, call_index = resolve_repository(files)

    resolutions = call_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "resolved"
    assert resolutions[0].target_file == "app/services/auth.py"
    assert resolutions[0].target_symbol.name == "login"


def test_classifies_python_builtin_call_as_external():
    files = [
        make_file(
            "app/main.py",
            {
                "function_calls": [
                    make_call("print"),
                ]
            },
        )
    ]

    _, _, _, call_index = resolve_repository(files)

    resolutions = call_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "external"


def test_keeps_unknown_method_receiver_unresolved():
    files = [
        make_file(
            "app/main.py",
            {
                "function_calls": [
                    make_call(
                        "save",
                        object_name="unknown_client",
                        call_type="method",
                    )
                ]
            },
        )
    ]

    _, _, _, call_index = resolve_repository(files)

    resolutions = call_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "unresolved"
    assert resolutions[0].reason == "unknown_method_receiver"


def test_keeps_missing_function_call_unresolved():
    files = [
        make_file(
            "app/main.py",
            {
                "function_calls": [
                    make_call("missing_function"),
                ]
            },
        )
    ]

    _, _, _, call_index = resolve_repository(files)

    resolutions = call_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "unresolved"
    assert resolutions[0].reason == "function_definition_not_found"


def test_call_resolution_indexes_by_source_and_target():
    files = [
        make_file(
            "app/main.py",
            {
                "function_calls": [
                    make_call("login"),
                ]
            },
        ),
        make_file(
            "app/auth.py",
            {
                "functions": [
                    make_function("login", "login"),
                ]
            },
        ),
    ]

    _, _, _, call_index = resolve_repository(files)

    # This call is intentionally unresolved because there is no import.
    source_resolutions = call_index.find_from_file("app/main.py")

    assert len(source_resolutions) == 1
    assert source_resolutions[0].status == "unresolved"
    assert call_index.find_to_file("app/auth.py") == []
