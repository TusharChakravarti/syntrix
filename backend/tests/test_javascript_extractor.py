
import pytest

from app.services.extractors.javascript_extractor import (
    parse_javascript_source,
)


@pytest.fixture
def source():
    return """
    import React from "react";
    import { useState } from "react";

    export function add(a, b = 1) {
        return a + b;
    }

    export const multiply = (a, b) => a * b;

    async function fetchData(url) {
        return await api.get(url);
    }

    class Service extends BaseService {
        constructor(name) {
            this.name = name;
        }

        run() {
            helper();
            this.execute();
        }

        static create() {
            return new Service("test");
        }
    }

    function helper() {
        console.log("hello");
    }
    """


def test_javascript_source_has_no_syntax_errors(source):
    result = parse_javascript_source(source, "main.js")
    assert result["has_syntax_errors"] is False


def test_functions_are_extracted(source):
    result = parse_javascript_source(source)

    names = {item["name"] for item in result["functions"]}

    assert "add" in names
    assert "multiply" in names
    assert "fetchData" in names
    assert "helper" in names


def test_arrow_function_is_identified(source):
    result = parse_javascript_source(source)

    multiply = next(
        item for item in result["functions"]
        if item["name"] == "multiply"
    )

    assert multiply["metadata"]["is_arrow_function"] is True


def test_default_parameter_is_extracted(source):
    result = parse_javascript_source(source)

    add = next(
        item for item in result["functions"]
        if item["name"] == "add"
    )

    second_parameter = add["parameters"][1]

    assert second_parameter["name"] == "b"
    assert second_parameter["default"] == "1"
    assert second_parameter["required"] is False


def test_async_function_is_identified(source):
    result = parse_javascript_source(source)

    fetch = next(
        item for item in result["functions"]
        if item["name"] == "fetchData"
    )

    assert fetch["is_async"] is True


def test_classes_and_inheritance_are_extracted(source):
    result = parse_javascript_source(source)

    service = next(
        item for item in result["classes"]
        if item["name"] == "Service"
    )

    assert service["bases"] == ["BaseService"]


def test_class_methods_are_extracted(source):
    result = parse_javascript_source(source)

    service = next(
        item for item in result["classes"]
        if item["name"] == "Service"
    )

    names = {method["name"] for method in service["methods"]}

    assert {"constructor", "run", "create"}.issubset(names)


def test_imports_are_extracted(source):
    result = parse_javascript_source(source)

    modules = {
        item["module"]
        for item in result["imports"]
    }

    assert "react" in modules


def test_exports_are_extracted(source):
    result = parse_javascript_source(source)

    assert len(result["exports"]) >= 2


def test_calls_and_caller_attribution(source):
    result = parse_javascript_source(source)

    helper_call = next(
        call for call in result["function_calls"]
        if call["function"] == "helper"
    )

    assert helper_call["caller"] == "Service.run"


def test_method_call_is_extracted(source):
    result = parse_javascript_source(source)

    call = next(
        item for item in result["function_calls"]
        if item["function"] == "execute"
    )

    assert call["object"] == "this"
    assert call["call_type"] == "method"


def test_syntax_errors_are_reported():
    result = parse_javascript_source(
        "function broken( { return 1; }",
        "broken.js",
    )

    assert result["has_syntax_errors"] is True


def test_normalized_output_matches_shared_schema():
    from app.services.code_structure_adapter import (
        normalize_javascript_structure,
    )

    extracted = parse_javascript_source(
        "export function hello(name) { return name; }",
        "hello.js",
    )

    normalized = normalize_javascript_structure(extracted)

    assert normalized.language == "javascript"
    assert normalized.file_path == "hello.js"
    assert len(normalized.functions) == 1


def test_exported_function_has_correct_symbol_name():
    result = parse_javascript_source(
        """
        export function signup(req, res) {
            return res.json({ success: true });
        }
        """
    )

    assert len(result["exports"]) == 1

    export = result["exports"][0]

    assert export["name"] == "signup"
    assert export["kind"] == "function"
    assert export["alias"] == "signup"
    assert export["is_default"] is False
    assert export["is_reexport"] is False


def test_exported_variable_and_aliased_export():
    result = parse_javascript_source(
        """
        const signup = () => true;
        const logout = () => false;

        export { signup, logout as signOut };
        """
    )

    exports = result["exports"]

    assert len(exports) == 2

    signup = next(
        item for item in exports
        if item["name"] == "signup"
    )

    signout = next(
        item for item in exports
        if item["name"] == "logout"
    )

    assert signup["alias"] == "signup"
    assert signup["kind"] == "named"

    assert signout["alias"] == "signOut"
    assert signout["kind"] == "named"


def test_default_export_with_multiple_spaces():
    result = parse_javascript_source(
        """
        const User = {};
        export  default User;
        """
    )

    assert len(result["exports"]) == 1

    export = result["exports"][0]

    assert export["name"] == "User"
    assert export["alias"] == "default"
    assert export["is_default"] is True
    assert export["kind"] == "default"





def test_exported_variable_and_aliased_export():
    result = parse_javascript_source(
        """
        const signup = () => true;
        const logout = () => false;

        export { signup, logout as signOut };
        """
    )

    exports = result["exports"]

    assert len(exports) == 2

    signup = next(item for item in exports if item["name"] == "signup")
    logout = next(item for item in exports if item["name"] == "logout")

    assert signup["alias"] == "signup"
    assert signup["kind"] == "named"

    assert logout["alias"] == "signOut"
    assert logout["kind"] == "named"



def test_default_export_with_multiple_spaces():
    result = parse_javascript_source(
        """
        const User = {};
        export  default User;
        """
    )

    assert len(result["exports"]) == 1

    export = result["exports"][0]

    assert export["name"] == "User"
    assert export["alias"] == "default"
    assert export["is_default"] is True
    assert export["kind"] == "default"
