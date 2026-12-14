from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.excecoes import DadosInvalidos
from app.models import StatusOcorrencia, Usuario
from app.repositories.ocorrencia import OcorrenciaRepositorio
from app.schemas.indicadores import (
    IndicadoresSaida,
    ProblemaMaisReportado,
    QuantidadePorBairro,
    QuantidadePorCategoria,
)
from app.schemas.ocorrencia import dias_em_aberto
from app.services.permissoes import exigir_gestor
from app.services.termometro import NIVEIS, calcular, faixas

LIMITE_RANKING = 10


class IndicadoresServico:
    def __init__(self, db: Session):
        self.ocorrencias = OcorrenciaRepositorio(db)

    def calcular(
        self, usuario: Usuario, data_inicio: date | None = None, data_fim: date | None = None
    ) -> IndicadoresSaida:
        exigir_gestor(usuario)
        if data_inicio and data_fim and data_inicio > data_fim:
            raise DadosInvalidos("data_inicio não pode ser posterior a data_fim.", "PERIODO_INVALIDO")

        # data_fim é inclusiva: o período vai até o fim daquele dia (UTC).
        inicio = datetime.combine(data_inicio, time.min, timezone.utc) if data_inicio else None
        fim = (
            datetime.combine(data_fim + timedelta(days=1), time.min, timezone.utc)
            if data_fim
            else None
        )

        total = self.ocorrencias.contar(inicio, fim)
        contagem_status = self.ocorrencias.contar_por_status(inicio, fim)
        por_status = {status: contagem_status.get(status, 0) for status in StatusOcorrencia}
        resolvidas = por_status[StatusOcorrencia.RESOLVIDA]
        segundos = self.ocorrencias.tempo_medio_resolucao_segundos(inicio, fim)
        total_reportes = self.ocorrencias.contar_reportes(inicio, fim)
        por_faixa = self.ocorrencias.contar_por_faixa(faixas(), inicio, fim)

        return IndicadoresSaida(
            total_ocorrencias=total,
            por_status=por_status,
            por_categoria=[
                QuantidadePorCategoria(categoria_id=categoria_id, nome=nome, quantidade=quantidade)
                for categoria_id, nome, quantidade in self.ocorrencias.contar_agrupado_por_categoria(
                    inicio, fim
                )
            ],
            por_bairro=[
                QuantidadePorBairro(bairro=bairro, quantidade=quantidade)
                for bairro, quantidade in self.ocorrencias.contar_agrupado_por_bairro(inicio, fim)
            ],
            taxa_resolucao=round(resolvidas / total * 100, 2) if total else 0.0,
            tempo_medio_resolucao_horas=round(segundos / 3600, 2) if segundos is not None else None,
            total_reportes=total_reportes,
            media_reportes_por_problema=round(total_reportes / total, 2) if total else 0.0,
            por_nivel_termometro={nivel: por_faixa.get(i, 0) for i, nivel in enumerate(NIVEIS)},
            top_problemas_abertos=[
                ProblemaMaisReportado(
                    id=ocorrencia.id,
                    titulo=ocorrencia.titulo,
                    bairro=ocorrencia.bairro,
                    status=ocorrencia.status,
                    total_reportes=quantidade,
                    nivel_termometro=calcular(quantidade).nivel,
                    dias_em_aberto=dias_em_aberto(ocorrencia),
                )
                for ocorrencia, quantidade in self.ocorrencias.mais_reportadas_abertas(
                    LIMITE_RANKING, inicio, fim
                )
            ],
            top_bairros_por_reportes=[
                QuantidadePorBairro(bairro=bairro, quantidade=quantidade)
                for bairro, quantidade in self.ocorrencias.bairros_por_reportes(
                    LIMITE_RANKING, inicio, fim
                )
            ],
        )
