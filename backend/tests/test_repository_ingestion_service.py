
import pytest

from app.services import repository_file_service


class FakeDispatcher:
    def extract(self, file_path: str, source_code: str):
        if "broken" in file_path:
            raise ValueError("Unable to parse source")

        return {
            "file_path": file_path,
            "source_code": source_code,
            "has_syntax_errors": False,
        }


@pytest.fixture
def mock_github_api(monkeypatch):
    async def fake_branch(owner, repo, branch, access_token):
        return {
            "commit": {
                "sha": "commit123",
                "commit": {
                    "tree": {"sha": "tree123"}
                },
            }
        }

    async def fake_tree(owner, repo, tree_sha, access_token):
        return {
            "truncated": False,
            "tree": [
                {
                    "path": "app/main.py",
                    "type": "blob",
                    "sha": "blob_python",
                    "size": 100,
                },
                {
                    "path": "src/main.cpp",
                    "type": "blob",
                    "sha": "blob_cpp",
                    "size": 200,
                },
                {
                    "path": "src/broken.java",
                    "type": "blob",
                    "sha": "blob_broken",
                    "size": 150,
                },
            ],
        }

    async def fake_content(owner, repo, blob_sha, access_token):
        contents = {
            "blob_python": "def main(): pass",
            "blob_cpp": "int main() {}",
            "blob_broken": "invalid source",
        }
        return contents[blob_sha]

    monkeypatch.setattr(
        repository_file_service,
        "get_repository_branch_commit",
        fake_branch,
    )
    monkeypatch.setattr(
        repository_file_service,
        "get_repository_tree",
        fake_tree,
    )
    monkeypatch.setattr(
        repository_file_service,
        "get_file_content",
        fake_content,
    )


@pytest.mark.asyncio
async def test_extract_repository_files_success(
    mock_github_api,
):
    result = await repository_file_service.extract_repository_files(
        owner="test-owner",
        repo="test-repo",
        branch="main",
        access_token="fake-token",
        dispatcher=FakeDispatcher(),
    )

    assert result["repository"] == "test-owner/test-repo"
    assert result["branch"] == "main"
    assert result["commit_sha"] == "commit123"
    assert result["tree_sha"] == "tree123"

    assert result["total_files"] == 3
    assert result["processed_files"] == 2
    assert result["failed_files"] == 1

    assert len(result["files"]) == 2
    assert len(result["errors"]) == 1


@pytest.mark.asyncio
async def test_extract_repository_files_supports_multiple_languages(
    mock_github_api,
):
    result = await repository_file_service.extract_repository_files(
        owner="test-owner",
        repo="test-repo",
        branch="main",
        access_token="fake-token",
        dispatcher=FakeDispatcher(),
    )

    extracted_languages = {
        file["language"] for file in result["files"]
    }

    assert extracted_languages == {"python", "cpp"}

    extracted_paths = {
        file["path"] for file in result["files"]
    }

    assert extracted_paths == {
        "app/main.py",
        "src/main.cpp",
    }


@pytest.mark.asyncio
async def test_one_file_failure_does_not_stop_other_files(
    mock_github_api,
):
    result = await repository_file_service.extract_repository_files(
        owner="test-owner",
        repo="test-repo",
        branch="main",
        access_token="fake-token",
        dispatcher=FakeDispatcher(),
    )

    successful_paths = {
        file["path"] for file in result["files"]
    }

    assert "app/main.py" in successful_paths
    assert "src/main.cpp" in successful_paths

    assert result["errors"][0]["path"] == "src/broken.java"
    assert "Unable to parse source" in result["errors"][0]["error"]
