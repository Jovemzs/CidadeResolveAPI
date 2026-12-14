from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, agora
from app.models.usuario import Usuario


class Reporte(Base):
    """O relato de um cidadão sobre um problema.

    O UNIQUE (ocorrencia_id, usuario_id) é a garantia real de "um CPF, um reporte por
    problema": cada CPF tem uma única conta, e cada conta um único reporte por problema.
    """

    __tablename__ = "reporte"
    __table_args__ = (
        UniqueConstraint("ocorrencia_id", "usuario_id", name="uq_reporte_ocorrencia_usuario"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ocorrencia_id: Mapped[int] = mapped_column(
        ForeignKey("ocorrencia.id", ondelete="CASCADE"), index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"), index=True
    )
    descricao: Mapped[str] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, server_default=func.now()
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, onupdate=agora, server_default=func.now()
    )

    ocorrencia: Mapped["Ocorrencia"] = relationship(back_populates="reportes")
    usuario: Mapped[Usuario] = relationship()
    fotos: Mapped[list["Foto"]] = relationship(
        back_populates="reporte",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Foto.id",
    )
