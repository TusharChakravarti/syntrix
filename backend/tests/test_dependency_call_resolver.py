
from types import SimpleNamespace

from app.services.dependency_resolver.call_resolver import resolve_calls


def make_symbol(
    name,
    file_path,
    kind="function",
    qualified_name=None,
    parent_qualified_name=None,
):
    return SimpleNamespace(
        name=name,
        file_path=file_path,
        kind=kind,
        qualified_name=qualified_name or name,
        parent_qualified_name=parent_qualified_name,
    )


def make_file(file_path, calls):
    return SimpleNamespace(
        file_path=file_path,
        structure={"function_calls": calls},
    )


def make_call(function, caller="registerUser", **kwargs):
    return {
        "function": function,
        "caller": caller,
        **kwargs,
    }


def resolve(files, symbols, imports=None):
    file_index = SimpleNamespace(
        files_by_path={
            item.file_path: item for item in files
        }
    )
    symbol_index = SimpleNamespace(symbols=symbols)
    import_index = SimpleNamespace(resolutions=imports or [])

    return resolve_calls(file_index, symbol_index, import_index)



def make_import(
    source_file,
    local_name,
    target_file,
    target_symbol,
    **kwargs,
):
    return SimpleNamespace(
        source_file=source_file,
        local_name=local_name,
        target_file=target_file,
        module_file=kwargs.pop("module_file", target_file),
        target_symbol=target_symbol,
        target_export=kwargs.pop("target_export", None),
        status=kwargs.pop("status", "resolved"),
        **kwargs,
    )



def test_resolves_same_file_function_call():
    symbols = [
        make_symbol("registerUser", "auth.js"),
        make_symbol("validateUser", "auth.js"),
    ]

    result = resolve(
        [make_file("auth.js", [make_call("validateUser")])],
        symbols,
    )

    assert result.resolved_count == 1
    assert result.resolutions[0].target_file == "auth.js"
    assert result.resolutions[0].target_symbol.name == "validateUser"


def test_resolves_imported_function_call():
    target = make_symbol("sendEmail", "email.js")

    result = resolve(
        [make_file("auth.js", [make_call("sendEmail")])],
        [
            make_symbol("registerUser", "auth.js"),
            target,
        ],
        [
            make_import("auth.js", "sendEmail", "email.js", target),
        ],
    )

    item = result.resolutions[0]

    assert item.status == "resolved"
    assert item.target_file == "email.js"
    assert item.target_symbol.name == "sendEmail"


def test_resolves_aliased_import_call():
    target = make_symbol("sendEmail", "email.js")

    result = resolve(
        [make_file("auth.js", [make_call("notify")])],
        [make_symbol("registerUser", "auth.js"), target],
        [
            make_import("auth.js", "notify", "email.js", target),
        ],
    )

    item = result.resolutions[0]

    assert item.status == "resolved"
    assert item.target_symbol.name == "sendEmail"
    assert item.target_file == "email.js"


def test_resolves_namespace_import_call():
    target = make_symbol("format", "utils.js")

    result = resolve(
        [
            make_file(
                "app.js",
                [
                    make_call(
                        "format",
                        object="utils",
                        caller="renderPage",
                    )
                ],
            )
        ],
        [make_symbol("renderPage", "app.js"), target],
        [
            make_import(
                "app.js",
                "utils",
                "utils.js",
                None,
                is_namespace=True,
                imported_name="*",
            )
        ],
    )

    item = result.resolutions[0]

    assert item.status == "resolved"
    assert item.target_file == "utils.js"
    assert item.target_symbol.name == "format"


def test_external_imported_function_is_external():
    external_import = SimpleNamespace(
        source_file="auth.js",
        local_name="hash",
        target_file=None,
        module_file=None,
        target_symbol=None,
        target_export=None,
        status="external",
    )

    result = resolve(
        [make_file("auth.js", [make_call("hash")])],
        [make_symbol("registerUser", "auth.js")],
        [external_import],
    )

    assert result.external_count == 1
    assert result.resolutions[0].reason == "external_import"


def test_unknown_method_receiver_remains_unresolved():
    result = resolve(
        [
            make_file(
                "auth.js",
                [make_call("save", object="user")],
            )
        ],
        [make_symbol("registerUser", "auth.js")],
    )

    item = result.resolutions[0]

    assert item.status == "unresolved"
    assert item.reason == "unknown_method_receiver"


