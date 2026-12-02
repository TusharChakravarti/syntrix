from datetime import datetime
from pydantic import BaseModel,ConfigDict


class  GitHubInstallationResponse(BaseModel):
    id:int
    installation_id:int
    organization_id:int
    account_login:str
    account_type:str
    created_at:datetime

    model_config = ConfigDict(from_attributes=True)

