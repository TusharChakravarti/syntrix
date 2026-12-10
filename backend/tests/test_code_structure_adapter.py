
from app.services.extractors.python_extractor import parse_python_source
from app.services.code_structure_adapter import (
    normalize_python_structure,
)


def test_python_output_matches_common_schema():
    source = """
class PaymentService:
    def process_payment(self, amount: float):
        return validate_payment(amount)

def validate_payment(amount):
    return amount > 0
"""

    extracted = parse_python_source(
        source,
        file_path="services/payment.py",
    )

    result = normalize_python_structure(extracted)

    assert result.language == "python"
    assert result.schema_version == "1.0"
    assert result.file_path == "services/payment.py"

    assert len(result.classes) == 1
    assert result.classes[0].name == "PaymentService"

    assert result.classes[0].methods[0].name == "process_payment"

    assert len(result.functions) == 1
    assert result.functions[0].name == "validate_payment"

    assert result.function_calls[0].function == "validate_payment"


def test_empty_python_file_matches_schema():
    extracted = parse_python_source("")

    result = normalize_python_structure(extracted)

    assert result.language == "python"
    assert result.functions == []
    assert result.classes == []
    assert result.imports == []
    assert result.exports == []
    assert result.function_calls == []


def test_python_syntax_errors_are_preserved():
    source = """
def valid_function():
    return 10

def broken_function(
"""

    extracted = parse_python_source(source)
    result = normalize_python_structure(extracted)

    assert result.has_syntax_errors is True
    assert len(result.syntax_errors) > 0
