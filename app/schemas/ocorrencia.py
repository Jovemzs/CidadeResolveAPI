from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import Foto, HistoricoStatus, Ocorrencia, Reporte, StatusOcorrencia
from app.db.base import agora
from app.services.termometro import NivelTermometro, calcular

Titulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=120)]
DescricaoProblema = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=4000)]
DescricaoReporte = Annotated[str, StringConstraints(strip_whitespace=True, min_length=20, max_length=4000)]
Endereco = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Bairro = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


# ---------- Entradas ----------


class OcorrenciaCriacao(BaseModel):
    """Novo problema com o primeiro reporte (multipart). A descrição vira a do primeiro reporte."""

    titulo: Titulo
    descricao: DescricaoReporte
    categoria_id: int
    endereco: Endereco
    bairro: Bairro
    latitude: Latitude
    longitude: Longitude
    forcar_nova: bool = False


class ReporteCriacao(BaseModel):
    descricao: DescricaoReporte


class ReporteAlteracao(BaseModel):
    descricao: DescricaoReporte


class OcorrenciaAlteracao(BaseModel):
    """Edição do problema pelo gestor."""

    titulo: Titulo
    descricao: DescricaoProblema
    categoria_id: int
    endereco: Endereco
    bairro: Bairro
    latitude: Latitude
    longitude: Longitude


class StatusEntrada(BaseModel):
    status: StatusOcorrencia
    comentario: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class MesclagemEntrada(BaseModel):
    origem_id: int


# ---------- Saídas públicas (sem dados pessoais) ----------


class CategoriaResumo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str


class TermometroSaida(BaseModel):
    nivel: NivelTermometro
    total: int
    proximo_limite: int | None
    percentual_ate_vermelho: float


def dias_em_aberto(ocorrencia: Ocorrencia) -> int:
    """Dias desde a criação; para problema encerrado, quanto tempo ficou aberto."""
    fim = (ocorrencia.resolvido_em or ocorrencia.atualizado_em) if ocorrencia.finalizada else agora()
    return max((fim - ocorrencia.criado_em).days, 0)


class OcorrenciaSaida(BaseModel):
    """O problema como o público vê: sem autor, sem nomes, sem fotos, sem reportes."""

    id: int
    titulo: str
    descricao: str
    status: StatusOcorrencia
    categoria: CategoriaResumo
    endereco: str
    bairro: str
    latitude: float
    longitude: float
    criado_em: datetime
    atualizado_em: datetime
    resolvido_em: datetime | None
    total_reportes: int
    termometro: TermometroSaida
    dias_em_aberto: int
    # Só com token de cidadão; null para visitante e gestor.
    eu_reportei: bool | None = None

    @classmethod
    def de(cls, ocorrencia: Ocorrencia, total: int, eu_reportei: bool | None = None) -> "OcorrenciaSaida":
        termometro = calcular(total)
        return cls(
            id=ocorrencia.id,
            titulo=ocorrencia.titulo,
            descricao=ocorrencia.descricao,
            status=ocorrencia.status,
            categoria=CategoriaResumo.model_validate(ocorrencia.categoria),
            endereco=ocorrencia.endereco,
            bairro=ocorrencia.bairro,
            latitude=float(ocorrencia.latitude),
            longitude=float(ocorrencia.longitude),
            criado_em=ocorrencia.criado_em,
            atualizado_em=ocorrencia.atualizado_em,
            resolvido_em=ocorrencia.resolvido_em,
            total_reportes=total,
            termometro=TermometroSaida(**termometro.__dict__),
            dias_em_aberto=dias_em_aberto(ocorrencia),
            eu_reportei=eu_reportei,
        )


class ProximaSaida(OcorrenciaSaida):
    distancia_metros: float


class PaginaOcorrencias(BaseModel):
    itens: list[OcorrenciaSaida]
    total: int
    pagina: int
    tamanho: int


class HistoricoSaida(BaseModel):
    """Andamento público. Quem alterou aparece só como papel, nunca por nome ou e-mail."""

    id: int
    status_anterior: StatusOcorrencia | None
    status_novo: StatusOcorrencia
    comentario: str | None
    responsavel: str
    criado_em: datetime

    @classmethod
    def de(cls, registro: HistoricoStatus) -> "HistoricoSaida":
        return cls(
            id=registro.id,
            status_anterior=registro.status_anterior,
            status_novo=registro.status_novo,
            comentario=registro.comentario,
            responsavel="Equipe de gestão" if registro.alterado_por.eh_gestor else "Cidadão",
            criado_em=registro.criado_em,
        )


# ---------- Saídas privadas (dono do reporte ou gestor) ----------


class FotoSaida(BaseModel):
    id: int
    url: str
    tipo_conteudo: str
    tamanho_bytes: int
    criado_em: datetime

    @classmethod
    def de(cls, foto: Foto) -> "FotoSaida":
        return cls(
            id=foto.id,
            url=f"/api/v1/fotos/{foto.id}/arquivo",
            tipo_conteudo=foto.tipo_conteudo,
            tamanho_bytes=foto.tamanho_bytes,
            criado_em=foto.criado_em,
        )


class OcorrenciaResumo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    titulo: str
    status: StatusOcorrencia
    bairro: str


class MeuReporteSaida(BaseModel):
    id: int
    ocorrencia: OcorrenciaResumo
    descricao: str
    criado_em: datetime
    atualizado_em: datetime
    fotos: list[FotoSaida]
    # O autor edita e gerencia fotos só enquanto o problema estiver ABERTA.
    pode_editar: bool

    @classmethod
    def de(cls, reporte: Reporte) -> "MeuReporteSaida":
        return cls(
            id=reporte.id,
            ocorrencia=OcorrenciaResumo.model_validate(reporte.ocorrencia),
            descricao=reporte.descricao,
            criado_em=reporte.criado_em,
            atualizado_em=reporte.atualizado_em,
            fotos=[FotoSaida.de(foto) for foto in reporte.fotos],
            pode_editar=reporte.ocorrencia.status == StatusOcorrencia.ABERTA,
        )


def nome_abreviado(nome: str) -> str:
    """'Ana Cidadã Souza' vira 'Ana S.': o gestor identifica o relato sem expor o nome todo."""
    partes = nome.split()
    if len(partes) < 2:
        return partes[0] if partes else ""
    return f"{partes[0]} {partes[-1][0].upper()}."


class ReporteGestorSaida(BaseModel):
    id: int
    autor: str
    bairro_morador: str | None
    descricao: str
    criado_em: datetime
    fotos: list[FotoSaida]

    @classmethod
    def de(cls, reporte: Reporte) -> "ReporteGestorSaida":
        return cls(
            id=reporte.id,
            autor=nome_abreviado(reporte.usuario.nome),
            bairro_morador=reporte.usuario.bairro,
            descricao=reporte.descricao,
            criado_em=reporte.criado_em,
            fotos=[FotoSaida.de(foto) for foto in reporte.fotos],
        )
