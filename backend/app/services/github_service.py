import jwt
import time
from pathlib import Path
import httpx
from app.core.config import settings
import base64
import binascii
from urllib.parse import quote

def create_github_jwt() ->str:
    private_key_path = Path(settings.github_private_key_path)

    if not private_key_path.is_absolute():
        private_key_path = Path.cwd() / private_key_path

    private_key  = private_key_path.read_text(encoding="utf-8")
    now = int(time.time())

    payload = {
        "iat":now - 60,
        "exp":now+(10*60),
        "iss":str(settings.github_app_id)
    }

    token = jwt.encode(
        payload,
        private_key,
        algorithm="RS256"
    )

    return token

async def get_github_installations():
    token = create_github_jwt()

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept":"application/vnd.github+json"
    }

    async with httpx.AsyncClient() as client:
        response = await client.get(
            "https://api.github.com/app/installations",
            headers=headers
        )

    response.raise_for_status()

    return response.json()

async def create_installation_access_token(installation_id:int) -> str:
    token = create_github_jwt()

    headers = {
        "Authorization":f"Bearer {token}",
        "Accept":"application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"

    }
    async with httpx.AsyncClient() as client:
        response = await client.post(f"https://api.github.com/app/installations/{installation_id}/access_tokens",
         headers = headers
        )

    response.raise_for_status()

    return response.json()["token"]

async def get_installation_repositories(installation_id:int):
    access_token = await create_installation_access_token(installation_id)

    headers = {
        "Authorization":f"Bearer {access_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"

    }

    async with httpx.AsyncClient() as client:
        response = await client.get( "https://api.github.com/installation/repositories",
          headers = headers )
    response.raise_for_status()
    return response.json()["repositories"]

async def get_repository_branches(
        owner:str,
        repo:str,
        access_token:str
):
    headers = {
         "Authorization":f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"
    }

    branches = []
    async with httpx.AsyncClient() as client:
        page = 1

        while True:
            response = await client.get(f"https://api.github.com/repos/{owner}/{repo}/branches",
                headers=headers,
             params={
                 "per_page":100,
                 "page":page
             }

                                        )

            response.raise_for_status()

            data = response.json()

            if not data:
                break

            branches.extend(data)
            page+=1

    return branches


async def get_repository_branch_commit(
    owner: str,
    repo: str,
    branch: str,
    access_token: str
) -> dict:
    """
    Retrieve branch information, including its latest commit
    and the commit's Git tree SHA.
    """

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }

    encoded_branch = quote(branch, safe="")

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/branches/{encoded_branch}",
            headers=headers
        )

    response.raise_for_status()
    return response.json()


async def get_repository_tree(
    owner: str,
    repo: str,
    tree_sha: str,
    access_token: str
) -> dict:
    """
    Retrieve the complete recursive Git tree for a commit.
    """

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/git/trees/{tree_sha}",
            headers=headers,
            params={"recursive": "1"}
        )

    response.raise_for_status()
    return response.json()




async def get_file_content(
    owner: str,
    repo: str,
    blob_sha: str,
    access_token: str
) -> str:
    """
    Download a GitHub file using its blob SHA
    and return decoded UTF-8 source code.
    """

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/git/blobs/{blob_sha}",
            headers=headers
        )

    response.raise_for_status()

    blob = response.json()

    if blob.get("encoding") != "base64":
        raise ValueError(
            f"Unsupported GitHub blob encoding: {blob.get('encoding')}"
        )

    try:
        encoded_content = blob["content"]
        decoded_bytes = base64.b64decode(
            encoded_content,
            validate=False
        )

        source_code = decoded_bytes.decode("utf-8")

    except (KeyError, binascii.Error, UnicodeDecodeError) as error:
        raise ValueError(
            f"Unable to decode GitHub blob {blob_sha}"
        ) from error

    return source_code





    



    


        