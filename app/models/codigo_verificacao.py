from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, agora


class CodigoVerificacao(Base):
    """Código de 6 dígitos enviado por SMS. Guardado só como hash, de uso único."""

    __tablename__ = "codigo_verificacao"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="CASCADE"), index=True
    )
    codigo_hash: Mapped[str] = mapped_column(String(64))
    tentativas: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, server_default=func.now()
    )
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Preenchido quando o código é usado com sucesso ou invalidado (novo envio, tentativas esgotadas).
    encerrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
