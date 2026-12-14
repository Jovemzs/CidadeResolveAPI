from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, agora


class Auditoria(Base):
    """Trilha de ações sensíveis: logins, bloqueios e tudo o que o gestor muda.

    Só recebe inserções. Nunca guarda senha, token, CPF ou código de verificação.
    """

    __tablename__ = "auditoria"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Nulo quando a ação não tem usuário identificado (ex.: login com e-mail inexistente).
    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id", ondelete="SET NULL"), index=True
    )
    acao: Mapped[str] = mapped_column(String(40), index=True)
    alvo_tipo: Mapped[str | None] = mapped_column(String(30))
    alvo_id: Mapped[int | None] = mapped_column()
    detalhes: Mapped[dict | None] = mapped_column(JSONB)
    ip: Mapped[str | None] = mapped_column(String(45))
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, server_default=func.now(), index=True
    )
