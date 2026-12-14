from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, UploadFile, status
from pydantic import Field

from app.core.dependencias import (
    UsuarioAtual,
    UsuarioOpcional,
    limitar_por_ip,
    limitar_por_usuario,
    obter_ocorrencia_servico,
)
from app.models import StatusOcorrencia
from app.repositories.ocorrencia import ORDENS
from app.routers.arquivos import ler_upload
from app.schemas.ocorrencia import (
    HistoricoSaida,
    MesclagemEntrada,
    MeuReporteSaida,
    OcorrenciaAlteracao,
    OcorrenciaCriacao,
    OcorrenciaSaida,
    PaginaOcorrencias,
    ProximaSaida,
    ReporteCriacao,
    ReporteGestorSaida,
    StatusEntrada,
)
from app.services.ocorrencia import OcorrenciaServico
from app.services.termometro import NivelTermometro

router = APIRouter(prefix="/ocorrencias", tags=["Problemas"])

Servico = Annotated[OcorrenciaServico, Depends(obter_ocorrencia_servico)]

# Criar problema e reportar: 30 por hora por pessoa, 60 a cada 10 minutos por IP.
LIMITES_DE_REPORTE = [
    limitar_por_usuario("reporte", 30, 3600),
    limitar_por_ip("reporte", 60, 600),
]

DESCRICAO_FOTOS = "De 1 a 5 imagens (JPEG, PNG ou WebP, até 5 MB cada), no campo 'arquivos'"


class OcorrenciaFormulario(OcorrenciaCriacao):
    arquivos: list[UploadFile] = Field(description=DESCRICAO_FOTOS)


class ReporteFormulario(ReporteCriacao):
    arquivos: list[UploadFile] = Field(description=DESCRICAO_FOTOS)


def saida(servico: OcorrenciaServico, usuario, ocorrencia, total: int) -> OcorrenciaSaida:
    reportadas = servico.reportadas_por(usuario, [ocorrencia.id])
    return OcorrenciaSaida.de(
        ocorrencia, total, None if reportadas is None else ocorrencia.id in reportadas
    )


@router.get("", response_model=PaginaOcorrencias, summary="Lista problemas com filtros e paginação")
def listar(
    servico: Servico,
    usuario: UsuarioOpcional,
    bairro: Annotated[str | None, Query(description="Não diferencia maiúsculas")] = None,
    categoria_id: int | None = None,
    status: StatusOcorrencia | None = None,
    nivel_termometro: NivelTermometro | None = None,
    ordem: Annotated[str, Query(pattern=f"^({'|'.join(ORDENS)})$")] = "recentes",
    minhas: Annotated[bool, Query(description="Só os que eu reportei (exige login)")] = False,
    pagina: Annotated[int, Query(ge=1)] = 1,
    tamanho: Annotated[int, Query(ge=1, le=100)] = 20,
):
    linhas, total = servico.listar(
        bairro=bairro,
        categoria_id=categoria_id,
        status=status,
        nivel_termometro=nivel_termometro,
        ordem=ordem,
        minhas=minhas,
        usuario=usuario,
        pagina=pagina,
        tamanho=tamanho,
    )
    reportadas = servico.reportadas_por(usuario, [o.id for o, _ in linhas])
    itens = [
        OcorrenciaSaida.de(o, n, None if reportadas is None else o.id in reportadas)
        for o, n in linhas
    ]
    return PaginaOcorrencias(itens=itens, total=total, pagina=pagina, tamanho=tamanho)


@router.get(
    "/proximas",
    response_model=list[ProximaSaida],
    summary="Problemas da mesma categoria perto de um ponto (público)",
)
def proximas(
    servico: Servico,
    usuario: UsuarioOpcional,
    latitude: Annotated[float, Query(ge=-90, le=90)],
    longitude: Annotated[float, Query(ge=-180, le=180)],
    categoria_id: int,
):
    linhas = servico.proximas(latitude, longitude, categoria_id)
    reportadas = servico.reportadas_por(usuario, [o.id for o, _, _ in linhas])
    return [
        ProximaSaida(
            **OcorrenciaSaida.de(o, n, None if reportadas is None else o.id in reportadas).model_dump(),
            distancia_metros=round(distancia, 1),
        )
        for o, distancia, n in linhas
    ]


