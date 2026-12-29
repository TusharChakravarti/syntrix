
from pathlib import PurePosixPath
from typing import Any
from app.services.github_service import (
    get_repository_branch_commit,
    get_repository_tree,
    get_file_content,
)
from app.services.language_dispatcher import LanguageDispatcher



SUPPORTED_EXTENSIONS = {
    ".py": "python",
    ".pyi": "python",

    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".hxx": "cpp",

    ".java": "java",

    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",

    ".ts": "typescript",
    ".tsx": "typescript",
}

IGNORED_DIRECTORIES = {
    ".git",
    ".idea",
    ".vscode",
    ".next",
    ".turbo",
    ".cache",
    "__pycache__",
    "node_modules",
    "venv",
    ".venv",
    "env",
    ".env",
    "dist",
    "build",
    "coverage",
    "vendor",
    "target",
    "out",
    "bin",
    "obj",
    "generated",
}

MAX_FILE_SIZE = 1_000_000  # 1 MB


def filter_supported_files(
    tree_response: dict[str, Any],
) -> list[dict[str, Any]]:
    """
    Filter a GitHub recursive tree response.

    Returns metadata for supported source files only.
    Does not download file contents.
    """

    if tree_response.get("truncated"):
        raise ValueError(
            "GitHub repository tree is truncated. "
            "Complete tree retrieval before filtering."
        )

    tree_entries = tree_response.get("tree", [])

    supported_files = []

    for entry in tree_entries:

        # We only want actual files.
        if entry.get("type") != "blob":
            continue

        # Ignore symbolic links.
        if entry.get("mode") == "120000":
            continue

        file_path = entry.get("path")

        if not file_path:
            continue

        path = PurePosixPath(file_path)

        # Ignore generated and dependency directories.
        if any(
            part.lower() in IGNORED_DIRECTORIES
            for part in path.parts
        ):
            continue

        extension = path.suffix.lower()

        language = SUPPORTED_EXTENSIONS.get(extension)

        if not language:
            continue

        # Ignore minified and generated files.
        filename = path.name.lower()

        if (
            filename.endswith(".min.js")
            or filename.endswith(".min.jsx")
            or filename.endswith(".min.ts")
            or filename.endswith(".min.tsx")
            or ".generated." in filename
        ):
            continue

        size = entry.get("size")

        if size is None or size > MAX_FILE_SIZE:
            continue

        blob_sha = entry.get("sha")

        if not blob_sha:
            continue

        supported_files.append({
            "path": file_path,
            "sha": blob_sha,
            "size": size,
            "language": language,
        })

    return sorted(
        supported_files,
        key=lambda file: file["path"]
    )


async def extract_repository_files(
    owner: str,
    repo: str,
    branch: str,
    access_token: str,
    dispatcher: LanguageDispatcher | None = None,
) -> dict:
    """
    Retrieve repository files from GitHub and extract
    their code structures using Tree-sitter.
    """

    if dispatcher is None:
        dispatcher = LanguageDispatcher()

    # 1. Retrieve the selected branch's latest commit.
    branch_data = await get_repository_branch_commit(
        owner,
        repo,
        branch,
        access_token,
    )

    commit_sha = branch_data["commit"]["sha"]
    tree_sha = branch_data["commit"]["commit"]["tree"]["sha"]

    # 2. Retrieve the repository's file tree.
    tree_response = await get_repository_tree(
        owner,
        repo,
        tree_sha,
        access_token,
    )

    # 3. Identify supported source files.
    source_files = filter_supported_files(tree_response)

    extracted_files = []
    failed_files = []

    # 4. Download and extract each supported file.
    for file in source_files:
        try:
            source_code = await get_file_content(
                owner,
                repo,
                file["sha"],
                access_token,
            )

            code_structure = dispatcher.extract(
                file_path=file["path"],
                source_code=source_code,
            )

            extracted_files.append({
                "path": file["path"],
                "sha": file["sha"],
                "language": file["language"],
                "size": file["size"],
                "source_code": source_code,
                "structure": code_structure,
            })

        except Exception as error:
            failed_files.append({
                "path": file["path"],
                "sha": file["sha"],
                "error": str(error),
            })

    return {
        "repository": f"{owner}/{repo}",
        "branch": branch,
        "commit_sha": commit_sha,
        "tree_sha": tree_sha,
        "total_files": len(source_files),
        "processed_files": len(extracted_files),
        "failed_files": len(failed_files),
        "files": extracted_files,
        "errors": failed_files,
    }
