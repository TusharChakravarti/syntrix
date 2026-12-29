from datetime import datetime
from typing import Any, TYPE_CHECKING

from sqlalchemy import (
    String,
    Integer,
    DateTime,
    ForeignKey,
    JSON,
    Text,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.repository_file import RepositoryFile
    from app.models.code_symbol import CodeSymbol
    from app.models.code_embedding import CodeEmbedding

class CodeChunk(Base):
    __tablename__ = "code_chunks"

    __table_args__ = (
        UniqueConstraint(
            "file_id",
            "chunk_index",
            name="uq_code_chunk_file_index",
        ),
        Index(
            "ix_code_chunk_symbol_id",
            "symbol_id",
        ),
        Index(
            "ix_code_chunk_content_hash",
            "content_hash",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    file_id: Mapped[int] = mapped_column(
        ForeignKey("repository_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Nullable for file-level chunks that don't map to one declaration.
    symbol_id: Mapped[int | None] = mapped_column(
        ForeignKey("code_symbols.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Ordering of chunks within a file.
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    start_line: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    end_line: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    token_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    # e.g. symbol, class_context, file_context
    chunk_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="symbol",
    )

    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    file: Mapped["RepositoryFile"] = relationship(
        back_populates="code_chunks",
    )

    symbol: Mapped["CodeSymbol | None"] = relationship(
        back_populates="chunks",
    )

    embeddings: Mapped[list["CodeEmbedding"]] = relationship(
        back_populates="chunk",
        cascade="all, delete-orphan",
    )