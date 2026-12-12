
import pytest

from app.services.dependency_resolver.file_index import (
    build_file_index,
    normalize_file_path,
)


def create_file(path, language="javascript", structure=None):
    return {
        "file_path": path,
        "language": language,
        "structure": structure or {
            "language": language,
            "functions": [],
            "classes": [],
            "imports": [],
            "exports": [],
            "function_calls": [],
        },
    }


def test_builds_file_index():
    files = [
        create_file("src/controllers/auth.js"),
        create_file("src/services/email.js"),
    ]

    index = build_file_index(files)

    assert index.total_files == 2
    assert index.get("src/controllers/auth.js") is not None
    assert index.get("src/services/email.js") is not None


def test_normalizes_file_paths():
    assert normalize_file_path(
        "./src/controllers/auth.js"
    ) == "src/controllers/auth.js"

    assert normalize_file_path(
        "src\\controllers\\auth.js"
    ) == "src/controllers/auth.js"


def test_finds_files_by_basename():
    files = [
        create_file("src/services/index.js"),
        create_file("src/controllers/index.js"),
        create_file("src/app.js"),
    ]

    index = build_file_index(files)

    matches = index.find_by_basename("index.js")

    assert len(matches) == 2

    paths = {file.file_path for file in matches}

    assert paths == {
        "src/services/index.js",
        "src/controllers/index.js",
    }


def test_finds_files_in_directory():
    files = [
        create_file("src/services/email.js"),
        create_file("src/services/auth.js"),
        create_file("src/controllers/user.js"),
    ]

    index = build_file_index(files)

    matches = index.files_in_directory("src/services")

    assert len(matches) == 2


def test_rejects_paths_outside_repository():
    assert normalize_file_path("../../secret.py") is None
    assert normalize_file_path("/absolute/path.py") is None


def test_rejects_duplicate_normalized_paths():
    files = [
        create_file("src/app.js"),
        create_file("./src/app.js"),
    ]

    with pytest.raises(ValueError, match="Duplicate"):
        build_file_index(files)


def test_get_returns_none_for_missing_file():
    index = build_file_index([
        create_file("src/app.js")
    ])

    assert index.get("src/missing.js") is None
