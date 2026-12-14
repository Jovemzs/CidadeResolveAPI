import pytest

from app.services.termometro import NivelTermometro, calcular, intervalo

FAIXAS = (50, 100, 200)


@pytest.mark.parametrize(
    "total,nivel,proximo,percentual",
    [
        (0, "VERDE", 50, 0.0),
        (1, "VERDE", 50, 0.5),
        (49, "VERDE", 50, 24.5),
        (50, "AMARELO", 100, 25.0),
        (99, "AMARELO", 100, 49.5),
        (100, "LARANJA", 200, 50.0),
        (199, "LARANJA", 200, 99.5),
        (200, "VERMELHO", None, 100.0),
        (1000, "VERMELHO", None, 100.0),
    ],
)
def test_faixas_do_termometro(total, nivel, proximo, percentual):
    termometro = calcular(total, FAIXAS)

    assert termometro.nivel == NivelTermometro(nivel)
    assert termometro.total == total
    assert termometro.proximo_limite == proximo
    assert termometro.percentual_ate_vermelho == percentual


def test_intervalos_de_cada_nivel():
    assert intervalo(NivelTermometro.VERDE, FAIXAS) == (0, 50)
    assert intervalo(NivelTermometro.AMARELO, FAIXAS) == (50, 100)
    assert intervalo(NivelTermometro.LARANJA, FAIXAS) == (100, 200)
    assert intervalo(NivelTermometro.VERMELHO, FAIXAS) == (200, None)


def test_faixas_vem_da_configuracao(monkeypatch):
    from app.core.config import obter_configuracoes

    monkeypatch.setattr(obter_configuracoes(), "termometro_faixas", "2,3,4")

    assert calcular(3).nivel == NivelTermometro.LARANJA


@pytest.mark.parametrize("valor", ["50,100", "100,50,200", "a,b,c", "0,10,20"])
def test_faixas_invalidas_sao_recusadas(valor):
    from pydantic import ValidationError

    from app.core.config import Configuracoes

    with pytest.raises(ValidationError):
        Configuracoes(termometro_faixas=valor)
