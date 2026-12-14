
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


def make_java_file(file_path, package="", **structure):
    return {
        "file_path": file_path,
        "language": "java",
        "structure": {
            "language": "java",
            "metadata": {"package": package},
            "functions": [],
            "classes": [],
            "imports": [],
            "exports": [],
            "function_calls": [],
            **structure,
        },
    }


def make_java_class(name, qualified_name, methods=None):
    return {
        "name": name,
        "qualified_name": qualified_name,
        "methods": methods or [],
        "nested_classes": [],
        "metadata": {"language": "java"},
    }


def make_java_method(name, qualified_name):
    return {
        "name": name,
        "qualified_name": qualified_name,
        "type": "method",
        "metadata": {"language": "java", "member_kind": "method"},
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

def make_java_import(module, name, *, is_static=False, is_wildcard=False):
    return {
        "type": "import",
        "name": name,
        "module": module,
        "alias": None,
        "imports": [{"name": name, "alias": None}],
        "is_relative": False,
        "is_type_only": False,
        "start_line": 1,
        "end_line": 1,
        "metadata": {
            "language": "java",
            "is_static": is_static,
            "is_wildcard": is_wildcard,
        },
    }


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




def test_resolves_java_named_import():
    files = [
        make_java_file(
            "com/example/Main.java",
            "com.example",
            imports=[{
                "type": "import",
                "module": "com.example.models",
                "name": "User",
                "metadata": {"is_static": False, "is_wildcard": False},
            }],
        ),
        make_java_file(
            "com/example/models/User.java",
            "com.example.models",
            classes=[
                make_java_class("User", "com.example.models.User")
            ],
        ),
    ]

    _, _, index = resolve_repository(files)
    resolution = index.find_from_file("com/example/Main.java")[0]

    assert resolution.status == "resolved"
    assert resolution.target_file == "com/example/models/User.java"
    assert resolution.target_symbol.name == "User"


def test_resolves_java_static_named_import():
    files = [
        make_java_file(
            "com/example/Main.java",
            "com.example",
            imports=[{
                "type": "import",
                "module": "com.example.Utils",
                "name": "parse",
                "metadata": {"is_static": True, "is_wildcard": False},
            }],
        ),
        make_java_file(
            "com/example/Utils.java",
            "com.example",
            classes=[
                make_java_class(
                    "Utils",
                    "com.example.Utils",
                    methods=[
                        make_java_method(
                            "parse", "com.example.Utils.parse"
                        )
                    ],
                )
            ],
        ),
    ]

    _, _, index = resolve_repository(files)
    resolution = index.find_from_file("com/example/Main.java")[0]

    assert resolution.status == "resolved"
    assert resolution.target_file == "com/example/Utils.java"
    assert resolution.target_symbol.name == "parse"


def test_resolves_java_package_wildcard_import():
    files = [
        make_java_file(
            "com/example/Main.java",
            "com.example",
            imports=[{
                "type": "import",
                "module": "com.example.services",
                "name": "*",
                "metadata": {"is_static": False, "is_wildcard": True},
            }],
        ),
        make_java_file(
            "com/example/services/UserService.java",
            "com.example.services",
            classes=[
                make_java_class(
                    "UserService",
                    "com.example.services.UserService",
                )
            ],
        ),
    ]

    _, _, index = resolve_repository(files)
    resolution = index.find_from_file("com/example/Main.java")[0]

    assert resolution.status == "resolved"
    assert resolution.reason == "wildcard_package_import"
    assert resolution.is_namespace_import is True


def test_resolves_java_static_wildcard_import():
    files = [
        make_java_file(
            "com/example/Main.java",
            "com.example",
            imports=[{
                "type": "import",
                "module": "com.example.Utils",
                "name": "*",
                "metadata": {"is_static": True, "is_wildcard": True},
            }],
        ),
        make_java_file(
            "com/example/Utils.java",
            "com.example",
            classes=[
                make_java_class("Utils", "com.example.Utils")
            ],
        ),
    ]

    _, _, index = resolve_repository(files)
    resolution = index.find_from_file("com/example/Main.java")[0]

    assert resolution.status == "resolved"
    assert resolution.reason == "static_wildcard_import"
    assert resolution.target_file == "com/example/Utils.java"
    assert resolution.is_namespace_import is True

def test_classifies_missing_java_import_as_external():
    files = [
        make_java_file(
            "src/main/java/com/example/App.java",
            package="com.example",
            imports=[
                {
                    "type": "import",
                    "module": "org.springframework.web.bind.annotation",
                    "name": "GetMapping",
                    "metadata": {
                        "language": "java",
                        "is_static": False,
                        "is_wildcard": False,
                    },
                    "start_line": 1,
                    "end_line": 1,
                }
            ],
        )
    ]

    _, _, import_index = resolve_repository(files)

    resolution = import_index.resolutions[0]

    assert resolution.status == "external"
    assert resolution.reason == "external_java_import"
    assert resolution.target_file is None

def test_resolves_java_overloaded_static_method_import():
    methods = [
        make_java_method("parse", "com.example.Utils.parse"),
        make_java_method("parse", "com.example.Utils.parse"),
    ]

    files = [
        make_java_file(
            "src/main/java/com/example/Utils.java",
            package="com.example",
            classes=[
                make_java_class(
                    "Utils",
                    "com.example.Utils",
                    methods=methods,
                )
            ],
        ),
        make_java_file(
            "src/main/java/com/example/App.java",
            package="com.example",
            imports=[
                {
                    "type": "import",
                    "module": "com.example.Utils",
                    "name": "parse",
                    "metadata": {
                        "language": "java",
                        "is_static": True,
                        "is_wildcard": False,
                    },
                    "start_line": 1,
                    "end_line": 1,
                }
            ],
        ),
    ]

    _, _, import_index = resolve_repository(files)

    resolution = next(
        item
        for item in import_index.resolutions
        if item.source_file.endswith("App.java")
    )

    assert resolution.status == "resolved"
    assert resolution.reason == "static_overloaded_import"
    assert resolution.target_file.endswith("Utils.java")


def test_classifies_jdk_import_as_external():
    files = [
        make_java_file(
            "src/Main.java",
            package="app",
            imports=[make_java_import("java.util", "List")],
        ),
    ]

    _, _, import_index = resolve_repository(files)

    result = import_index.resolutions[0]

    assert result.status == "external"
    assert result.reason == "external_java_import"


def test_classifies_third_party_import_as_external():
    files = [
        make_java_file(
            "src/Main.java",
            package="app",
            imports=[make_java_import("org.slf4j", "Logger")],
        ),
    ]

    _, _, import_index = resolve_repository(files)

    result = import_index.resolutions[0]

    assert result.status == "external"
    assert result.reason == "external_java_import"


def test_resolves_same_package_class_import():
    files = [
        make_java_file(
            "src/com/example/User.java",
            package="com.example",
            classes=[
                make_java_class("User", "com.example.User"),
            ],
        ),
        make_java_file(
            "src/com/example/UserService.java",
            package="com.example",
            imports=[
                make_java_import("com.example", "User"),
            ],
        ),
    ]

    _, _, import_index = resolve_repository(files)

    result = import_index.resolutions[0]

    assert result.status == "resolved"
    assert result.target_file == "src/com/example/User.java"
    assert result.target_symbol.name == "User"


def test_classifies_missing_class_in_known_package_as_unresolved():
    files = [
        make_java_file(
            "src/com/example/models/User.java",
            package="com.example.models",
            classes=[
                make_java_class(
                    "User",
                    "com.example.models.User",
                ),
            ],
        ),
        make_java_file(
            "src/app/Main.java",
            package="app",
            imports=[
                make_java_import(
                    "com.example.models",
                    "DoesNotExist",
                ),
            ],
        ),
    ]

    _, _, import_index = resolve_repository(files)

    result = import_index.resolutions[0]

    assert result.status == "unresolved"
    assert result.reason == "imported_type_not_found"
    assert result.target_file is None

def test_resolves_local_python_reexport():
    files = [
        make_file(
            "app/main.py",
            {
                "imports": [{
                    "type": "from",
                    "module": "app",
                    "imports": [{"name": "login", "alias": None}],
                }]
            },
        ),
        make_file(
            "app/__init__.py",
            {
                "imports": [{
                    "type": "from",
                    "module": ".auth",
                    "imports": [{"name": "login", "alias": None}],
                }]
            },
        ),
        make_file(
            "app/auth.py",
            {"functions": [make_function("login", "login")]},
        ),
    ]

    _, _, import_index = resolve_repository(files)
    res = import_index.find_from_file("app/main.py")[0]

    assert res.status == "resolved"
    assert res.module_file == "app/__init__.py"
    assert res.target_file == "app/auth.py"
    assert res.target_symbol.name == "login"