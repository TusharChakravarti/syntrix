from pathlib import Path

from app.services.extractors.python_extractor import (
    create_parser,
    parse_python_source,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def load_fixture(filename: str) -> str:
    return (FIXTURES_DIR / filename).read_text(encoding="utf-8")


def find_function(functions, qualified_name):
    for function in functions:
        if function["qualified_name"] == qualified_name:
            return function

        found = find_function(
            function["nested_functions"],
            qualified_name,
        )
        if found:
            return found

    return None


# ---------------------------------------------------------
# BASIC PARSING
# ---------------------------------------------------------


def test_valid_python_file_parses():
    source = load_fixture("tree_sitter_edge_cases.py")
    result = parse_python_source(source, "tree_sitter_edge_cases.py")

    assert result["language"] == "python"
    assert result["file_path"] == "tree_sitter_edge_cases.py"
    assert result["has_syntax_errors"] is False
    assert result["syntax_errors"] == []


def test_functions_are_extracted():
    source = load_fixture("tree_sitter_edge_cases.py")
    result = parse_python_source(source)

    function_names = {
        function["name"] for function in result["functions"]
    }

    assert "simple_function" in function_names
    assert "outer_function" in function_names
    assert "recursive_function" in function_names
    assert "async_function" in function_names


def test_classes_are_extracted():
    source = load_fixture("tree_sitter_edge_cases.py")
    result = parse_python_source(source)

    class_names = {
        cls["name"] for cls in result["classes"]
    }

    assert "BaseService" in class_names
    assert "PaymentService" in class_names
    assert "OuterClass" in class_names
    assert "EmptyClass" in class_names


def test_imports_are_extracted():
    source = load_fixture("tree_sitter_edge_cases.py")
    result = parse_python_source(source)

    imported_names = {
        item["name"]
        for item in result["imports"]
        if item["type"] == "import"
    }

    assert "os" in imported_names
    assert "json" in imported_names
    assert "re" in imported_names


def test_extractor_returns_expected_structure():
    source = load_fixture("tree_sitter_edge_cases.py")
    result = parse_python_source(source)

    expected_keys = {
        "file_path",
        "language",
        "has_syntax_errors",
        "syntax_errors",
        "functions",
        "classes",
        "imports",
        "function_calls",
    }

    assert set(result.keys()) == expected_keys

    assert isinstance(result["functions"], list)
    assert isinstance(result["classes"], list)
    assert isinstance(result["imports"], list)
    assert isinstance(result["function_calls"], list)
    assert isinstance(result["syntax_errors"], list)


# ---------------------------------------------------------
# NESTED FUNCTIONS AND CALL ATTRIBUTION
# ---------------------------------------------------------


def test_conditional_nested_function_extraction():
    source = load_fixture("tree_sitter_edge_cases.py")
    result = parse_python_source(source)

    helper = find_function(
        result["functions"],
        "conditional_function.positive_helper",
    )

    assert helper is not None


def test_function_call_caller_attribution():
    source = load_fixture("tree_sitter_edge_cases.py")
    result = parse_python_source(source)

    calls = result["function_calls"]

    def get_caller(function_name, line):
        for call in calls:
            if (
                call["function"] == function_name
                and call["line"] == line
            ):
                return call["caller"]

        return None

    assert get_caller("recursive_function", 17) == (
        "recursive_function"
    )

    assert get_caller("fetch_user", 21) == "async_function"

    assert get_caller("validate_amount", 60) == (
        "PaymentService.process_payment.validate"
    )

    assert get_caller("validate", 62) == (
        "PaymentService.process_payment"
    )

    assert get_caller("charge", 63) == (
        "PaymentService.process_payment"
    )


# ---------------------------------------------------------
# IMPORT EXTRACTION
# ---------------------------------------------------------


def test_import_edge_cases():
    source = load_fixture("tree_sitter_edge_cases.py")
    result = parse_python_source(source)

    imports = result["imports"]

    assert any(item.get("name") == "os" for item in imports)
    assert any(item.get("name") == "sys" for item in imports)

    assert any(
        item.get("name") == "numpy"
        and item.get("alias") == "np"
        for item in imports
    )

    assert any(
        item.get("module") == "os.path"
        and {
            entry["name"] for entry in item["imports"]
        } == {"join", "exists"}
        for item in imports
    )

    assert any(
        item.get("module") == ".utils"
        and any(
            entry["name"] == "helper"
            for entry in item["imports"]
        )
        for item in imports
    )

    assert any(
        item.get("module") == "collections"
        and any(
            entry["name"] == "*"
            for entry in item["imports"]
        )
        for item in imports
    )



def test_relative_imports():
    source = """
from . import helper
from ..utils import validator
from ...core.database import Database
"""

    result = parse_python_source(source)
    imports = result["imports"]

    assert len(imports) == 3

    assert imports[0] == {
        "type": "from",
        "module": ".",
        "imports": [{"name": "helper", "alias": None}],
        "is_relative": True,
        "start_line": 2,
        "end_line": 2,
    }

    assert imports[1] == {
        "type": "from",
        "module": "..utils",
        "imports": [{"name": "validator", "alias": None}],
        "is_relative": True,
        "start_line": 3,
        "end_line": 3,
    }

    assert imports[2] == {
        "type": "from",
        "module": "...core.database",
        "imports": [{"name": "Database", "alias": None}],
        "is_relative": True,
        "start_line": 4,
        "end_line": 4,
    }



# ---------------------------------------------------------
# DECORATORS AND INHERITANCE
# ---------------------------------------------------------


def test_decorators_and_inheritance():
    source = load_fixture("tree_sitter_edge_cases.py")
    result = parse_python_source(source)

    decorated = next(
        item
        for item in result["functions"]
        if (
            item["name"] == "decorated_function"
            and "outer_decorator" in item["decorators"]
        )
    )

    assert decorated["decorators"] == [
        "outer_decorator",
        "staticmethod",
    ]

    classes = {
        item["name"]: item
        for item in result["classes"]
    }

    assert classes["Dog"]["bases"] == ["Animal"]
    assert classes["GoldenRetriever"]["bases"] == ["Dog"]


def test_complex_class_inheritance():
    source = """
class Base:
    pass

class GenericBase:
    pass

class Mixin:
    pass

class Service(GenericBase, Mixin, Base):
    pass

class Repository(list[Base]):
    pass
"""

    result = parse_python_source(source)

    classes = {
        item["name"]: item
        for item in result["classes"]
    }

    assert classes["Service"]["bases"] == [
        "GenericBase",
        "Mixin",
        "Base",
    ]

    assert classes["Repository"]["bases"] == [
        "list[Base]"
    ]


def test_class_inheritance_excludes_metaclass():
    source = """
class Base:
    pass

class Meta(type):
    pass

class Service(Base, metaclass=Meta):
    pass
"""

    result = parse_python_source(source)

    service = next(
        item
        for item in result["classes"]
        if item["name"] == "Service"
    )

    assert service["bases"] == ["Base"]


def test_class_with_multiple_header_arguments():
    source = """
class Base:
    pass

class Meta(type):
    pass

class Service(Base, metaclass=Meta):
    pass
"""

    result = parse_python_source(source)

    classes = {
        item["name"]: item
        for item in result["classes"]
    }

    assert classes["Service"]["bases"] == ["Base"]


# ---------------------------------------------------------
# PARAMETER EXTRACTION
# ---------------------------------------------------------


def test_parameter_metadata():
    source = """
def example(user_id, /, regular, *args, option=True, **kwargs):
    pass
"""

    result = parse_python_source(source)

    function = next(
        item
        for item in result["functions"]
        if item["name"] == "example"
    )

    expected = {
        "user_id": (
            "positional_only",
            None,
            None,
            True,
        ),
        "regular": (
            "positional_or_keyword",
            None,
            None,
            True,
        ),
        "args": (
            "var_positional",
            None,
            None,
            False,
        ),
        "option": (
            "keyword_only",
            None,
            "True",
            False,
        ),
        "kwargs": (
            "var_keyword",
            None,
            None,
            False,
        ),
    }

    actual = {
        parameter["name"]: (
            parameter["kind"],
            parameter["annotation"],
            parameter["default"],
            parameter["required"],
        )
        for parameter in function["parameters"]
    }

    assert actual == expected


def test_parameter_annotations_and_defaults():
    source = """
def example(
    user_id: int,
    count: int = 3,
    *args: str,
    enabled: bool,
    retries: int = 2,
    **kwargs: str
):
    pass
"""

    result = parse_python_source(source)

    function = next(
        item
        for item in result["functions"]
        if item["name"] == "example"
    )

    expected = {
        "user_id": (
            "positional_or_keyword",
            "int",
            None,
            True,
        ),
        "count": (
            "positional_or_keyword",
            "int",
            "3",
            False,
        ),
        "args": (
            "var_positional",
            "str",
            None,
            False,
        ),
        "enabled": (
            "keyword_only",
            "bool",
            None,
            True,
        ),
        "retries": (
            "keyword_only",
            "int",
            "2",
            False,
        ),
        "kwargs": (
            "var_keyword",
            "str",
            None,
            False,
        ),
    }

    actual = {
        parameter["name"]: (
            parameter["kind"],
            parameter["annotation"],
            parameter["default"],
            parameter["required"],
        )
        for parameter in function["parameters"]
    }

    assert actual == expected


# ---------------------------------------------------------
# NESTED CLASSES AND LOCAL CLASSES
# ---------------------------------------------------------


def test_nested_class_relationships():
    source = """
class Outer:
    class Inner:
        def inner_method(self):
            pass

    def create_local_class(self):
        class Local:
            def local_method(self):
                pass
"""

    result = parse_python_source(source)

    outer = next(
        item
        for item in result["classes"]
        if item["name"] == "Outer"
    )

    assert len(outer["nested_classes"]) == 1

    inner = outer["nested_classes"][0]

    assert inner["name"] == "Inner"
    assert inner["qualified_name"] == "Outer.Inner"

    assert inner["methods"][0]["qualified_name"] == (
        "Outer.Inner.inner_method"
    )

    create_method = next(
        item
        for item in outer["methods"]
        if item["name"] == "create_local_class"
    )

    assert len(create_method["local_classes"]) == 1

    local = create_method["local_classes"][0]

    assert local["name"] == "Local"
    assert local["qualified_name"] == (
        "Outer.create_local_class.Local"
    )


def test_nested_function_with_local_class():
    source = """
def outer():
    def inner():
        class Local:
            def execute(self):
                pass

        return Local

    return inner
"""

    result = parse_python_source(source)

    outer = next(
        item
        for item in result["functions"]
        if item["name"] == "outer"
    )

    inner = next(
        item
        for item in outer["nested_functions"]
        if item["name"] == "inner"
    )

    assert inner["qualified_name"] == "outer.inner"
    assert len(inner["local_classes"]) == 1

    local = inner["local_classes"][0]

    assert local["qualified_name"] == "outer.inner.Local"

    assert local["methods"][0]["qualified_name"] == (
        "outer.inner.Local.execute"
    )


# ---------------------------------------------------------
# SYNTAX ERROR HANDLING
# ---------------------------------------------------------


def test_invalid_python_reports_syntax_errors():
    source = load_fixture("tree_sitter_invalid.py")
    result = parse_python_source(source, "tree_sitter_invalid.py")

    assert result["has_syntax_errors"] is True
    assert len(result["syntax_errors"]) > 0


def test_syntax_error_recovery():
    source = load_fixture("tree_sitter_invalid.py")
    result = parse_python_source(source)

    assert result["has_syntax_errors"] is True
    assert len(result["syntax_errors"]) > 0

    function_names = [
        function["name"]
        for function in result["functions"]
    ]

    assert "valid_function" in function_names
    assert "another_valid_function" in function_names


def test_missing_node_protection():
    source = """
def incomplete_function(
    name,
    age
"""

    result = parse_python_source(source)

    assert isinstance(result, dict)
    assert result["has_syntax_errors"] is True

    assert isinstance(result["functions"], list)
    assert isinstance(result["classes"], list)
    assert isinstance(result["imports"], list)
    assert isinstance(result["function_calls"], list)


# ---------------------------------------------------------
# SOURCE LOCATION AND UNICODE
# ---------------------------------------------------------


def test_unicode_and_line_number_accuracy():
    source = ''' 
# नमस्ते 🌍

def greet_user():
    message = "こんにちは"
    print(message)
'''

    result = parse_python_source(source)

    greet = next(
        item
        for item in result["functions"]
        if item["name"] == "greet_user"
    )

    assert greet["start_line"] == 4
    assert greet["end_line"] == 6


# ---------------------------------------------------------
# EMPTY AND MINIMAL FILES
# ---------------------------------------------------------


def test_empty_python_file():
    result = parse_python_source("")

    assert result["language"] == "python"
    assert result["has_syntax_errors"] is False
    assert result["functions"] == []
    assert result["classes"] == []
    assert result["imports"] == []
    assert result["function_calls"] == []


def test_comments_only_file():
    source = """
# This file contains only comments.
# No executable Python code.
"""

    result = parse_python_source(source)

    assert result["has_syntax_errors"] is False
    assert result["functions"] == []
    assert result["classes"] == []
    assert result["imports"] == []
    assert result["function_calls"] == []


# ---------------------------------------------------------
# PARSER ISOLATION AND REUSE
# ---------------------------------------------------------


def test_separate_parser_instances_are_independent():
    parser_one = create_parser()
    parser_two = create_parser()

    source_one = """
def first_function():
    pass
"""

    source_two = """
class SecondClass:
    pass
"""

    result_one = parse_python_source(
        source_one,
        parser=parser_one,
    )

    result_two = parse_python_source(
        source_two,
        parser=parser_two,
    )

    assert [
        item["name"] for item in result_one["functions"]
    ] == ["first_function"]

    assert [
        item["name"] for item in result_two["classes"]
    ] == ["SecondClass"]

    assert result_one["classes"] == []
    assert result_two["functions"] == []


def test_parser_can_be_reused_sequentially():
    parser = create_parser()

    first_result = parse_python_source(
        "def first():\n    pass",
        parser=parser,
    )

    second_result = parse_python_source(
        "def second():\n    pass",
        parser=parser,
    )

    assert [
        item["name"] for item in first_result["functions"]
    ] == ["first"]

    assert [
        item["name"] for item in second_result["functions"]
    ] == ["second"]


def test_malformed_source_does_not_crash_parser():
    source = """
def valid_function():
    print("hello")

class BrokenClass(
    def incomplete_method(
"""

    result = parse_python_source(source)

    assert isinstance(result, dict)
    assert result["has_syntax_errors"] is True
    assert isinstance(result["syntax_errors"], list)
    assert isinstance(result["functions"], list)
    assert isinstance(result["classes"], list)
    assert isinstance(result["imports"], list)
    assert isinstance(result["function_calls"], list)