@router.get("/{ocorrencia_id}", response_model=OcorrenciaSaida, summary="Detalha o problema")
def obter(ocorrencia_id: int, servico: Servico, usuario: UsuarioOpcional):
    return saida(servico, usuario, *servico.obter_com_total(ocorrencia_id))


@router.post(
    "",
    response_model=OcorrenciaSaida,
    status_code=status.HTTP_201_CREATED,
    summary="Cria problema com o primeiro reporte (multipart, cidadão verificado)",
    dependencies=LIMITES_DE_REPORTE,
)
def criar(dados: Annotated[OcorrenciaFormulario, Form()], usuario: UsuarioAtual, servico: Servico):
    ocorrencia = servico.criar(dados, [ler_upload(a) for a in dados.arquivos], usuario)
    return OcorrenciaSaida.de(ocorrencia, 1, True)


@router.put("/{ocorrencia_id}", response_model=OcorrenciaSaida, summary="Altera o problema (gestor)")
def alterar(
    ocorrencia_id: int, dados: OcorrenciaAlteracao, usuario: UsuarioAtual, servico: Servico
):
    servico.alterar(ocorrencia_id, dados, usuario)
    return saida(servico, usuario, *servico.obter_com_total(ocorrencia_id))


@router.delete(
    "/{ocorrencia_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Exclui o problema (gestor)"
)
def excluir(ocorrencia_id: int, usuario: UsuarioAtual, servico: Servico):
    servico.excluir(ocorrencia_id, usuario)


@router.patch(
    "/{ocorrencia_id}/status", response_model=OcorrenciaSaida, summary="Muda status (gestor)"
)
def mudar_status(ocorrencia_id: int, dados: StatusEntrada, usuario: UsuarioAtual, servico: Servico):
    servico.mudar_status(ocorrencia_id, dados, usuario)
    return saida(servico, usuario, *servico.obter_com_total(ocorrencia_id))


@router.get(
    "/{ocorrencia_id}/historico",
    response_model=list[HistoricoSaida],
    summary="Histórico de status (público, sem nomes)",
)
def historico(ocorrencia_id: int, servico: Servico):
    return [HistoricoSaida.de(registro) for registro in servico.historico(ocorrencia_id)]


@router.post(
    "/{ocorrencia_id}/reportes",
    response_model=MeuReporteSaida,
    status_code=status.HTTP_201_CREATED,
    summary="Reporta um problema que já existe (multipart, cidadão verificado)",
    dependencies=LIMITES_DE_REPORTE,
)
def reportar(
    ocorrencia_id: int,
    dados: Annotated[ReporteFormulario, Form()],
    usuario: UsuarioAtual,
    servico: Servico,
):
    reporte = servico.reportar(
        ocorrencia_id, dados.descricao, [ler_upload(a) for a in dados.arquivos], usuario
    )
    return MeuReporteSaida.de(servico.reportes.obter_do_usuario(reporte.id, usuario.id))


@router.get(
    "/{ocorrencia_id}/reportes",
    response_model=list[ReporteGestorSaida],
    summary="Reportes do problema, com fotos (gestor)",
)
def reportes(ocorrencia_id: int, usuario: UsuarioAtual, servico: Servico):
    return [ReporteGestorSaida.de(r) for r in servico.reportes_para_gestor(ocorrencia_id, usuario)]


@router.post(
    "/{ocorrencia_id}/mesclar",
    response_model=OcorrenciaSaida,
    summary="Junta outro problema (origem_id) a este (gestor)",
    description=(
        "Os reportes da origem passam para este problema e a origem é excluída. "
        "Quem reportou os dois continua contando uma vez só."
    ),
)
def mesclar(ocorrencia_id: int, dados: MesclagemEntrada, usuario: UsuarioAtual, servico: Servico):
    servico.mesclar(ocorrencia_id, dados.origem_id, usuario)
    return saida(servico, usuario, *servico.obter_com_total(ocorrencia_id))
