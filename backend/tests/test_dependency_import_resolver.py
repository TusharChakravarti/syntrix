
from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import resolve_imports


def make_function(name: str, qualified_name: str | None = None) -> dict:
    return {
        "name": name,
        "qualified_name": qualified_name or name,
        "is_async": False,
        "start_line": 1,
        "end_line": 3,
        "start_byte": 0,
        "end_byte": 30,
        "nested_functions": [],
        "local_classes": [],
        "metadata": {},
    }


def make_structure(
    *,
    functions: list | None = None,
    imports: list | None = None,
    exports: list | None = None,
    language: str = "javascript",
) -> dict:
    return {
        "language": language,
        "functions": functions or [],
        "classes": [],
        "imports": imports or [],
        "exports": exports or [],
    }
def make_export(
    name: str,
    alias: str | None = None,
    *,
    is_reexport: bool = False,
    module: str | None = None,
) -> dict:
    return {
        "name": name,
        "alias": alias,
        "kind": "function",
        "is_default": False,
        "is_reexport": is_reexport,
        "is_type_only": False,
        "module": module,
        "metadata": {},
    }

def test_direct_import_preserves_module_file_and_target_file():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./email.js",
                    "imports": [{"name": "sendEmail", "alias": None}],
                }
            ]
        ),
    )



    provider = make_file(
        "src/email.js",
        make_structure(
            functions=[make_function("sendEmail")],
            exports=[make_export("sendEmail")],
        ),
    )

    result = resolve(importer, provider)
    resolution = result.resolutions[0]

    assert resolution.status == "resolved"
    assert resolution.module_file == "src/email.js"
    assert resolution.target_file == "src/email.js"

    # Direct imports must not be duplicated in the target index.
    assert result.find_to_file("src/email.js").count(resolution) == 1

def make_file(file_path: str, structure: dict) -> dict:
    return {
        "file_path": file_path,
        "language": structure["language"],
        "structure": structure,
    }


def build_indexes(*files: dict):
    file_index = build_file_index(list(files))
    symbol_index = build_symbol_index(file_index)
    return file_index, symbol_index


def resolve(*files: dict):
    file_index, symbol_index = build_indexes(*files)
    return resolve_imports(file_index, symbol_index)


def test_resolves_named_import():
    importer = make_file(
        "src/auth.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./email.js",
                    "imports": [{"name": "sendEmail", "alias": None}],
                    "start_line": 1,
                    "end_line": 1,
                }
            ]
        ),
    )

    provider = make_file(
        "src/email.js",
        make_structure(
            functions=[make_function("sendEmail")],
            exports=[make_export("sendEmail")],
        ),
    )

    result = resolve(importer, provider)

    assert result.total_imports == 1
    assert result.resolved_count == 1

    resolution = result.resolutions[0]

    assert resolution.source_file == "src/auth.js"
    assert resolution.target_file == "src/email.js"
    assert resolution.imported_name == "sendEmail"
    assert resolution.target_symbol.name == "sendEmail"


def test_resolves_import_alias():
    importer = make_file(
        "src/auth.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./email.js",
                    "imports": [
                        {"name": "sendEmail", "alias": "notify"}
                    ],
                }
            ]
        ),
    )

    provider = make_file(
        "src/email.js",
        make_structure(
            functions=[make_function("sendEmail")],
            exports=[make_export("sendEmail")],
        ),
    )

    result = resolve(importer, provider)
    resolution = result.resolutions[0]

    assert resolution.status == "resolved"
    assert resolution.imported_name == "sendEmail"
    assert resolution.local_name == "notify"


def test_resolves_default_import():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "default",
                    "module": "./service.js",
                    "imports": [{"name": "default", "alias": "Service"}],
                }
            ]
        ),
    )

    provider = make_file(
        "src/service.js",
        make_structure(
            functions=[make_function("Service")],
            exports=[
                {
                    "name": "Service",
                    "alias": None,
                    "kind": "function",
                    "is_default": True,
                    "is_reexport": False,
                    "is_type_only": False,
                    "metadata": {},
                }
            ],
        ),
    )

    result = resolve(importer, provider)

    assert result.resolved_count == 1
    assert result.resolutions[0].imported_name == "default"
    assert result.resolutions[0].target_symbol.name == "Service"


def test_resolves_extensionless_import():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./utils",
                    "imports": [{"name": "format", "alias": None}],
                }
            ]
        ),
    )

    provider = make_file(
        "src/utils.ts",
        make_structure(
            language="typescript",
            functions=[make_function("format")],
            exports=[make_export("format")],
        ),
    )

    result = resolve(importer, provider)

    assert result.resolved_count == 1
    assert result.resolutions[0].target_file == "src/utils.ts"


