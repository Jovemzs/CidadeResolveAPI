from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencias import UsuarioAtual, obter_auditoria_servico
from app.schemas.auditoria import AuditoriaSaida, PaginaAuditoria
from app.services.auditoria import AuditoriaServico

router = APIRouter(prefix="/auditoria", tags=["Auditoria"])


@router.get("", response_model=PaginaAuditoria, summary="Trilha de auditoria, mais recentes primeiro (gestor)")
def listar(
    usuario: UsuarioAtual,
    servico: Annotated[AuditoriaServico, Depends(obter_auditoria_servico)],
    acao: Annotated[str | None, Query(description="Ex.: LOGIN_FALHOU, STATUS_ALTERADO")] = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
    tamanho: Annotated[int, Query(ge=1, le=100)] = 50,
):
    itens, total = servico.listar(usuario, acao, pagina, tamanho)
    return PaginaAuditoria(
        itens=[AuditoriaSaida.model_validate(item) for item in itens],
        total=total,
        pagina=pagina,
        tamanho=tamanho,
    )
