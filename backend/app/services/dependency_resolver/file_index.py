
from __future__ import annotations

import posixpath

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any


@dataclass(frozen=True)
class IndexedFile:
    """Normalized representation of one repository file."""

    file_path: str
    language: str
    structure: dict[str, Any]

    @property
    def basename(self) -> str:
        return PurePosixPath(self.file_path).name

    @property
    def directory(self) -> str:
        parent = str(PurePosixPath(self.file_path).parent)
        return "" if parent == "." else parent


@dataclass
class FileIndex:
    """Lookup indexes for files belonging to one repository."""

    files_by_path: dict[str, IndexedFile] = field(default_factory=dict)

    files_by_basename: dict[str, list[IndexedFile]] = field(
        default_factory=lambda: defaultdict(list)
    )

    files_by_directory: dict[str, list[IndexedFile]] = field(
        default_factory=lambda: defaultdict(list)
    )

    def get(self, file_path: str) -> IndexedFile | None:
        """Find a file using its normalized repository path."""

        normalized_path = normalize_file_path(file_path)

        if normalized_path is None:
            return None

        return self.files_by_path.get(normalized_path)

    def find_by_basename(self, basename: str) -> list[IndexedFile]:
        """Find all files having the given filename."""

        return list(self.files_by_basename.get(basename, []))

    def files_in_directory(self, directory: str) -> list[IndexedFile]:
        """Find files directly inside a directory."""

        normalized_directory = normalize_directory_path(directory)

        return list(
            self.files_by_directory.get(normalized_directory, [])
        )

    @property
    def total_files(self) -> int:
        return len(self.files_by_path)


def _get_value(item: Any, key: str, default: Any = None) -> Any:
    """Read a value from either a dictionary or an ORM object."""

    if isinstance(item, Mapping):
        return item.get(key, default)

    return getattr(item, key, default)


def _structure_to_dict(structure: Any) -> dict[str, Any]:
    """Convert a Pydantic model or dictionary into a dictionary."""

    if isinstance(structure, dict):
        return structure

    if hasattr(structure, "model_dump"):
        return structure.model_dump(mode="json")

    raise TypeError(
        "File structure must be a dictionary or Pydantic model."
    )


def normalize_file_path(file_path: str) -> str | None:
    """
    Normalize a repository-relative file path.

    GitHub repository paths use forward slashes, regardless
    of the operating system running Syntrix.
    """

    if not isinstance(file_path, str) or not file_path:
        return None

    path = file_path.replace("\\", "/")

    if path.startswith("/"):
        return None

    normalized_path = posixpath.normpath(path)

    if normalized_path in ("", "."):
        return None

    # Prevent paths from escaping the repository root.
    if normalized_path == ".." or normalized_path.startswith("../"):
        return None

    return normalized_path


def normalize_directory_path(directory: str) -> str:
    """Normalize a repository-relative directory path."""

    if not directory or directory == ".":
        return ""

    normalized = normalize_file_path(directory)

    if normalized is None:
        raise ValueError(f"Invalid repository directory: {directory}")

    return normalized


def build_file_index(files: Iterable[Any]) -> FileIndex:
    """
    Build file lookup indexes from extracted repository files.

    Each item can be:
    - A RepositoryFile SQLAlchemy model.
    - A dictionary containing file_path, language and structure.
    """

    index = FileIndex()

    for file_record in files:
        original_path = _get_value(file_record, "file_path")

        normalized_path = normalize_file_path(original_path)

        if normalized_path is None:
            raise ValueError(
                f"Invalid repository file path: {original_path!r}"
            )

        if normalized_path in index.files_by_path:
            raise ValueError(
                f"Duplicate repository file path: {normalized_path}"
            )

        structure = _structure_to_dict(
            _get_value(file_record, "structure")
        )

        language = (
            _get_value(file_record, "language")     
            or structure.get("language")
        )

        if not language:
            raise ValueError(
                f"Missing language for repository file: {original_path}"
            )

        indexed_file = IndexedFile(
            file_path=normalized_path,
            language=language,
            structure=structure,
        )

        index.files_by_path[normalized_path] = indexed_file
        index.files_by_basename[indexed_file.basename].append(
            indexed_file
        )
        index.files_by_directory[indexed_file.directory].append(
            indexed_file
        )

    return index
