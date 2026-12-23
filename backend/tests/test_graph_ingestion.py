# testing graph ingestion
from types import SimpleNamespace

from app.services.graph_ingestion import (
    _build_import_relationship_rows,
)


def test_java_import_relationship_uses_source_file_language():
    source_file = SimpleNamespace(
        id=101,
        file_path=(
            "src/test/java/org/springframework/samples/"
            "petclinic/service/EntityUtils.java"
        ),
        language="java",
        structure={"imports": []},
    )

    target_file = SimpleNamespace(
        id=102,
        file_path=(
            "src/main/java/org/springframework/samples/"
            "petclinic/model/BaseEntity.java"
        ),
        language="java",
        structure={"imports": []},
    )

    resolution = SimpleNamespace(
    status="resolved",
    source_file=source_file.file_path,
    module_file=target_file.file_path,
    start_line=20,
    end_line=20,
    module_specifier=(
        "org.springframework.samples.petclinic.model.BaseEntity"
    ),
    imported_name="BaseEntity",
    local_name="BaseEntity",
)

    import_index = SimpleNamespace(
        resolutions=[resolution],
    )

    relationships, stats = _build_import_relationship_rows(
        ingestion_id=25,
        repository_id=3,
        files=[source_file, target_file],
        import_index=import_index,
    )

    assert len(relationships) == 1
    assert stats["resolved_imports"] == 1
    assert stats["missing_import_endpoints"] == 0

    relationship = relationships[0]
    properties = relationship["properties"]

    assert properties["language"] == "java"
    assert properties["status"] == "resolved"

    assert properties["source_file"] == source_file.file_path
    assert properties["target_file"] == target_file.file_path

    assert properties["module_specifier"] == (
        "org.springframework.samples.petclinic.model.BaseEntity"
    )
    assert properties["imported_name"] == "BaseEntity"
    assert properties["local_name"] == "BaseEntity"
    assert properties["start_line"] == 20
    