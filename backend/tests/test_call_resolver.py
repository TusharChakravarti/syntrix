from app.services.dependency_resolver.file_index import build_file_index
from app.services.dependency_resolver.symbol_index import build_symbol_index
from app.services.dependency_resolver.import_resolver import resolve_imports
from app.services.dependency_resolver.call_resolver import resolve_calls


def make_function(
    name,
    *,
    qualified_name=None,
    parent=None,
    parameters=None,
    local_variables=None,
    metadata=None,
    start_line=1,
    end_line=10,
):
    return {
        "name": name,
        "qualified_name": qualified_name or name,
        "type": "method" if parent else "function",
        "parameters": parameters or [],
        "local_variables": local_variables or [],
        "start_line": start_line,
        "end_line": end_line,
        "start_byte": 0,
        "end_byte": 100,
        "metadata": metadata or {},
        **({"parent_qualified_name": parent} if parent else {}),
    }


def make_class(
    name,
    *,
    qualified_name=None,
    methods=None,
    fields=None,
    bases=None,
):
    return {
        "name": name,
        "qualified_name": qualified_name or name,
        "bases": bases or [],
        "fields": fields or [],
        "methods": methods or [],
        "nested_classes": [],
        "start_line": 1,
        "end_line": 100,
        "start_byte": 0,
        "end_byte": 1000,
        "metadata": {"language": "java"},
    }


def make_call(
    function,
    *,
    object=None,
    call_type="direct",
    caller=None,
    expression=None,
    line=5,
):
    return {
        "function": function,
        "object": object,
        "call_type": call_type,
        "caller": caller,
        "expression": expression or function,
        "line": line,
        "start_byte": line * 10,
        "end_byte": line * 10 + 5,
    }


def make_file(
    file_path,
    language="python",
    functions=None,
    classes=None,
    imports=None,
    calls=None,
    package=None,
):
    structure = {
        "file_path": file_path,
        "language": language,
        "has_syntax_errors": False,
        "syntax_errors": [],
        "functions": functions or [],
        "classes": classes or [],
        "imports": imports or [],
        "function_calls": calls or [],
        "metadata": {},
    }

    if package:
        structure["metadata"]["package"] = package

    return {
        "file_path": file_path,
        "language": language,
        "structure": structure,
    }


def resolve_repository(files):
    file_index = build_file_index(files)
    symbol_index = build_symbol_index(file_index)
    import_index = resolve_imports(file_index, symbol_index)
    call_index = resolve_calls(file_index, symbol_index, import_index)
    return file_index, symbol_index, import_index, call_index


def find_call(call_index, source_file, function_name, line=None):
    matches = [
        item for item in call_index.find_from_file(source_file)
        if item.function_name == function_name
        and (line is None or item.line == line)
    ]
    assert len(matches) == 1
    return matches[0]


# ---------------------------------------------------------------------------
# Existing Python call-resolution coverage
# ---------------------------------------------------------------------------

def test_resolves_same_file_function_call():
    source = "app/main.py"
    files = [
        make_file(
            source,
            language="python",
            functions=[
                make_function("helper"),
                make_function("main"),
            ],
            calls=[
                make_call("helper", caller="main"),
            ],
        )
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "helper")

    assert result.status == "resolved"
    assert result.target_file == source
    assert result.target_symbol.name == "helper"


