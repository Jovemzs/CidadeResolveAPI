from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile, status

from app.core.dependencias import UsuarioAtual, obter_reporte_servico
from app.routers.arquivos import ler_upload
from app.schemas.ocorrencia import FotoSaida, MeuReporteSaida, ReporteAlteracao
from app.services.reporte import ReporteServico

router = APIRouter(prefix="/reportes", tags=["Reportes"])

Servico = Annotated[ReporteServico, Depends(obter_reporte_servico)]


@router.put(
    "/{reporte_id}", response_model=MeuReporteSaida, summary="Edita a descrição do meu reporte"
)
def alterar(reporte_id: int, dados: ReporteAlteracao, usuario: UsuarioAtual, servico: Servico):
    return MeuReporteSaida.de(servico.alterar(reporte_id, dados.descricao, usuario))


@router.delete(
    "/{reporte_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Exclui meu reporte (o único reporte leva o problema junto)",
)
def excluir(reporte_id: int, usuario: UsuarioAtual, servico: Servico):
    servico.excluir(reporte_id, usuario)


@router.post(
    "/{reporte_id}/fotos",
    response_model=FotoSaida,
    status_code=status.HTTP_201_CREATED,
    summary="Adiciona foto ao meu reporte (até 5)",
)
def adicionar_foto(
    reporte_id: int,
    usuario: UsuarioAtual,
    servico: Servico,
    arquivo: Annotated[UploadFile, File(description="Imagem JPEG, PNG ou WebP de até 5 MB")],
):
    return FotoSaida.de(servico.adicionar_foto(reporte_id, ler_upload(arquivo), usuario))
