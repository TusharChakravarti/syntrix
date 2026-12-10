
from __future__ import annotations

from typing import Any

from app.schemas.code_structure import CodeStructure


def normalize_python_structure(
    extracted: dict[str, Any],
) -> CodeStructure:
    """
    Convert the existing Python Tree-sitter output
    into Syntrix's common CodeStructure schema.
    """

    normalized = {
        "schema_version": "1.0",
        "file_path": extracted.get("file_path"),
        "language": "python",
        "has_syntax_errors": extracted.get(
            "has_syntax_errors", False
        ),
        "syntax_errors": extracted.get("syntax_errors", []),
        "functions": extracted.get("functions", []),
        "classes": extracted.get("classes", []),
        "imports": extracted.get("imports", []),
        "exports": extracted.get("exports", []),
        "function_calls": extracted.get("function_calls", []),
        "metadata": {},
    }

    return CodeStructure.model_validate(normalized)

def normalize_cpp_structure(extracted: dict[str, Any]) -> CodeStructure:
    normalized = {
        "schema_version": "1.0",
        "file_path": extracted.get("file_path"),
        "language": "cpp",
        "has_syntax_errors": extracted.get("has_syntax_errors", False),
        "syntax_errors": extracted.get("syntax_errors", []),
        "functions": extracted.get("functions", []),
        "classes": extracted.get("classes", []),
        "imports": extracted.get("imports", []),
        "exports": extracted.get("exports", []),
        "function_calls": extracted.get("function_calls", []),
        "metadata": extracted.get("metadata", {}),
    }

    return CodeStructure.model_validate(normalized)


def normalize_java_structure(extracted: dict[str, Any]) -> CodeStructure:
    normalized = {
        "schema_version": "1.0",
        "file_path": extracted.get("file_path"),
        "language": "java",
        "has_syntax_errors": extracted.get("has_syntax_errors", False),
        "syntax_errors": extracted.get("syntax_errors", []),
        "functions": extracted.get("functions", []),
        "classes": extracted.get("classes", []),
        "imports": extracted.get("imports", []),
        "exports": extracted.get("exports", []),
        "function_calls": extracted.get("function_calls", []),
        "metadata": extracted.get("metadata", {}),
    }

    return CodeStructure.model_validate(normalized)

def normalize_javascript_structure(
    extracted: dict[str, Any],
) -> CodeStructure:
    return CodeStructure.model_validate(extracted)


def normalize_typescript_structure(
    extracted: dict[str, Any],
) -> CodeStructure:
    return CodeStructure.model_validate(extracted)
