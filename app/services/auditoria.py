from sqlalchemy.orm import Session

from app.models import Auditoria, Usuario
from app.repositories.auditoria import AuditoriaRepositorio
from app.services.permissoes import exigir_gestor


class AuditoriaServico:
    def __init__(self, db: Session):
        self.registros = AuditoriaRepositorio(db)

    def listar(
        self, usuario: Usuario, acao: str | None, pagina: int, tamanho: int
    ) -> tuple[list[Auditoria], int]:
        exigir_gestor(usuario)
        return self.registros.listar(acao, pagina, tamanho)