def test_resolves_index_file_import():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./services",
                    "imports": [{"name": "createUser", "alias": None}],
                }
            ]
        ),
    )

    provider = make_file(
        "src/services/index.js",
        make_structure(
            functions=[make_function("createUser")],
            exports=[make_export("createUser")],
        ),
    )

    result = resolve(importer, provider)

    assert result.resolved_count == 1
    assert result.resolutions[0].target_file == "src/services/index.js"


def test_unresolved_when_module_file_does_not_exist():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./missing.js",
                    "imports": [{"name": "run", "alias": None}],
                }
            ]
        ),
    )

    result = resolve(importer)

    assert result.unresolved_count == 1
    assert result.resolutions[0].reason == "module_file_not_found"


def test_unresolved_when_export_does_not_exist():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./utils.js",
                    "imports": [{"name": "missing", "alias": None}],
                }
            ]
        ),
    )

    provider = make_file(
        "src/utils.js",
        make_structure(
            functions=[make_function("existing")],
            exports=[make_export("existing")],
        ),
    )

    result = resolve(importer, provider)

    assert result.unresolved_count == 1
    assert result.resolutions[0].reason == "export_not_found"


def test_external_package_is_not_treated_as_repository_file():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "express",
                    "imports": [{"name": "Router", "alias": None}],
                }
            ]
        ),
    )

    result = resolve(importer)

    assert result.external_count == 1
    assert result.resolutions[0].target_file is None


def test_resolves_namespace_import_as_file_dependency():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "namespace",
                    "module": "./utils.js",
                    "imports": [{"name": "*", "alias": "utils"}],
                }
            ]
        ),
    )

    provider = make_file(
        "src/utils.js",
        make_structure(
            functions=[make_function("format")],
            exports=[make_export("format")],
        ),
    )

    result = resolve(importer, provider)
    resolution = result.resolutions[0]

    assert resolution.status == "resolved"
    assert resolution.target_file == "src/utils.js"
    assert resolution.is_namespace_import is True
    assert resolution.target_symbol is None


def test_resolves_side_effect_import():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "side_effect",
                    "module": "./setup.js",
                    "imports": [],
                }
            ]
        ),
    )

    provider = make_file(
        "src/setup.js",
        make_structure(),
    )

    result = resolve(importer, provider)
    resolution = result.resolutions[0]

    assert resolution.status == "resolved"
    assert resolution.target_file == "src/setup.js"
    assert resolution.is_side_effect_import is True
    


def test_preserves_type_only_import():
    importer = make_file(
        "src/app.ts",
        make_structure(
            language="typescript",
            imports=[
                {
                    "type": "named",
                    "module": "./types.ts",
                    "is_type_only": True,
                    "imports": [{"name": "User", "alias": None}],
                }
            ],
        ),
    )

    provider = make_file(
        "src/types.ts",
        make_structure(
            language="typescript",
            exports=[
                {
                    "name": "User",
                    "alias": None,
                    "kind": "type",
                    "is_default": False,
                    "is_reexport": False,
                    "is_type_only": True,
                    "metadata": {},
                }
            ],
        ),
    )

    result = resolve(importer, provider)
    resolution = result.resolutions[0]

    assert resolution.status == "resolved"
    assert resolution.is_type_only is True

def test_unresolved_reexport_still_preserves_module_file():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./index.js",
                    "imports": [
                        {"name": "createUser", "alias": None}
                    ],
                }
            ]
        ),
    )

    barrel = make_file(
        "src/index.js",
        make_structure(
            exports=[
                make_export(
                    "createUser",
                    is_reexport=True,
                    module="./users.js",
                )
            ]
        ),
    )

    result = resolve(importer, barrel)
    resolution = result.resolutions[0]

    assert resolution.status == "unresolved"
    assert resolution.reason == "module_file_not_found"

    assert resolution.module_file == "src/index.js"

    # The barrel remains discoverable even though its provider is missing.
    assert resolution in result.find_to_file("src/index.js")



def test_finds_imports_by_source_and_target_file():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./utils.js",
                    "imports": [{"name": "format", "alias": None}],
                }
            ]
        ),
    )

    provider = make_file(
        "src/utils.js",
        make_structure(
            functions=[make_function("format")],
            exports=[make_export("format")],
        ),
    )

    file_index, symbol_index = build_indexes(importer, provider)
    result = resolve_imports(file_index, symbol_index)

    assert len(result.find_from_file("src/app.js")) == 1
    assert len(result.find_to_file("src/utils.js")) == 1

