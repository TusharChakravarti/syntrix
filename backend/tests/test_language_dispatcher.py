
import pytest

from app.services.language_dispatcher import (
    LanguageDispatcher,
    UnsupportedLanguageError,
)


@pytest.fixture
def dispatcher():
    return LanguageDispatcher()


@pytest.mark.parametrize(
    "file_path, expected",
    [
        ("main.py", "python"),
        ("models.pyi", "python"),
        ("main.cpp", "cpp"),
        ("main.cc", "cpp"),
        ("main.cxx", "cpp"),
        ("main.hpp", "cpp"),
        ("User.java", "java"),
        ("app.js", "javascript"),
        ("app.jsx", "javascript"),
        ("app.mjs", "javascript"),
        ("app.cjs", "javascript"),
        ("app.ts", "typescript"),
        ("app.tsx", "typescript"),
    ],
)
def test_language_detection(dispatcher, file_path, expected):
    assert dispatcher.detect_language(file_path) == expected


def test_unsupported_extension(dispatcher):
    with pytest.raises(UnsupportedLanguageError):
        dispatcher.detect_language("document.txt")


def test_python_extraction_through_dispatcher(dispatcher):
    source = """
def calculate_total(price, quantity):
    return price * quantity
"""

    result = dispatcher.extract(
        source,
        "services/orders.py",
    )

    assert result.language == "python"
    assert result.file_path == "services/orders.py"
    assert result.functions[0].name == "calculate_total"

def test_unsupported_language(dispatcher):
    with pytest.raises(ValueError):
        dispatcher.extract(
            file_path="main.rs",
            source_code="fn main() {}",
        )