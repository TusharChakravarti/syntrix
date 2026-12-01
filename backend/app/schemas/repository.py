from pydantic import BaseModel,ConfigDict,Field
from datetime import datetime
class RepositoryResponse(BaseModel):
    id:int
    organization_id:int
    github_repo_id:int
    name:str
    full_name: str
    html_url:str
    clone_url:str
    default_branch:str
    is_private:bool
    created_at:datetime

    model_config = ConfigDict(from_attributes=True)

class RepositoryImportRequest(BaseModel):
    github_repo_ids:list[int] = Field(min_length=1)


