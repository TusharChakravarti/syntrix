from datetime import datetime
from typing import Any, TYPE_CHECKING

from sqlalchemy import (
    String,
    Integer,
    DateTime,
    ForeignKey,
    JSON,
    UniqueConstraint,
    Index,
    func,
)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


if TYPE_CHECKING:
    from app.models.repository_file import RepositoryFile
    from app.models.code_chunk import CodeChunk


class CodeSymbol(Base):
    __tablename__ = "code_symbols"

    __table_args__ = (
        UniqueConstraint(
            "file_id",
            "graph_id",
            name="uq_code_symbol_file_graph",
        ),
        Index(
            "ix_code_symbol_qualified_name",
            "qualified_name",
        ),
        Index(
            "ix_code_symbol_name",
            "name",
        ),
        Index(
            "ix_code_symbol_type",
            "symbol_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    file_id: Mapped[int] = mapped_column(
        ForeignKey("repository_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Corresponding Neo4j declaration node identifier.
    graph_id: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    qualified_name: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )

    # class, function, method
    symbol_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # Self-reference: methods can belong to classes,
    # nested declarations can belong to parent declarations.
    parent_symbol_id: Mapped[int | None] = mapped_column(
        ForeignKey("code_symbols.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    start_line: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    end_line: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    start_byte: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    end_byte: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    # Additional Tree-sitter declaration information:
    # parameters, decorators, modifiers, return type, etc.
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
        back_populates="code_symbols",
    )

    parent: Mapped["CodeSymbol | None"] = relationship(
        "CodeSymbol",
        remote_side="CodeSymbol.id",
        back_populates="children",
    )

    children: Mapped[list["CodeSymbol"]] = relationship(
        "CodeSymbol",
        back_populates="parent",
        cascade="all, delete-orphan",
    )

    chunks: Mapped[list["CodeChunk"]] = relationship(
        back_populates="symbol",
    )