from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CodigoVerificacao, Usuario


class UsuarioRepositorio:
    def __init__(self, db: Session):
        self.db = db

    def obter(self, usuario_id: int) -> Usuario | None:
        return self.db.get(Usuario, usuario_id)

    def obter_por_email(self, email: str) -> Usuario | None:
        return self.db.scalar(select(Usuario).where(func.lower(Usuario.email) == email.lower()))

    def obter_por_cpf_hash(self, cpf_hash: str) -> Usuario | None:
        return self.db.scalar(select(Usuario).where(Usuario.cpf_hash == cpf_hash))

    def obter_por_telefone(self, telefone: str) -> Usuario | None:
        return self.db.scalar(select(Usuario).where(Usuario.telefone == telefone))

    def travar(self, usuario_id: int) -> None:
        """Trava a linha do usuário até o fim da transação (serializa ações do mesmo usuário)."""
        self.db.execute(select(Usuario.id).where(Usuario.id == usuario_id).with_for_update())

    def adicionar(self, usuario: Usuario) -> Usuario:
        self.db.add(usuario)
        self.db.flush()
        return usuario


class CodigoVerificacaoRepositorio:
    def __init__(self, db: Session):
        self.db = db

    def ultimo(self, usuario_id: int) -> CodigoVerificacao | None:
        consulta = (
            select(CodigoVerificacao)
            .where(CodigoVerificacao.usuario_id == usuario_id)
            .order_by(CodigoVerificacao.id.desc())
            .limit(1)
        )
        return self.db.scalar(consulta)

    def encerrar_abertos(self, usuario_id: int, quando) -> None:
        for codigo in self.db.scalars(
            select(CodigoVerificacao).where(
                CodigoVerificacao.usuario_id == usuario_id, CodigoVerificacao.encerrado_em.is_(None)
            )
        ):
            codigo.encerrado_em = quando

    def adicionar(self, codigo: CodigoVerificacao) -> CodigoVerificacao:
        self.db.add(codigo)
        self.db.flush()
        return codigo
