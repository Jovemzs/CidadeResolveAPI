from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.dependencias import UsuarioAtual, obter_reporte_servico
from app.routers.arquivos import resposta_arquivo_privado
from app.services.reporte import ReporteServico

router = APIRouter(prefix="/fotos", tags=["Reportes"])

Servico = Annotated[ReporteServico, Depends(obter_reporte_servico)]


@router.get("/{foto_id}/arquivo", summary="Arquivo da foto (autor do reporte ou gestor)")
def arquivo(foto_id: int, usuario: UsuarioAtual, servico: Servico):
    return resposta_arquivo_privado(*servico.arquivo_foto(foto_id, usuario))


@router.delete(
    "/{foto_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Exclui foto do meu reporte (sem deixá-lo sem fotos)",
)
def excluir(foto_id: int, usuario: UsuarioAtual, servico: Servico):
    servico.excluir_foto(foto_id, usuario)
