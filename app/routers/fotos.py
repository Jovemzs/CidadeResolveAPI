from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.dependencias import UsuarioAtual, obter_foto_servico
from app.routers.arquivos import resposta_arquivo_privado
from app.services.foto import FotoServico

router = APIRouter(prefix="/fotos", tags=["Fotos"])

Servico = Annotated[FotoServico, Depends(obter_foto_servico)]


@router.get("/{foto_id}/arquivo", summary="Arquivo da foto (autor ou gestor)")
def arquivo(foto_id: int, usuario: UsuarioAtual, servico: Servico):
    return resposta_arquivo_privado(*servico.arquivo(foto_id, usuario))


@router.delete(
    "/{foto_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Exclui foto (dono ou gestor)"
)
def excluir(foto_id: int, usuario: UsuarioAtual, servico: Servico):
    servico.excluir(foto_id, usuario)
