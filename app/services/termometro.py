"""Termômetro de pressão popular: em que faixa está um problema, pelo número de reportes.

As faixas são por pressão ABSOLUTA (padrão 50, 100, 200): num bairro de ~600 moradores,
15 reportes não indicam pressão real; acima de 200, sim. Ver docs/v2/decisoes.md.
"""

from dataclasses import dataclass
from enum import Enum

from app.core.config import obter_configuracoes


class NivelTermometro(str, Enum):
    VERDE = "VERDE"
    AMARELO = "AMARELO"
    LARANJA = "LARANJA"
    VERMELHO = "VERMELHO"


NIVEIS = list(NivelTermometro)


@dataclass(frozen=True)
class Termometro:
    nivel: NivelTermometro
    total: int
    proximo_limite: int | None
    percentual_ate_vermelho: float


def faixas() -> tuple[int, int, int]:
    return obter_configuracoes().faixas_termometro


def calcular(total: int, limites: tuple[int, int, int] | None = None) -> Termometro:
    limites = limites or faixas()
    indice = sum(1 for limite in limites if total >= limite)
    proximo = limites[indice] if indice < len(limites) else None
    percentual = round(min(total / limites[-1], 1) * 100, 1)
    return Termometro(NIVEIS[indice], total, proximo, percentual)


def intervalo(nivel: NivelTermometro, limites: tuple[int, int, int] | None = None) -> tuple[int, int | None]:
    """Total mínimo (inclusive) e máximo (exclusivo, None = sem teto) de um nível."""
    limites = limites or faixas()
    bordas = (0, *limites, None)
    indice = NIVEIS.index(nivel)
    return bordas[indice], bordas[indice + 1]