def test_resolves_imported_function_call():
    source = "app/main.py"
    target = "app/utils.py"

    files = [
        make_file(
            source,
            language="python",
            imports=[{
                "type": "from",
                "module": "app.utils",
                "name": None,
                "alias": None,
                "imports": [{"name": "helper", "alias": None}],
                "is_relative": False,
            }],
            functions=[make_function("main")],
            calls=[make_call("helper", caller="main")],
        ),
        make_file(
            target,
            language="python",
            functions=[make_function("helper")],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "helper")

    assert result.status == "resolved"
    assert result.target_file == target


def test_resolves_aliased_imported_function_call():
    source = "app/main.py"
    target = "app/utils.py"

    files = [
        make_file(
            source,
            language="python",
            imports=[{
                "type": "from",
                "module": "app.utils",
                "name": None,
                "alias": None,
                "imports": [{
                    "name": "helper",
                    "alias": "run_helper",
                }],
                "is_relative": False,
            }],
            functions=[make_function("main")],
            calls=[make_call("run_helper", caller="main")],
        ),
        make_file(
            target,
            language="python",
            functions=[make_function("helper")],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "run_helper")

    assert result.status == "resolved"
    assert result.target_file == target


def test_resolves_python_namespace_import_call():
    source = "app/main.py"
    target = "app/utils.py"

    files = [
        make_file(
            source,
            language="python",
            imports=[{
                "type": "import",
                "name": "app.utils",
                "alias": None,
                "is_relative": False,
            }],
            functions=[make_function("main")],
            calls=[
                make_call(
                    "helper",
                    object="app.utils",
                    caller="main",
                ),
            ],
        ),
        make_file(
            target,
            language="python",
            functions=[make_function("helper")],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "helper")

    assert result.status == "resolved"
    assert result.target_file == target


def test_resolves_python_builtin_as_external():
    source = "app/main.py"

    files = [
        make_file(
            source,
            language="python",
            functions=[make_function("main")],
            calls=[make_call("print", caller="main")],
        )
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "print")

    assert result.status == "external"


def test_unknown_python_method_receiver_stays_unresolved():
    source = "app/main.py"

    files = [
        make_file(
            source,
            language="python",
            functions=[make_function("main")],
            calls=[
                make_call(
                    "save",
                    object="unknown_object",
                    caller="main",
                ),
            ],
        )
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "save")

    assert result.status == "unresolved"
    assert result.reason == "unknown_method_receiver"


def test_missing_python_function_stays_unresolved():
    source = "app/main.py"

    files = [
        make_file(
            source,
            language="python",
            functions=[make_function("main")],
            calls=[make_call("missing", caller="main")],
        )
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "missing")

    assert result.status == "unresolved"
    assert result.reason == "function_definition_not_found"


def test_call_resolution_index_tracks_source_and_target():
    source = "app/main.py"
    target = "app/utils.py"

    files = [
        make_file(
            source,
            language="python",
            imports=[{
                "type": "from",
                "module": "app.utils",
                "name": None,
                "alias": None,
                "imports": [{"name": "helper", "alias": None}],
                "is_relative": False,
            }],
            functions=[make_function("main")],
            calls=[make_call("helper", caller="main")],
        ),
        make_file(
            target,
            language="python",
            functions=[make_function("helper")],
        ),
    ]

    _, _, _, calls = resolve_repository(files)

    assert calls.total_calls == 1
    assert calls.resolved_count == 1
    assert len(calls.find_from_file(source)) == 1
    assert len(calls.find_to_file(target)) == 1


# ---------------------------------------------------------------------------
# Java typed receiver coverage
# ---------------------------------------------------------------------------

def java_import(module, name):
    return {
        "type": "import",
        "module": module,
        "name": name,
        "alias": None,
        "imports": [{"name": name, "alias": None, "kind": "named"}],
        "is_relative": False,
        "is_type_only": False,
        "metadata": {
            "language": "java",
            "is_static": False,
            "is_wildcard": False,
        },
    }


def test_resolves_java_method_on_typed_parameter():
    source = "src/main/java/example/Controller.java"
    target = "src/main/java/example/Owner.java"

    owner_method = make_function(
        "getName",
        qualified_name="example.Owner.getName",
        parent="example.Owner",
        metadata={"language": "java", "return_type": "String"},
    )

    owner_class = make_class(
        "Owner",
        qualified_name="example.Owner",
        methods=[owner_method],
    )

    controller_method = make_function(
        "show",
        qualified_name="example.Controller.show",
        parent="example.Controller",
        parameters=[{
            "name": "owner",
            "kind": "positional",
            "annotation": "Owner",
            "required": True,
        }],
    )

    controller_class = make_class(
        "Controller",
        qualified_name="example.Controller",
        methods=[controller_method],
    )

    files = [
        make_file(
            source,
            language="java",
            package="example",
            imports=[java_import("example", "Owner")],
            classes=[controller_class],
            calls=[
                make_call(
                    "getName",
                    object="owner",
                    call_type="method",
                    caller="example.Controller.show",
                )
            ],
        ),
        make_file(
            target,
            language="java",
            package="example",
            classes=[owner_class],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "getName")

    assert result.status == "resolved"
    assert result.target_file == target
    assert result.target_symbol.name == "getName"


def test_resolves_java_method_on_local_variable():
    source = "src/main/java/example/OwnerService.java"
    target = "src/main/java/example/Owner.java"

    owner_class = make_class(
        "Owner",
        qualified_name="example.Owner",
        methods=[
            make_function(
                "addVisit",
                qualified_name="example.Owner.addVisit",
                parent="example.Owner",
                metadata={"language": "java"},
            )
        ],
    )

    service_method = make_function(
        "process",
        qualified_name="example.OwnerService.process",
        parent="example.OwnerService",
        local_variables=[{
            "name": "pet",
            "type": "Owner",
            "initializer": "new Owner()",
            "scope": "method",
        }],
    )

    service_class = make_class(
        "OwnerService",
        qualified_name="example.OwnerService",
        methods=[service_method],
    )

    files = [
        make_file(
            source,
            language="java",
            package="example",
            imports=[java_import("example", "Owner")],
            classes=[service_class],
            calls=[
                make_call(
                    "addVisit",
                    object="pet",
                    call_type="method",
                    caller="example.OwnerService.process",
                )
            ],
        ),
        make_file(
            target,
            language="java",
            package="example",
            classes=[owner_class],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "addVisit")

    assert result.status == "resolved"
    assert result.target_file == target


def test_resolves_java_method_on_class_field():
    source = "src/main/java/example/OwnerController.java"
    target = "src/main/java/example/OwnerRepository.java"

    repository_class = make_class(
        "OwnerRepository",
        qualified_name="example.OwnerRepository",
        methods=[
            make_function(
                "findOwner",
                qualified_name="example.OwnerRepository.findOwner",
                parent="example.OwnerRepository",
                metadata={"language": "java"},
            )
        ],
    )

    controller_method = make_function(
        "show",
        qualified_name="example.OwnerController.show",
        parent="example.OwnerController",
    )

    controller_class = make_class(
        "OwnerController",
        qualified_name="example.OwnerController",
        fields=[{
            "name": "owners",
            "type": "OwnerRepository",
            "scope": "class",
        }],
        methods=[controller_method],
    )

    files = [
        make_file(
            source,
            language="java",
            package="example",
            imports=[java_import("example", "OwnerRepository")],
            classes=[controller_class],
            calls=[
                make_call(
                    "findOwner",
                    object="this.owners",
                    call_type="method",
                    caller="example.OwnerController.show",
                )
            ],
        ),
        make_file(
            target,
            language="java",
            package="example",
            classes=[repository_class],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "findOwner")

    assert result.status == "resolved"
    assert result.target_file == target


def test_resolves_java_inherited_method():
    source = "src/main/java/example/Owner.java"
    target = "src/main/java/example/Person.java"

    person_class = make_class(
        "Person",
        qualified_name="example.Person",
        methods=[
            make_function(
                "getName",
                qualified_name="example.Person.getName",
                parent="example.Person",
                metadata={"language": "java", "return_type": "String"},
            )
        ],
    )

    owner_class = make_class(
        "Owner",
        qualified_name="example.Owner",
        bases=["Person"],
        methods=[
            make_function(
                "display",
                qualified_name="example.Owner.display",
                parent="example.Owner",
            )
        ],
    )

    files = [
        make_file(
            source,
            language="java",
            package="example",
            imports=[java_import("example", "Person")],
            classes=[owner_class],
            calls=[
                make_call(
                    "getName",
                    object="this",
                    call_type="method",
                    caller="example.Owner.display",
                )
            ],
        ),
        make_file(
            target,
            language="java",
            package="example",
            classes=[person_class],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "getName")

    assert result.status == "resolved"
    assert result.target_file == target


def test_classifies_java_external_typed_parameter_as_external():
    source = "src/main/java/example/OwnerService.java"

    method = make_function(
        "process",
        qualified_name="example.OwnerService.process",
        parent="example.OwnerService",
        parameters=[{
            "name": "result",
            "kind": "positional",
            "annotation": "Optional",
            "required": True,
        }],
    )

    cls = make_class(
        "OwnerService",
        qualified_name="example.OwnerService",
        methods=[method],
    )

    files = [
        make_file(
            source,
            language="java",
            package="example",
            imports=[java_import("java.util", "Optional")],
            classes=[cls],
            calls=[
                make_call(
                    "orElseThrow",
                    object="result",
                    call_type="method",
                    caller="example.OwnerService.process",
                )
            ],
        )
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "orElseThrow")

    assert result.status == "external"


def test_unknown_java_receiver_stays_unresolved():
    source = "src/main/java/example/OwnerService.java"

    method = make_function(
        "process",
        qualified_name="example.OwnerService.process",
        parent="example.OwnerService",
    )

    cls = make_class(
        "OwnerService",
        qualified_name="example.OwnerService",
        methods=[method],
    )

    files = [
        make_file(
            source,
            language="java",
            package="example",
            classes=[cls],
            calls=[
                make_call(
                    "save",
                    object="unknownObject",
                    call_type="method",
                    caller="example.OwnerService.process",
                )
            ],
        )
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "save")

    assert result.status == "unresolved"

def test_resolves_java_same_package_bare_field_without_import():
    source = "src/main/java/example/OwnerController.java"
    target = "src/main/java/example/OwnerRepository.java"

    repo_class = make_class(
        "OwnerRepository",
        qualified_name="example.OwnerRepository",
        methods=[
            make_function(
                "findOwner",
                qualified_name="example.OwnerRepository.findOwner",
                parent="example.OwnerRepository",
                metadata={"language": "java"},
            )
        ],
    )
    controller_class = make_class(
        "OwnerController",
        qualified_name="example.OwnerController",
        fields=[{"name": "owners", "type": "OwnerRepository", "scope": "class"}],
        methods=[
            make_function(
                "show",
                qualified_name="example.OwnerController.show",
                parent="example.OwnerController",
            )
        ],
    )

    files = [
        make_file(
            source,
            language="java",
            package="example",
            classes=[controller_class],
            calls=[
                make_call(
                    "findOwner",
                    object="owners",
                    call_type="method",
                    caller="example.OwnerController.show",
                )
            ],
        ),
        make_file(target, language="java", package="example", classes=[repo_class]),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "findOwner")

    assert result.status == "resolved"
    assert result.target_file == target



# ---------------------------------------------------------------------------
# C++ call-resolution coverage
# ---------------------------------------------------------------------------

def cpp_include(header_name):
    return {
        "type": "include",
        "module": header_name,
        "is_relative": True,
        "metadata": {
            "language": "cpp",
            "raw_path": f'"{header_name}"',
        },
    }

def cpp_class(
    name,
    qualified_name=None,
    methods=None,
    bases=None,
    fields=None,
):
    qualified_name = qualified_name or name

    return {
        "name": name,
        "qualified_name": qualified_name,
        "bases": bases or [],
        "fields": fields or [],
        "methods": methods or [],
        "nested_classes": [],
        "start_line": 1,
        "end_line": 100,
        "start_byte": 0,
        "end_byte": 1000,
        "metadata": {"language": "cpp"},
    }



def cpp_function(name, qualified_name=None, parent=None, **kwargs):
    function = make_function(
        name,
        qualified_name=qualified_name,
        parent=parent,
        metadata={
            "language": "cpp",
            **kwargs.pop("metadata", {}),
        },
        **kwargs,
    )
    return function


def test_resolves_cpp_same_file_global_function():
    source = "src/main.cpp"

    files = [
        make_file(
            source,
            language="cpp",
            functions=[
                cpp_function("helper"),
                cpp_function("main"),
            ],
            calls=[
                make_call("helper", caller="main"),
            ],
        )
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "helper")

    assert result.status == "resolved"
    assert result.target_file == source
    assert result.target_symbol.name == "helper"


def test_resolves_cpp_namespace_qualified_function():
    source = "src/main.cpp"

    files = [
        make_file(
            source,
            language="cpp",
            functions=[
                cpp_function(
                    "execute",
                    qualified_name="internal::execute",
                ),
                cpp_function("main"),
            ],
            calls=[
                make_call(
                    "internal::execute",
                    call_type="qualified",
                    caller="main",
                    expression="internal::execute()",
                ),
            ],
        )
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "internal::execute")

    assert result.status == "resolved"
    assert result.target_file == source
    assert result.target_symbol.qualified_name == "internal::execute"


def test_resolves_cpp_function_from_included_header():
    source = "src/main.cpp"
    header = "src/database.h"

    files = [
        make_file(
            source,
            language="cpp",
            imports=[cpp_include("database.h")],
            functions=[cpp_function("main")],
            calls=[
                make_call("connect_database", caller="main"),
            ],
        ),
        make_file(
            header,
            language="cpp",
            functions=[
                cpp_function(
                    "connect_database",
                    metadata={
                        "is_declaration": True,
                        "is_definition": False,
                    },
                ),
            ],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "connect_database")

    assert result.status == "resolved"
    assert result.target_file == header
    assert result.target_symbol.name == "connect_database"


def test_resolves_cpp_constructor_from_included_header():
    source = "src/main.cpp"
    header = "src/connection.h"

    connection = cpp_class(
        "Connection",
        methods=[
            cpp_function(
                "Connection",
                qualified_name="Connection::Connection",
                parent="Connection",
                metadata={
                    "member_kind": "constructor",
                    "is_declaration": True,
                    "is_definition": False,
                },
            ),
        ],
    )

    files = [
        make_file(
            source,
            language="cpp",
            imports=[cpp_include("connection.h")],
            functions=[cpp_function("main")],
            calls=[
                make_call(
                    "Connection",
                    call_type="constructor",
                    caller="main",
                    expression="Connection()",
                ),
            ],
        ),
        make_file(
            header,
            language="cpp",
            classes=[connection],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "Connection")

    assert result.status == "resolved"
    assert result.target_file == header


def test_unknown_cpp_object_receiver_stays_unresolved():
    source = "src/main.cpp"

    files = [
        make_file(
            source,
            language="cpp",
            functions=[cpp_function("main")],
            calls=[
                make_call(
                    "connect",
                    object="unknown_connection",
                    call_type="method",
                    caller="main",
                    expression="unknown_connection.connect()",
                ),
            ],
        )
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "connect")

    assert result.status == "unresolved"
    assert result.reason == "unknown_method_receiver"


def test_cpp_overloaded_function_without_signature_is_not_guessed():
    source = "src/main.cpp"

    files = [
        make_file(
            source,
            language="cpp",
            functions=[
                cpp_function("calculate"),
                cpp_function("calculate"),
                cpp_function("main"),
            ],
            calls=[
                make_call("calculate", caller="main"),
            ],
        )
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "calculate")

    assert result.status in {"ambiguous", "unresolved"}

    if result.status == "ambiguous":
        assert result.reason is not None


def test_resolves_cpp_method_on_typed_parameter():
    source = "src/main.cpp"
    header = "src/connection.h"

    connection = cpp_class(
        "Connection",
        methods=[
            cpp_function(
                "connect",
                qualified_name="Connection::connect",
                parent="Connection",
            )
        ],
    )

    main = cpp_function(
        "main",
        parameters=[{
            "name": "connection",
            "kind": "positional",
            "annotation": "Connection&",
            "required": True,
        }],
    )

    files = [
        make_file(
            source,
            language="cpp",
            imports=[cpp_include("connection.h")],
            functions=[main],
            calls=[
                make_call(
                    "connect",
                    object="connection",
                    call_type="method",
                    caller="main",
                    expression="connection.connect()",
                )
            ],
        ),
        make_file(
            header,
            language="cpp",
            classes=[connection],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "connect")

    assert result.status == "resolved"
    assert result.target_file == header
    assert result.target_symbol.qualified_name == "Connection::connect"


def test_resolves_cpp_method_on_local_variable():
    source = "src/main.cpp"
    header = "src/connection.h"

    connection = cpp_class(
        "Connection",
        methods=[
            cpp_function(
                "connect",
                qualified_name="Connection::connect",
                parent="Connection",
            )
        ],
    )

    main = cpp_function(
        "main",
        local_variables=[{
            "name": "connection",
            "type": "Connection",
            "initializer": "Connection()",
            "scope": "function",
        }],
    )

    files = [
        make_file(
            source,
            language="cpp",
            imports=[cpp_include("connection.h")],
            functions=[main],
            calls=[
                make_call(
                    "connect",
                    object="connection",
                    call_type="method",
                    caller="main",
                    expression="connection.connect()",
                )
            ],
        ),
        make_file(
            header,
            language="cpp",
            classes=[connection],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "connect")

    assert result.status == "resolved"
    assert result.target_file == header


def test_resolves_cpp_method_on_pointer_field():
    source = "src/main.cpp"
    header = "src/connection.h"

    connection = cpp_class(
        "Connection",
        methods=[
            cpp_function(
                "connect",
                qualified_name="Connection::connect",
                parent="Connection",
            )
        ],
    )

    controller = cpp_class(
        "Controller",
        qualified_name="Controller",
        fields=[{
            "name": "connection",
            "type": "Connection*",
            "scope": "class",
        }],
        methods=[
            cpp_function(
                "run",
                qualified_name="Controller::run",
                parent="Controller",
            )
        ],
    )

    files = [
        make_file(
            source,
            language="cpp",
            imports=[cpp_include("connection.h")],
            classes=[controller],
            calls=[
                make_call(
                    "connect",
                    object="connection",
                    call_type="method",
                    caller="Controller::run",
                    expression="connection->connect()",
                )
            ],
        ),
        make_file(
            header,
            language="cpp",
            classes=[connection],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "connect")

    assert result.status == "resolved"
    assert result.target_file == header


def test_resolves_cpp_inherited_method():
    source = "src/main.cpp"
    header = "src/person.h"

    person = cpp_class(
        "Person",
        methods=[
            cpp_function(
                "get_name",
                qualified_name="Person::get_name",
                parent="Person",
            )
        ],
    )

    owner = cpp_class(
        "Owner",
        bases=["Person"],
        methods=[
            cpp_function(
                "display",
                qualified_name="Owner::display",
                parent="Owner",
            )
        ],
    )

    files = [
        make_file(
            source,
            language="cpp",
            imports=[cpp_include("person.h")],
            classes=[owner],
            calls=[
                make_call(
                    "get_name",
                    object="this",
                    call_type="method",
                    caller="Owner::display",
                    expression="this->get_name()",
                )
            ],
        ),
        make_file(
            header,
            language="cpp",
            classes=[person],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "get_name")

    assert result.status == "resolved"
    assert result.target_file == header
    assert result.target_symbol.qualified_name == "Person::get_name"


def test_resolves_cpp_multi_level_inherited_method():
    source = "src/main.cpp"
    header = "src/hierarchy.h"

    base = cpp_class(
        "Base",
        methods=[
            cpp_function(
                "execute",
                qualified_name="Base::execute",
                parent="Base",
            )
        ],
    )

    middle = cpp_class(
        "Middle",
        bases=["Base"],
    )

    derived = cpp_class(
        "Derived",
        bases=["Middle"],
        methods=[
            cpp_function(
                "run",
                qualified_name="Derived::run",
                parent="Derived",
            )
        ],
    )

    files = [
        make_file(
            source,
            language="cpp",
            imports=[cpp_include("hierarchy.h")],
            classes=[derived],
            calls=[
                make_call(
                    "execute",
                    object="this",
                    call_type="method",
                    caller="Derived::run",
                )
            ],
        ),
        make_file(
            header,
            language="cpp",
            classes=[base, middle],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "execute")

    assert result.status == "resolved"
    assert result.target_file == header
    assert result.target_symbol.qualified_name == "Base::execute"


def test_ambiguous_cpp_multiple_inheritance_stays_ambiguous():
    source = "src/main.cpp"
    header = "src/hierarchy.h"

    left = cpp_class(
        "Left",
        methods=[
            cpp_function(
                "execute",
                qualified_name="Left::execute",
                parent="Left",
            )
        ],
    )

    right = cpp_class(
        "Right",
        methods=[
            cpp_function(
                "execute",
                qualified_name="Right::execute",
                parent="Right",
            )
        ],
    )

    derived = cpp_class(
        "Derived",
        bases=["Left", "Right"],
        methods=[
            cpp_function(
                "run",
                qualified_name="Derived::run",
                parent="Derived",
            )
        ],
    )

    files = [
        make_file(
            source,
            language="cpp",
            imports=[cpp_include("hierarchy.h")],
            classes=[derived],
            calls=[
                make_call(
                    "execute",
                    object="this",
                    call_type="method",
                    caller="Derived::run",
                )
            ],
        ),
        make_file(
            header,
            language="cpp",
            classes=[left, right],
        ),
    ]

    _, _, _, calls = resolve_repository(files)
    result = find_call(calls, source, "execute")

    assert result.status == "ambiguous"
    assert result.reason == "multiple_cpp_inherited_method_matches"
