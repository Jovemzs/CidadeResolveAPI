from pydantic import BaseModel

from app.models import StatusOcorrencia
from app.services.termometro import NivelTermometro


class QuantidadePorCategoria(BaseModel):
    categoria_id: int
    nome: str
    quantidade: int


class QuantidadePorBairro(BaseModel):
    bairro: str
    quantidade: int


class ProblemaMaisReportado(BaseModel):
    id: int
    titulo: str
    bairro: str
    status: StatusOcorrencia
    total_reportes: int
    nivel_termometro: NivelTermometro
    dias_em_aberto: int


class IndicadoresSaida(BaseModel):
    total_ocorrencias: int
    por_status: dict[StatusOcorrencia, int]
    por_categoria: list[QuantidadePorCategoria]
    por_bairro: list[QuantidadePorBairro]
    taxa_resolucao: float
    tempo_medio_resolucao_horas: float | None
    total_reportes: int
    media_reportes_por_problema: float
    por_nivel_termometro: dict[NivelTermometro, int]
    top_problemas_abertos: list[ProblemaMaisReportado]
    top_bairros_por_reportes: list[QuantidadePorBairro]
