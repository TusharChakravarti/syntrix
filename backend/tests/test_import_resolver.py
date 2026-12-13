
from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import resolve_imports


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
            **structure,
        },
    }


def resolve_repository(files):
    file_index = build_file_index(files)
    symbol_index = build_symbol_index(file_index)
    import_index = resolve_imports(file_index, symbol_index)
    print("\n========== EXTERNAL RE-EXPORT CHECK ==========")

    for resolution in import_index.resolutions:
        if (
            resolution.source_file in {
                "fastapi/requests.py",
                "fastapi/websockets.py",
            }
            or resolution.reason == "external_reexport"
        ):
            print(
                resolution.source_file,
                "|", resolution.imported_name,
                "|", resolution.status,
                "|", resolution.reason,
                "|", resolution.target_file,
            )

    return file_index, symbol_index, import_index


def make_function(name, qualified_name):
    return {
        "name": name,
        "qualified_name": qualified_name,
        "start_line": 1,
        "end_line": 5,
        "start_byte": 0,
        "end_byte": 50,
    }


def test_resolves_python_named_import():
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
                ]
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

    _, _, import_index = resolve_repository(files)

    resolutions = import_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "resolved"
    assert resolutions[0].module_file == "app/services/auth.py"
    assert resolutions[0].target_file == "app/services/auth.py"
    assert resolutions[0].imported_name == "login"
    assert resolutions[0].local_name == "login"


def test_resolves_python_aliased_import():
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
                ]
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

    _, _, import_index = resolve_repository(files)

    resolutions = import_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "resolved"
    assert resolutions[0].target_file == "app/services/auth.py"
    assert resolutions[0].imported_name == "login"
    assert resolutions[0].local_name == "authenticate"


def test_resolves_python_namespace_import():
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
                ]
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

    _, _, import_index = resolve_repository(files)

    resolutions = import_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "resolved"
    assert resolutions[0].module_file == "app/services/auth.py"
    assert resolutions[0].target_file == "app/services/auth.py"
    assert resolutions[0].is_namespace_import is True
    # `import app.services.auth` binds the name `app`.
    assert resolutions[0].local_name == "app"


def test_resolves_python_aliased_namespace_import():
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
                ]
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

    _, _, import_index = resolve_repository(files)

    resolutions = import_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "resolved"
    assert resolutions[0].local_name == "auth"
    assert resolutions[0].target_file == "app/services/auth.py"


def test_resolves_python_submodule_import():
    files = [
        make_file(
            "app/main.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "app.services",
                        "imports": [{"name": "auth", "alias": None}],
                    }
                ]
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

    _, _, import_index = resolve_repository(files)

    resolutions = import_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "resolved"
    assert resolutions[0].target_file == "app/services/auth.py"
    assert resolutions[0].imported_name == "auth"


def test_classifies_missing_python_module_as_external():
    files = [
        make_file(
            "app/main.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "third_party_package",
                        "imports": [{"name": "Client", "alias": None}],
                    }
                ]
            },
        )
    ]

    _, _, import_index = resolve_repository(files)

    resolutions = import_index.find_from_file("app/main.py")

    assert len(resolutions) == 1
    assert resolutions[0].status == "external"
    assert resolutions[0].reason == "external_python_module"



def test_classifies_direct_external_reexport():
    files = [
        make_file(
            "app/main.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "app.compat",
                        "imports": [{"name": "Client", "alias": None}],
                    }
                ]
            },
        ),
        make_file(
            "app/compat.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "third_party_package",
                        "imports": [{"name": "Client", "alias": "Client"}],
                    }
                ]
            },
        ),
    ]

    _, _, import_index = resolve_repository(files)
    resolution = import_index.find_from_file("app/main.py")[0]

    assert resolution.status == "external"
    assert resolution.reason == "external_reexport"
    assert resolution.module_file == "app/compat.py"
    assert resolution.target_file == "app/compat.py"
    assert resolution.target_symbol is None


def test_classifies_transitive_external_reexport():
    files = [
        make_file(
            "app/main.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "app.public_api",
                        "imports": [{"name": "Client", "alias": None}],
                    }
                ]
            },
        ),
        make_file(
            "app/public_api.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "app.compat",
                        "imports": [{"name": "Client", "alias": None}],
                    }
                ]
            },
        ),
        make_file(
            "app/compat.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "third_party_package",
                        "imports": [{"name": "Client", "alias": None}],
                    }
                ]
            },
        ),
    ]

    _, _, import_index = resolve_repository(files)
    resolution = import_index.find_from_file("app/main.py")[0]

    assert resolution.status == "external"
    assert resolution.reason == "external_reexport"
    assert resolution.module_file == "app/public_api.py"
    assert resolution.target_file == "app/public_api.py"


def test_prefers_local_submodule_over_external_reexport_name():
    files = [
        make_file(
            "app/main.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "app",
                        "imports": [{"name": "status", "alias": None}],
                    }
                ]
            },
        ),
        make_file(
            "app/__init__.py",
            {
                "imports": [
                    {
                        "type": "from",
                        "module": "starlette",
                        "imports": [{"name": "status", "alias": "status"}],
                    }
                ]
            },
        ),
        make_file(
            "app/status.py",
            {
                "functions": [
                    make_function("get_status", "get_status"),
                ]
            },
        ),
    ]

    _, _, import_index = resolve_repository(files)
    resolution = import_index.find_from_file("app/main.py")[0]

    assert resolution.status == "resolved"
    assert resolution.target_file == "app/status.py"
    assert resolution.reason != "external_reexport"
