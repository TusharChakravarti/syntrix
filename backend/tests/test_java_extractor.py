
import pytest

from app.services.extractors.java_extractor import parse_java_source
from app.services.code_structure_adapter import normalize_java_structure


JAVA_SOURCE = """
package com.example;

import java.util.List;
import static java.util.Collections.emptyList;

@Deprecated
public class Outer<T> extends Base implements Runnable {

    private int count;

    public Outer(int count) {
        this.count = count;
    }

    @Override
    public void run() {
        helper();
        service.execute();
        Inner inner = new Inner();
    }

    private List<T> helper() {
        return emptyList();
    }

    public class Inner {
        public void work() {
            helper();
        }
    }
}

interface Worker {
    void work();
}

enum Status {
    READY, DONE
}

record Point(int x, int y) {}
"""


@pytest.fixture(scope="module")
def extracted():
    return parse_java_source(JAVA_SOURCE, "Outer.java")


@pytest.fixture(scope="module")
def normalized(extracted):
    return normalize_java_structure(extracted)


def test_java_source_has_no_syntax_errors(extracted):
    assert extracted["language"] == "java"
    assert extracted["has_syntax_errors"] is False
    assert extracted["syntax_errors"] == []


def test_package_is_extracted(extracted):
    assert extracted["metadata"]["package"] == "com.example"



def test_imports_are_extracted(extracted):
    imports = extracted["imports"]

    assert len(imports) == 2

    list_import = next(
        item for item in imports
        if item["name"] == "List"
    )

    assert list_import["module"] == "java.util"
    assert list_import["metadata"]["is_static"] is False

    static_import = next(
        item for item in imports
        if item["name"] == "emptyList"
    )

    assert static_import["module"] == "java.util.Collections"
    assert static_import["metadata"]["is_static"] is True


def test_class_and_nested_class_names(extracted):
    classes = {
        item["qualified_name"]: item
        for item in extracted["classes"]
    }

    assert "com.example.Outer" in classes
    assert "com.example.Outer.Inner" in classes


def test_interface_enum_and_record_are_extracted(extracted):
    classes = {
        item["name"]: item
        for item in extracted["classes"]
    }

    assert "Worker" in classes
    assert "Status" in classes
    assert "Point" in classes

    assert classes["Worker"]["metadata"]["kind"] == "interface"
    assert classes["Status"]["metadata"]["kind"] == "enum"
    assert classes["Point"]["metadata"]["kind"] == "record"


def test_class_inheritance_is_extracted(extracted):
    outer = next(
        item for item in extracted["classes"]
        if item["name"] == "Outer"
    )

    assert any("Base" in base for base in outer["bases"])
    assert any("Runnable" in base for base in outer["bases"])


def test_constructor_and_methods_are_extracted(extracted):
    outer = next(
        item for item in extracted["classes"]
        if item["name"] == "Outer"
    )

    methods = {
        method["name"]: method
        for method in outer["methods"]
    }

    assert "Outer" in methods
    assert "run" in methods
    assert "helper" in methods

    assert methods["Outer"]["metadata"]["member_kind"] == "constructor"
    assert methods["run"]["metadata"]["member_kind"] == "method"


def test_method_qualified_names(extracted):
    outer = next(
        item for item in extracted["classes"]
        if item["name"] == "Outer"
    )

    methods = {
        method["name"]: method
        for method in outer["methods"]
    }

    assert methods["run"]["qualified_name"] == "com.example.Outer.run"
    assert methods["helper"]["qualified_name"] == "com.example.Outer.helper"


def test_nested_class_method_qualified_name(extracted):
    inner = next(
        item for item in extracted["classes"]
        if item["name"] == "Inner"
    )

    work = next(
        method for method in inner["methods"]
        if method["name"] == "work"
    )

    assert work["qualified_name"] == "com.example.Outer.Inner.work"


def test_parameter_metadata(extracted):
    outer = next(
        item for item in extracted["classes"]
        if item["name"] == "Outer"
    )

    constructor = next(
        method for method in outer["methods"]
        if method["name"] == "Outer"
    )

    assert constructor["parameters"][0]["name"] == "count"
    assert constructor["parameters"][0]["annotation"] == "int"


def test_annotations_and_modifiers(extracted):
    outer = next(
        item for item in extracted["classes"]
        if item["name"] == "Outer"
    )

    assert any(
        "Deprecated" in annotation
        for annotation in outer["metadata"]["annotations"]
    )

    assert "public" in outer["metadata"]["modifiers"]


def test_method_calls_and_caller_attribution(extracted):
    calls = extracted["function_calls"]

    helper_call = next(
        call for call in calls
        if call["function"] == "helper"
        and call["caller"] == "com.example.Outer.run"
    )

    service_call = next(
        call for call in calls
        if call["function"] == "execute"
    )

    assert helper_call["call_type"] == "direct"
    assert service_call["call_type"] == "method"
    assert service_call["object"] == "service"


def test_constructor_calls_are_extracted(extracted):
    calls = extracted["function_calls"]

    constructor_call = next(
        call for call in calls
        if call["function"] == "Inner"
        and call["call_type"] == "constructor"
    )

    assert constructor_call["caller"] == "com.example.Outer.run"


def test_normalized_output_matches_shared_schema(normalized):
    assert normalized.language == "java"
    assert normalized.file_path == "Outer.java"
    assert normalized.has_syntax_errors is False
    assert len(normalized.classes) >= 4


def test_syntax_errors_are_reported():
    source = """
    public class Broken {
        public void run( {
            System.out.println("broken");
        }
    }
    """

    result = parse_java_source(source, "Broken.java")

    assert result["has_syntax_errors"] is True
    assert len(result["syntax_errors"]) > 0

def test_field_initializer_constructor_call_has_no_function_caller():
    source = """
    package example;

    class CrashController {}

    class CrashControllerTests {
        final CrashController testee = new CrashController();
    }
    """

    extracted = parse_java_source(
        source,
        "CrashControllerTests.java",
    )

    constructor_call = next(
        call
        for call in extracted["function_calls"]
        if call["call_type"] == "constructor"
        and call["function"] == "CrashController"
    )

    assert constructor_call["caller"] is None
    assert constructor_call["caller_scope"] == "field_initializer"