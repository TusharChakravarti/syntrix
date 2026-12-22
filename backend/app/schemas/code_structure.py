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
    model_config = ConfigDict(extra="forbid")

    start_line: int
    end_line: int
    start_byte: int
    end_byte: int


class SyntaxErrorInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["error", "missing"]
    node_type: str
    start_line: int
    end_line: int
    start_byte: int
    end_byte: int


class ParameterInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    kind: Optional[str] = None
    annotation: Optional[str] = None
    default: Optional[str] = None
    required: Optional[bool] = None


class VariableInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    type: Optional[str] = None
    initializer: Optional[str] = None
    scope: Optional[str] = None

    start_line: Optional[int] = None
    end_line: Optional[int] = None
    start_byte: Optional[int] = None
    end_byte: Optional[int] = None

    metadata: dict[str, Any] = Field(default_factory=dict)


class FunctionInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    qualified_name: str
    is_async: bool = False
    decorators: list[str] = Field(default_factory=list)
    parameters: list[ParameterInfo] = Field(default_factory=list)
    local_variables: list[VariableInfo] = Field(default_factory=list)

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
    model_config = ConfigDict(extra="forbid")

    name: str
    qualified_name: str
    bases: list[str] = Field(default_factory=list)
    decorators: list[str] = Field(default_factory=list)
    fields: list[VariableInfo] = Field(default_factory=list)

    start_line: int
    end_line: int
    start_byte: int
    end_byte: int

    methods: list[FunctionInfo] = Field(default_factory=list)
    nested_classes: list[ClassInfo] = Field(default_factory=list)

    metadata: dict[str, Any] = Field(default_factory=dict)


class ImportInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    name: Optional[str] = None
    alias: Optional[str] = None
    module: Optional[str] = None
    imports: list[dict[str, Any]] = Field(default_factory=list)
    is_relative: bool = False
    is_type_only: bool = False

    start_line: int
    end_line: int

    metadata: dict[str, Any] = Field(default_factory=dict)


class ExportInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    kind: Optional[str] = None
    alias: Optional[str] = None
    module: Optional[str] = None
    is_default: bool = False
    is_reexport: bool = False
    is_type_only: bool = False

    start_line: Optional[int] = None
    end_line: Optional[int] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class FunctionCallInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    function: Optional[str] = None
    object: Optional[str] = None
    call_type: str = "unknown"
    expression: Optional[str] = None
    caller: Optional[str] = None
    caller_scope: str | None = None
    arg_count: Optional[int] = None
    arg_hints: list[dict[str, Any]] = Field(default_factory=list)
    receiver_chain: list[dict[str, Any]] = Field(default_factory=list)
    enclosing_type: Optional[str] = None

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