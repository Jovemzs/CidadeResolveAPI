from datetime import datetime

from sqlalchemy import DateTime, Enum, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, agora
from app.models.enums import Papel


class Usuario(Base):
    """Cidadão ou gestor.

    CPF, telefone, endereço e foto podem ser nulos no banco só por causa do GESTOR
    (criado pela carga inicial). O serviço de cadastro exige todos para o CIDADAO.
    """

    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    senha_hash: Mapped[str] = mapped_column(Text)
    papel: Mapped[Papel] = mapped_column(
        Enum(Papel, name="papel"), default=Papel.CIDADAO, server_default=Papel.CIDADAO.value
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, server_default=func.now()
    )

    # CPF nunca em texto puro: hash para unicidade, cifrado para exibir mascarado.
    cpf_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    cpf_cifrado: Mapped[str | None] = mapped_column(Text)

    telefone: Mapped[str | None] = mapped_column(String(20), unique=True)  # E.164
    telefone_verificado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    cep: Mapped[str | None] = mapped_column(String(8))
    logradouro: Mapped[str | None] = mapped_column(String(255))
    numero: Mapped[str | None] = mapped_column(String(20))
    complemento: Mapped[str | None] = mapped_column(String(120))
    bairro: Mapped[str | None] = mapped_column(String(80))
    cidade: Mapped[str | None] = mapped_column(String(120))
    uf: Mapped[str | None] = mapped_column(String(2))

    foto_arquivo: Mapped[str | None] = mapped_column(String(255))
    foto_tipo_conteudo: Mapped[str | None] = mapped_column(String(50))

    # Base legal (LGPD): consentimento registrado no cadastro.
    aceite_termos_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Bloqueio temporário após falhas seguidas de login.
    falhas_login: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    bloqueado_ate: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def eh_gestor(self) -> bool:
        return self.papel == Papel.GESTOR

    @property
    def telefone_verificado(self) -> bool:
        return self.telefone_verificado_em is not None
