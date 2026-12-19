
from pydantic import BaseModel


class ImpactFunction(BaseModel):
    graph_id: str
    name: str
    qualified_name: str
    file_path: str
    start_line: int | None = None
    end_line: int | None = None


class ImpactCallSite(BaseModel):
    call_site_id: str
    caller_name: str
    function_name: str
    source_file: str
    target_file: str
    line: int | None = None
    call_type: str | None = None
    expression: str | None = None


class ImpactCallChain(BaseModel):
    depth: int
    functions: list[ImpactFunction]
    call_sites: list[ImpactCallSite]


class ImpactAnalysisSummary(BaseModel):
    direct_callers: int
    indirect_callers: int
    total_unique_callers: int
    total_call_paths: int
    max_depth: int


class ImpactAnalysisResponse(BaseModel):
    target: ImpactFunction
    summary: ImpactAnalysisSummary
    direct_callers: list[ImpactFunction]
    indirect_callers: list[ImpactFunction]
    call_chains: list[ImpactCallChain]
