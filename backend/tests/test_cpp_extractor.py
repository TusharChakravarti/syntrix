import pytest

from app.services.extractors.cpp_extractor import parse_cpp_source
from app.services.code_structure_adapter import normalize_cpp_structure


CPP_SOURCE = r"""
#include <iostream>
#include "database.h"

namespace database {

class Connection {
public:
    Connection();
    ~Connection();

    void connect();

    class Pool {
    public:
        void acquire() {
            connect();
        }
    };

    void initialize() {
        helper();
    }
};

void start() {
    Connection connection;
    connection.connect();
}

int calculate(int value) {
    return value + 1;
}

}

namespace internal {

class QueryBuilder {
public:
    void build() {}
};

int execute(int value) {
    return value * 2;
}

}

int add(int a, int b) {
    return a + b;
}

int add(double a, double b) {
    return static_cast<int>(a + b);
}

template <typename T>
T identity(T value) {
    return value;
}
"""


def flatten_classes(classes):
    result = []
    for cls in classes:
        result.append(cls)
        nested = (
            cls.get("nested_classes", [])
            if isinstance(cls, dict)
            else cls.nested_classes
        )
        result.extend(flatten_classes(nested))
    return result


@pytest.fixture(scope="module")
def extracted():
    return parse_cpp_source(CPP_SOURCE, file_path="main.cpp")


@pytest.fixture(scope="module")
def normalized(extracted):
    return normalize_cpp_structure(extracted)


def test_cpp_source_has_no_syntax_errors(extracted):
    assert extracted["language"] == "cpp"
    assert extracted["has_syntax_errors"] is False
    assert extracted["syntax_errors"] == []


def test_namespace_and_nested_class_names(extracted):
    classes = {
        item["qualified_name"]: item
        for item in flatten_classes(extracted["classes"])
    }

    assert "database::Connection" in classes
    assert "database::Connection::Pool" in classes
    assert "internal::QueryBuilder" in classes

    connection = classes["database::Connection"]
    assert any(
        nested["qualified_name"] == "database::Connection::Pool"
        for nested in connection["nested_classes"]
    )


def test_namespace_qualified_functions(extracted):
    functions = {
        item["qualified_name"]
        for item in extracted["functions"]
    }

    assert "database::start" in functions
    assert "database::calculate" in functions
    assert "internal::execute" in functions
    assert "add" in functions


def test_class_methods_have_qualified_names(extracted):
    classes = {
        item["qualified_name"]: item
        for item in flatten_classes(extracted["classes"])
    }

    connection_methods = {
        method["qualified_name"]: method
        for method in classes["database::Connection"]["methods"]
    }

    assert "database::Connection::Connection" in connection_methods
    assert "database::Connection::~Connection" in connection_methods
    assert "database::Connection::connect" in connection_methods
    assert "database::Connection::initialize" in connection_methods

    pool_methods = classes["database::Connection::Pool"]["methods"]
    assert any(
        method["qualified_name"]
        == "database::Connection::Pool::acquire"
        for method in pool_methods
    )


def test_constructor_and_destructor_classification(extracted):
    connection = next(
        item for item in extracted["classes"]
        if item["qualified_name"] == "database::Connection"
    )

    members = {
        method["name"]: method["metadata"]["member_kind"]
        for method in connection["methods"]
    }

    assert members["Connection"] == "constructor"
    assert members["~Connection"] == "destructor"
    assert members["connect"] == "method"


def test_method_declaration_and_definition_status(extracted):
    connection = next(
        item for item in extracted["classes"]
        if item["qualified_name"] == "database::Connection"
    )

    methods = {
        method["name"]: method
        for method in connection["methods"]
    }

    assert methods["connect"]["metadata"]["is_declaration"] is True
    assert methods["connect"]["metadata"]["is_definition"] is False

    assert methods["initialize"]["metadata"]["is_declaration"] is False
    assert methods["initialize"]["metadata"]["is_definition"] is True


def test_function_overloads_are_preserved(extracted):
    additions = [
        item for item in extracted["functions"]
        if item["name"] == "add"
    ]

    assert len(additions) == 2
    assert all(item["qualified_name"] == "add" for item in additions)


def test_template_function_is_extracted(extracted):
    identity = [
        item for item in extracted["functions"]
        if item["name"] == "identity"
    ]

    assert len(identity) == 1
    assert identity[0]["parameters"][0]["name"] == "value"


def test_function_calls_have_correct_callers(extracted):
    calls = extracted["function_calls"]

    pool_call = next(
        item for item in calls
        if item["function"] == "connect"
        and item["caller"] == "database::Connection::Pool::acquire"
    )

    initialize_call = next(
        item for item in calls
        if item["function"] == "helper"
        and item["caller"] == "database::Connection::initialize"
    )

    start_call = next(
        item for item in calls
        if item["function"] == "connect"
        and item["caller"] == "database::start"
    )

    assert pool_call["call_type"] == "direct"
    assert initialize_call["call_type"] == "direct"
    assert start_call["call_type"] == "method"
    assert start_call["object"] == "connection"


def test_include_directives_are_extracted(extracted):
    imports_by_module = {
        item["module"]: item
        for item in extracted["imports"]
    }

    assert "iostream" in imports_by_module
    assert "database.h" in imports_by_module

    assert imports_by_module["iostream"]["is_relative"] is False
    assert imports_by_module["iostream"]["metadata"]["raw_path"] == "<iostream>"

    assert imports_by_module["database.h"]["is_relative"] is True
    assert imports_by_module["database.h"]["metadata"]["raw_path"] == '"database.h"'


def test_normalized_output_matches_shared_schema(normalized):
    assert normalized.language == "cpp"
    assert normalized.file_path == "main.cpp"
    assert normalized.has_syntax_errors is False

    all_classes = flatten_classes(normalized.classes)
    assert len(all_classes) >= 3
    assert len(normalized.functions) >= 5


def test_syntax_errors_are_reported():
    source = """
    int valid_function() {
        return 10;
    }

    int broken_function( {
        return 20;
    }
    """

    result = parse_cpp_source(source, file_path="broken.cpp")

    assert result["has_syntax_errors"] is True
    assert len(result["syntax_errors"]) > 0