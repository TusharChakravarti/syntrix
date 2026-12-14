
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from app.schemas.code_structure import CodeStructure

from app.services.extractors.python_extractor import parse_python_source
from app.services.extractors.cpp_extractor import parse_cpp_source
from app.services.extractors.java_extractor import parse_java_source
from app.services.extractors.javascript_extractor import parse_javascript_source
from app.services.extractors.typescript_extractor import parse_typescript_source

from app.services.code_structure_adapter import (
    normalize_python_structure,
    normalize_cpp_structure,
    normalize_java_structure,
    normalize_javascript_structure,
    normalize_typescript_structure,
)


class UnsupportedLanguageError(ValueError):
    pass


class LanguageDispatcher:
    """
    Detects a source file's language and delegates
    extraction to its corresponding language extractor.
    """
    EXTENSION_MAP = {
        ".py": "python",
        ".pyi": "python",

        ".c": "cpp",
        ".cpp": "cpp",
        ".cc": "cpp",
        ".cxx": "cpp",
        ".h": "cpp",
        ".hpp": "cpp",
        ".hh": "cpp",
        ".hxx": "cpp",
        ".inl": "cpp",

        ".java": "java",

        ".js": "javascript",
        ".jsx": "javascript",
        ".mjs": "javascript",
        ".cjs": "javascript",

        ".ts": "typescript",
        ".tsx": "typescript",
        ".mts": "typescript",
        ".cts": "typescript",
    }
   

    def __init__(self) -> None:
        self.extractors: dict[
            str, Callable[..., Any]
        ] = {
            "python": self._extract_python,
            "cpp": self._extract_cpp,
            "java": self._extract_java,
            "javascript": self._extract_javascript,
            "typescript": self._extract_typescript,
        }

    @classmethod
    def detect_language(cls, file_path: str) -> str:
        extension = Path(file_path).suffix.lower()

        language = cls.EXTENSION_MAP.get(extension)

        if language is None:
            raise UnsupportedLanguageError(
                f"Unsupported file extension: {extension or '<none>'}"
            )

        return language

    def extract(
        self,
        source_code: str,
        file_path: str,
    ) -> CodeStructure:
        language = self.detect_language(file_path)

        extractor = self.extractors.get(language)

        if extractor is None:
            raise NotImplementedError(
                f"{language} extractor has not been implemented yet"
            )

        return extractor(source_code, file_path)

    @staticmethod
    def _extract_python(
        source_code: str,
        file_path: str,
    ) -> CodeStructure:
        extracted = parse_python_source(
            source_code,
            file_path=file_path,
        )
        return normalize_python_structure(extracted)

    @staticmethod
    def _extract_cpp(
        source_code: str,
        file_path: str,
    ) -> CodeStructure:
        extracted = parse_cpp_source(
            source_code,
            file_path=file_path,
        )
        return normalize_cpp_structure(extracted)

    @staticmethod
    def _extract_java(
        source_code: str,
        file_path: str,
    ) -> CodeStructure:
        extracted = parse_java_source(
            source_code,
            file_path=file_path,
        )
        return normalize_java_structure(extracted)

    @staticmethod
    def _extract_javascript(
        source_code: str,
        file_path: str,
    ) -> CodeStructure:
        extracted = parse_javascript_source(
            source_code,
            file_path=file_path,
        )
        return normalize_javascript_structure(extracted)

    @staticmethod
    def _extract_typescript(
        source_code: str,
        file_path: str,
    ) -> CodeStructure:
        is_tsx = Path(file_path).suffix.lower() == ".tsx"

        extracted = parse_typescript_source(
            source_code,
            file_path=file_path,
            tsx=is_tsx,
        )
        return normalize_typescript_structure(extracted)
