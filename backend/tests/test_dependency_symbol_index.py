
import pytest

from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import (
    build_symbol_index,
)


def make_file(file_path: str, structure: dict) -> dict:
    return {
        "file_path": file_path,
        "language": structure.get("language", "javascript"),
        "structure": structure,
    }


def make_function(
    name: str,
    qualified_name: str,
    *,
    nested_functions: list | None = None,
    local_classes: list | None = None,
    is_async: bool = False,
    start_line: int = 1,
) -> dict:
    return {
        "name": name,
        "qualified_name": qualified_name,
        "is_async": is_async,
        "start_line": start_line,
        "end_line": start_line + 2,
        "start_byte": 0,
        "end_byte": 30,
        "nested_functions": nested_functions or [],
        "local_classes": local_classes or [],
        "metadata": {},
    }


def make_class(
    name: str,
    qualified_name: str,
    *,
    methods: list | None = None,
    nested_classes: list | None = None,
    start_line: int = 1,
) -> dict:
    return {
        "name": name,
        "qualified_name": qualified_name,
        "start_line": start_line,
        "end_line": start_line + 10,
        "start_byte": 0,
        "end_byte": 100,
        "methods": methods or [],
        "nested_classes": nested_classes or [],
        "metadata": {},
    }


def make_structure(
    *,
    functions: list | None = None,
    classes: list | None = None,
    exports: list | None = None,
) -> dict:
    return {
        "language": "javascript",
        "functions": functions or [],
        "classes": classes or [],
        "exports": exports or [],
    }


def build_index(*files: dict):
    file_index = build_file_index(list(files))
    return build_symbol_index(file_index)


def test_indexes_top_level_functions_and_classes():
    structure = make_structure(
        functions=[
            make_function("login", "login"),
        ],
        classes=[
            make_class("AuthService", "AuthService"),
        ],
    )

    index = build_index(make_file("src/auth.js", structure))

    assert index.total_symbols == 2

    login = index.find_by_name("login")[0]
    auth_service = index.find_by_name("AuthService")[0]

    assert login.kind == "function"
    assert login.is_top_level is True
    assert login.file_path == "src/auth.js"

    assert auth_service.kind == "class"
    assert auth_service.is_top_level is True


def test_indexes_nested_functions():
    nested = make_function(
        "validate",
        "login.validate",
        start_line=5,
    )
    parent = make_function(
        "login",
        "login",
        nested_functions=[nested],
    )

    index = build_index(
        make_file("src/auth.js", make_structure(functions=[parent]))
    )

    assert index.total_symbols == 2

    validate = index.find_by_qualified_name("login.validate")[0]

    assert validate.name == "validate"
    assert validate.parent_qualified_name == "login"
    assert validate.is_top_level is False


def test_indexes_local_classes_and_their_methods():
    local_method = make_function(
        "run",
        "create_service.Service.run",
    )
    local_class = make_class(
        "Service",
        "create_service.Service",
        methods=[local_method],
    )
    parent = make_function(
        "create_service",
        "create_service",
        local_classes=[local_class],
    )

    index = build_index(
        make_file("src/service.js", make_structure(functions=[parent]))
    )

    service = index.find_by_qualified_name(
        "create_service.Service"
    )[0]
    run = index.find_by_qualified_name(
        "create_service.Service.run"
    )[0]

    assert service.kind == "class"
    assert service.parent_qualified_name == "create_service"

    assert run.kind == "function"
    assert run.parent_qualified_name == "create_service.Service"


def test_indexes_class_methods_and_nested_classes():
    method = make_function(
        "save",
        "User.save",
        is_async=True,
    )
    nested_method = make_function(
        "connect",
        "User.Database.connect",
    )
    nested_class = make_class(
        "Database",
        "User.Database",
        methods=[nested_method],
    )
    user_class = make_class(
        "User",
        "User",
        methods=[method],
        nested_classes=[nested_class],
    )

    index = build_index(
        make_file("src/user.js", make_structure(classes=[user_class]))
    )

    save = index.find_by_qualified_name("User.save")[0]
    database = index.find_by_qualified_name("User.Database")[0]
    connect = index.find_by_qualified_name(
        "User.Database.connect"
    )[0]

    assert save.is_async is True
    assert save.parent_qualified_name == "User"

    assert database.kind == "class"
    assert database.parent_qualified_name == "User"

    assert connect.parent_qualified_name == "User.Database"


