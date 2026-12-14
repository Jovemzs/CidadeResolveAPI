from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Auditoria


class AuditoriaRepositorio:
    def __init__(self, db: Session):
        self.db = db

    def registrar(
        self,
        acao: str,
        usuario_id: int | None = None,
        alvo_tipo: str | None = None,
        alvo_id: int | None = None,
        detalhes: dict | None = None,
        ip: str | None = None,
    ) -> Auditoria:
        """Adiciona à sessão atual: entra no banco junto com a ação, no mesmo commit."""
        registro = Auditoria(
            acao=acao,
            usuario_id=usuario_id,
            alvo_tipo=alvo_tipo,
            alvo_id=alvo_id,
            detalhes=detalhes,
            ip=ip,
        )
        self.db.add(registro)
        return registro

    def listar(self, acao: str | None, pagina: int, tamanho: int) -> tuple[list[Auditoria], int]:
        consulta = select(Auditoria)
        if acao:
            consulta = consulta.where(Auditoria.acao == acao)
        total = self.db.scalar(select(func.count()).select_from(consulta.subquery())) or 0
        itens = self.db.scalars(
            consulta.order_by(Auditoria.criado_em.desc(), Auditoria.id.desc())
            .offset((pagina - 1) * tamanho)
            .limit(tamanho)
        ).all()
        return list(itens), total