def test_unresolved_direct_call_has_reason():
    result = resolve(
        [make_file("auth.js", [make_call("missingFunction")])],
        [make_symbol("registerUser", "auth.js")],
    )

    item = result.resolutions[0]

    assert item.status == "unresolved"
    assert item.reason == "function_definition_not_found"


def test_indexes_resolutions_by_source_and_target():
    target = make_symbol("sendEmail", "email.js")

    result = resolve(
        [make_file("auth.js", [make_call("sendEmail")])],
        [make_symbol("registerUser", "auth.js"), target],
        [
            make_import("auth.js", "sendEmail", "email.js", target),
        ],
    )

    assert len(result.find_from_file("auth.js")) == 1
    assert len(result.find_to_file("email.js")) == 1



def test_imported_default_object_without_indexed_declaration():
    """A default-exported model variable is not necessarily an indexed class."""
    target_export = SimpleNamespace(
        local_name="User",
        exported_name="default",
    )

    imported = make_import(
        "auth.js",
        "User",
        "models/User.js",
        None,
        imported_name="default",
        target_export=target_export,
    )

    result = resolve(
        [
            make_file(
                "auth.js",
                [make_call("findOne", object="User")],
            )
        ],
        [make_symbol("registerUser", "auth.js")],
        [imported],
    )

    item = result.resolutions[0]

    assert item.status == "unresolved"
    assert item.target_file == "models/User.js"
    assert item.reason == "imported_receiver_declaration_not_indexed"


def test_imported_named_variable_without_indexed_declaration():
    """An imported variable without an indexed declaration must not be fabricated."""
    target_export = SimpleNamespace(
        local_name="useThemeStore",
        exported_name="useThemeStore",
    )

    imported = make_import(
        "ThemeSelector.jsx",
        "useThemeStore",
        "store/useThemeStore.js",
        None,
        imported_name="useThemeStore",
        target_export=target_export,
    )

    result = resolve(
        [
            make_file(
                "ThemeSelector.jsx",
                [make_call("useThemeStore", caller="ThemeSelector")],
            )
        ],
        [make_symbol("ThemeSelector", "ThemeSelector.jsx")],
        [imported],
    )

    item = result.resolutions[0]

    assert item.status == "unresolved"
    assert item.target_file == "store/useThemeStore.js"
    assert item.reason == "import_declaration_not_indexed"


def test_resolves_method_on_imported_class():
    """An imported class with an indexed method should resolve correctly."""
    target_export = SimpleNamespace(
        local_name="UserService",
        exported_name="UserService",
    )

    imported = make_import(
        "auth.js",
        "UserService",
        "services/UserService.js",
        None,
        imported_name="UserService",
        target_export=target_export,
    )

    user_service = make_symbol(
        "UserService",
        "services/UserService.js",
        kind="class",
        qualified_name="UserService",
    )

    find_user = make_symbol(
        "findUser",
        "services/UserService.js",
        kind="method",
        qualified_name="UserService.findUser",
        parent_qualified_name="UserService",
    )

    result = resolve(
        [
            make_file(
                "auth.js",
                [make_call("findUser", object="UserService")],
            )
        ],
        [
            make_symbol("registerUser", "auth.js"),
            user_service,
            find_user,
        ],
        [imported],
    )

    item = result.resolutions[0]

    assert item.status == "resolved"
    assert item.target_file == "services/UserService.js"
    assert item.target_symbol.name == "findUser"


def test_builtin_date_method_is_external():
    result = resolve(
        [
            make_file(
                "auth.js",
                [make_call("now", object="Date")],
            )
        ],
        [make_symbol("registerUser", "auth.js")],
    )

    item = result.resolutions[0]

    assert item.status == "external"
    assert item.reason == "builtin_method_call"


def test_builtin_parse_int_is_external():
    result = resolve(
        [
            make_file(
                "auth.js",
                [make_call("parseInt")],
            )
        ],
        [make_symbol("registerUser", "auth.js")],
    )

    item = result.resolutions[0]

    assert item.status == "external"
    assert item.reason == "builtin_function_call"


def test_unknown_response_object_method_remains_unresolved():
    """Do not assume the type or implementation of an unknown receiver."""
    result = resolve(
        [
            make_file(
                "auth.js",
                [make_call("cookie", object="res")],
            )
        ],
        [make_symbol("registerUser", "auth.js")],
    )

    item = result.resolutions[0]

    assert item.status == "unresolved"
    assert item.reason == "unknown_method_receiver"
