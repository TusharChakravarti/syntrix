from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    String,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pgvector.sqlalchemy import Vector

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.code_chunk import CodeChunk

EMBEDDING_DIMENSION = 1024

class CodeEmbedding(Base):
    __tablename__ = "code_embeddings"

    __table_args__ = (
        UniqueConstraint(
            "chunk_id",
            "model_name",
            name="uq_code_embedding_chunk_model",
        ),
        Index(
            "ix_code_embedding_model_name",
            "model_name",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    chunk_id: Mapped[int] = mapped_column(
        ForeignKey("code_chunks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    model_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    embedding: Mapped[list[float]] = mapped_column(
        Vector(EMBEDDING_DIMENSION),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    chunk: Mapped["CodeChunk"] = relationship(
        back_populates="embeddings",
    )