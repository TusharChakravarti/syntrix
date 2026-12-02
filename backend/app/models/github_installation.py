from datetime import datetime

from sqlalchemy import (
    BigInteger,
    String,
    DateTime,
    ForeignKey,
    func
)

from sqlalchemy.orm import Mapped,mapped_column,relationship

from typing import TYPE_CHECKING

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.organization import Organization

class  GitHubInstallation(Base):
    __tablename__ =  "github_installations"

    id:Mapped[int] = mapped_column(
        primary_key=True
    )
    installation_id:Mapped[int] =  mapped_column(
        BigInteger,
        unique=True,
        nullable=False
    )
    organization_id:Mapped[int] = mapped_column(
        ForeignKey("organizations.id",ondelete="CASCADE"),
        unique=True,
        nullable = False
    )
    account_login:Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )
    account_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )
    created_at:Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    organization:Mapped["Organization"] = relationship(
        back_populates="github_installation"
    )