def test_resolves_python_files():
    files = [
        make_file(
            "src/main.py",
            make_structure(
                language="python",
                imports=[
                    {
                        "type": "from",
                        "module": "src.utils",
                        "imports": [{"name": "run", "alias": None}],
                    }
                ],
            ),
        ),
        make_file(
            "src/utils.py",
            make_structure(language="python"),
        ),
    ]

    result = resolve(*files)

    assert result.total_imports == 1
    assert result.resolutions[0].source_file == "src/main.py"
    assert result.resolutions[0].status == "resolved"
    assert result.resolutions[0].target_file == "src/utils.py"



def test_ambiguous_extensionless_module_is_reported():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./utils",
                    "imports": [{"name": "format", "alias": None}],
                }
            ]
        ),
    )

    js_provider = make_file(
        "src/utils.js",
        make_structure(
            functions=[make_function("format")],
            exports=[make_export("format")],
        ),
    )

    ts_provider = make_file(
        "src/utils.ts",
        make_structure(
            language="typescript",
            functions=[make_function("format")],
            exports=[make_export("format")],
        ),
    )

    result = resolve(importer, js_provider, ts_provider)

    assert result.ambiguous_count == 1
    assert result.resolutions[0].reason == "multiple_module_file_matches"


def test_resolves_imports_from_full_repository_relative_paths():
    importer = make_file(
        "backend/src/controllers/auth.controller.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "../lib/email.js",
                    "imports": [{"name": "sendEmail", "alias": None}],
                }
            ]
        ),
    )

    provider = make_file(
        "backend/src/lib/email.js",
        make_structure(
            functions=[make_function("sendEmail")],
            exports=[make_export("sendEmail")],
        ),
    )

    result = resolve(importer, provider)

    assert result.resolved_count == 1
    assert result.resolutions[0].target_file == (
        "backend/src/lib/email.js"
    )



def test_import_through_barrel_preserves_both_file_paths():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./models/index.js",
                    "imports": [
                        {"name": "User", "alias": None}
                    ],
                }
            ]
        ),
    )

    barrel = make_file(
        "src/models/index.js",
        make_structure(
            exports=[
                make_export(
                    "User",
                    is_reexport=True,
                    module="./user.js",
                )
            ]
        ),
    )

    provider = make_file(
        "src/models/user.js",
        make_structure(
            functions=[make_function("User")],
            exports=[make_export("User")],
        ),
    )

    result = resolve(importer, barrel, provider)
    resolution = result.resolutions[0]

    assert resolution.status == "resolved"

    # Directly imported file.
    assert resolution.module_file == "src/models/index.js"

    # Final declaration file.
    assert resolution.target_file == "src/models/user.js"

    assert resolution.target_symbol is not None
    assert resolution.target_symbol.name == "User"

    # Both files must be discoverable through the target index.
    assert resolution in result.find_to_file("src/models/index.js")
    assert resolution in result.find_to_file("src/models/user.js")




def test_explicit_js_import_prefers_typescript_substitution():
    importer = make_file(
        "src/app.ts",
        make_structure(
            language="typescript",
            imports=[
                {
                    "type": "named",
                    "module": "./utils.js",
                    "imports": [{"name": "format", "alias": None}],
                }
            ],
        ),
    )

    js_provider = make_file(
        "src/utils.js",
        make_structure(
            functions=[make_function("format")],
            exports=[make_export("format")],
        ),
    )

    ts_provider = make_file(
        "src/utils.ts",
        make_structure(
            language="typescript",
            functions=[make_function("format")],
            exports=[make_export("format")],
        ),
    )

    result = resolve(importer, js_provider, ts_provider)
    resolution = result.resolutions[0]

    assert resolution.status == "resolved"
    assert resolution.module_file == "src/utils.ts"


def test_explicit_js_import_resolves_to_js_when_ts_is_missing():
    importer = make_file(
        "src/app.js",
        make_structure(
            imports=[
                {
                    "type": "named",
                    "module": "./utils.js",
                    "imports": [{"name": "format", "alias": None}],
                }
            ],
        ),
    )

    js_provider = make_file(
        "src/utils.js",
        make_structure(
            functions=[make_function("format")],
            exports=[make_export("format")],
        ),
    )

    result = resolve(importer, js_provider)
    resolution = result.resolutions[0]

    assert resolution.status == "resolved"
    assert resolution.module_file == "src/utils.js"
