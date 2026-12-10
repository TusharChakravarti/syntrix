
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


SupportedLanguage = Literal[
    "python",
    "cpp",
    "java",
    "javascript",
    "typescript",
]


class SourceRange(BaseModel):
    start_line: int
    end_line: int
    start_byte: int
    end_byte: int


class SyntaxErrorInfo(BaseModel):
    type: Literal["error", "missing"]
    node_type: str
    start_line: int
    end_line: int
    start_byte: int
    end_byte: int


class ParameterInfo(BaseModel):
    name: str
    kind: Optional[str] = None
    annotation: Optional[str] = None
    default: Optional[str] = None
    required: Optional[bool] = None


class FunctionInfo(BaseModel):
    name: str
    qualified_name: str
    is_async: bool = False
    decorators: list[str] = Field(default_factory=list)
    parameters: list[ParameterInfo] = Field(default_factory=list)

    start_line: int
    end_line: int
    start_byte: int
    end_byte: int

    nested_functions: list[FunctionInfo] = Field(default_factory=list)
    local_classes: list[ClassInfo] = Field(default_factory=list)

    # method, constructor, or other language-specific classification
    type: Optional[str] = None

    metadata: dict[str, Any] = Field(default_factory=dict)


class ClassInfo(BaseModel):
    name: str
    qualified_name: str
    bases: list[str] = Field(default_factory=list)
    decorators: list[str] = Field(default_factory=list)

    start_line: int
    end_line: int
    start_byte: int
    end_byte: int

    methods: list[FunctionInfo] = Field(default_factory=list)
    nested_classes: list[ClassInfo] = Field(default_factory=list)

    metadata: dict[str, Any] = Field(default_factory=dict)


class ImportInfo(BaseModel):
    type: str
    name: Optional[str] = None
    alias: Optional[str] = None
    module: Optional[str] = None
    imports: list[dict[str, Any]] = Field(default_factory=list)

    start_line: int
    end_line: int

    metadata: dict[str, Any] = Field(default_factory=dict)


class ExportInfo(BaseModel):
    name: str
    kind: Optional[str] = None
    alias: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class FunctionCallInfo(BaseModel):
    function: Optional[str] = None
    object: Optional[str] = None
    call_type: str = "unknown"
    expression: Optional[str] = None
    caller: Optional[str] = None

    line: int
    start_byte: int
    end_byte: int

    metadata: dict[str, Any] = Field(default_factory=dict)


class CodeStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"

    file_path: Optional[str] = None
    language: SupportedLanguage

    has_syntax_errors: bool = False
    syntax_errors: list[SyntaxErrorInfo] = Field(default_factory=list)

    functions: list[FunctionInfo] = Field(default_factory=list)
    classes: list[ClassInfo] = Field(default_factory=list)
    imports: list[ImportInfo] = Field(default_factory=list)
    exports: list[ExportInfo] = Field(default_factory=list)
    function_calls: list[FunctionCallInfo] = Field(default_factory=list)

    metadata: dict[str, Any] = Field(default_factory=dict)