def test_same_symbol_name_in_different_files_is_preserved():
    first = make_structure(
        functions=[make_function("get_user", "get_user")]
    )
    second = make_structure(
        functions=[make_function("get_user", "get_user")]
    )

    index = build_index(
        make_file("backend/users.py", first),
        make_file("backend/admin.py", second),
    )

    matches = index.find_by_name("get_user")

    assert len(matches) == 2
    assert {item.file_path for item in matches} == {
        "backend/users.py",
        "backend/admin.py",
    }


def test_indexes_export_alias():
    structure = make_structure(
        functions=[make_function("send_email", "send_email")],
        exports=[
            {
                "name": "send_email",
                "alias": "sendNotification",
                "kind": "function",
                "is_default": False,
                "is_reexport": False,
                "is_type_only": False,
                "start_line": 1,
                "end_line": 1,
                "metadata": {},
            }
        ],
    )

    index = build_index(make_file("src/email.js", structure))

    exports = index.find_exports("sendNotification")

    assert len(exports) == 1
    assert exports[0].local_name == "send_email"
    assert exports[0].file_path == "src/email.js"


def test_indexes_default_export():
    structure = make_structure(
        functions=[make_function("AuthService", "AuthService")],
        exports=[
            {
                "name": "AuthService",
                "alias": None,
                "kind": "class",
                "is_default": True,
                "is_reexport": False,
                "is_type_only": False,
                "metadata": {},
            }
        ],
    )

    index = build_index(make_file("src/auth.js", structure))

    exports = index.find_exports("default")

    assert len(exports) == 1
    assert exports[0].local_name == "AuthService"
    assert exports[0].is_default is True


def test_preserves_type_only_export_metadata():
    structure = make_structure(
        exports=[
            {
                "name": "User",
                "alias": None,
                "kind": "type",
                "is_default": False,
                "is_reexport": False,
                "is_type_only": True,
                "module": None,
                "metadata": {},
            }
        ]
    )

    index = build_index(make_file("src/types.ts", structure))

    export = index.find_exports("User")[0]

    assert export.is_type_only is True
    assert export.kind == "type"


def test_file_lookup_returns_only_symbols_from_that_file():
    first = make_structure(
        functions=[make_function("login", "login")]
    )
    second = make_structure(
        functions=[make_function("logout", "logout")]
    )

    index = build_index(
        make_file("src/auth.js", first),
        make_file("src/session.js", second),
    )

    symbols = index.find_in_file("src/auth.js")

    assert len(symbols) == 1
    assert symbols[0].name == "login"


def test_preserves_source_location():
    function = make_function("login", "login", start_line=12)

    index = build_index(
        make_file(
            "src/auth.js",
            make_structure(functions=[function]),
        )
    )

    symbol = index.find_by_name("login")[0]

    assert symbol.start_line == 12
    assert symbol.end_line == 14
    assert symbol.location == {
        "start_line": 12,
        "end_line": 14,
        "start_byte": 0,
        "end_byte": 30,
    }


def test_missing_symbol_returns_empty_list():
    index = build_index(
        make_file("src/empty.js", make_structure())
    )

    assert index.find_by_name("missing") == []
    assert index.find_by_qualified_name("missing") == []
    assert index.find_exports("missing") == []


def test_reexport_metadata_is_preserved():
    structure = make_structure(
        exports=[
            {
                "name": "createUser",
                "alias": "createAccount",
                "kind": "function",
                "is_default": False,
                "is_reexport": True,
                "is_type_only": False,
                "module": "./users",
                "metadata": {},
            }
        ]
    )

    index = build_index(make_file("src/index.js", structure))

    export = index.find_exports("createAccount")[0]

    assert export.is_reexport is True
    assert export.module == "./users"
