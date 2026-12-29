
from datetime import datetime
from typing import Any, TYPE_CHECKING
from sqlalchemy import Text
from sqlalchemy import (
    String,
    Integer,
    DateTime,
    ForeignKey,
    JSON,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.repository_ingestion import RepositoryIngestion
    from app.models.code_symbol import CodeSymbol
    from app.models.code_chunk import CodeChunk


class RepositoryFile(Base):
    __tablename__ = "repository_files"

    __table_args__ = (
        UniqueConstraint(
            "ingestion_id",
            "file_path",
            name="uq_repository_file_ingestion_path",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    ingestion_id: Mapped[int] = mapped_column(
        ForeignKey("repository_ingestions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    file_path: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )

    blob_sha: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    language: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    file_size: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    source_code: Mapped[str | None] = mapped_column(
    Text,
    nullable=True,
    )

    structure: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    ingestion: Mapped["RepositoryIngestion"] = relationship(
        back_populates="files",
    )

    code_symbols: Mapped[list["CodeSymbol"]] = relationship(
        back_populates="file",
        cascade="all, delete-orphan",
    )

    code_chunks: Mapped[list["CodeChunk"]] = relationship(
        back_populates="file",
        cascade="all, delete-orphan",
    )
