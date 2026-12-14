"""Limite de requisições, bloqueio de conta, claims do JWT e auditoria de login."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy import select

from app.core.excecoes import MuitasTentativas
from app.core.limites import Limitador
from app.core.seguranca import ALGORITMO
from app.models import Auditoria, Usuario
from tests.conftest import arquivos, cabecalho, criar_usuario, dados_ocorrencia

SENHA = "senha12345"

SEGREDO = "segredo-usado-apenas-nos-testes-automatizados"


def login(cliente, email, senha=SENHA):
    return cliente.post("/api/v1/auth/login", json={"email": email, "senha": senha})


# ---------- Limitador (unidade) ----------


def test_limitador_janela_deslizante(monkeypatch):
    relogio = [1000.0]
    monkeypatch.setattr("app.core.limites.time.monotonic", lambda: relogio[0])
    limitador = Limitador()

    for _ in range(3):
        limitador.registrar("x", 3, 60)
    with pytest.raises(MuitasTentativas) as erro:
        limitador.registrar("x", 3, 60)
    assert erro.value.extras["tentar_novamente_em_segundos"] == 60

    relogio[0] += 61
    limitador.registrar("x", 3, 60)  # a janela andou: volta a aceitar


def test_limitador_separa_chaves_e_pode_ser_desligado():
    limitador = Limitador()
    limitador.registrar("a", 1, 60)
    limitador.registrar("b", 1, 60)

    desligado = Limitador(ativo=False)
    for _ in range(100):
        desligado.registrar("a", 1, 60)


# ---------- Limites nas rotas ----------


def test_login_limitado_por_ip(cliente, cidadao, limites):
    for _ in range(10):
        assert login(cliente, "ninguem@example.com", "errada123").status_code == 401

    resposta = login(cliente, cidadao.email)

    assert resposta.status_code == 429
    erro = resposta.json()["erro"]
    assert erro["codigo"] == "MUITAS_TENTATIVAS"
    assert erro["tentar_novamente_em_segundos"] > 0


def test_registro_limitado_por_ip(cliente, limites):
    for i in range(10):
        cliente.post("/api/v1/auth/registro", data={"nome": "x"})  # 422, mas conta

    resposta = cliente.post("/api/v1/auth/registro", data={"nome": "x"})

    assert resposta.status_code == 429


def test_envio_de_codigo_limitado_por_usuario(cliente, db, limites, monkeypatch):
    pendente = criar_usuario(db, "pendente@example.com", verificado=False)
    auth = cabecalho(pendente)
    # Sem o intervalo de 1 minuto entre reenvios, para chegar ao limite por hora.
    monkeypatch.setattr("app.services.auth.INTERVALO_REENVIO", timedelta(0))

    for _ in range(5):
        assert cliente.post("/api/v1/auth/telefone/enviar-codigo", headers=auth).status_code == 200
    resposta = cliente.post("/api/v1/auth/telefone/enviar-codigo", headers=auth)

    assert resposta.status_code == 429
    assert resposta.json()["erro"]["codigo"] == "MUITAS_TENTATIVAS"


def test_criacao_de_reportes_limitada_por_usuario(cliente, auth_cidadao, categoria, limites, monkeypatch):
    from app.core.dependencias import obter_limitador

    original = obter_limitador().registrar

    def com_limite_baixo(chave, maximo, janela):
        if chave.startswith("reporte:usuario:"):
            maximo = 2
        return original(chave, maximo, janela)

    monkeypatch.setattr(obter_limitador(), "registrar", com_limite_baixo)

    for _ in range(2):
        resposta = cliente.post(
            "/api/v1/ocorrencias", data=dados_ocorrencia(categoria.id), files=arquivos(), headers=auth_cidadao
        )
        assert resposta.status_code == 201
    resposta = cliente.post(
        "/api/v1/ocorrencias", data=dados_ocorrencia(categoria.id), files=arquivos(), headers=auth_cidadao
    )

    assert resposta.status_code == 429


# ---------- Bloqueio de conta ----------


def test_cinco_falhas_bloqueiam_a_conta(cliente, cidadao):
    for _ in range(5):
        assert login(cliente, cidadao.email, "senha-errada").status_code == 401

    resposta = login(cliente, cidadao.email)  # senha certa, mas bloqueada

    assert resposta.status_code == 429
    erro = resposta.json()["erro"]
    assert erro["codigo"] == "CONTA_BLOQUEADA"
    assert 14 * 60 < erro["tentar_novamente_em_segundos"] <= 15 * 60 + 1


def test_bloqueio_expira(cliente, db, cidadao):
    for _ in range(5):
        login(cliente, cidadao.email, "senha-errada")
    db.expire_all()
    usuario = db.get(Usuario, cidadao.id)
    usuario.bloqueado_ate = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()

    assert login(cliente, cidadao.email).status_code == 200


def test_login_certo_zera_as_falhas(cliente, db, cidadao):
    for _ in range(4):
        login(cliente, cidadao.email, "senha-errada")
    assert login(cliente, cidadao.email).status_code == 200
    for _ in range(4):
        login(cliente, cidadao.email, "senha-errada")

    assert login(cliente, cidadao.email).status_code == 200


def test_email_inexistente_nao_e_bloqueado_nem_revelado(cliente):
    respostas = [login(cliente, "fantasma@example.com", "x" * 8) for _ in range(7)]

    assert {r.status_code for r in respostas} == {401}
    assert {r.json()["erro"]["codigo"] for r in respostas} == {"CREDENCIAIS_INVALIDAS"}


def test_auditoria_registra_login_sem_senha(cliente, db, cidadao):
    login(cliente, cidadao.email, "senha-errada-secreta")
    login(cliente, cidadao.email)

    registros = db.scalars(select(Auditoria).order_by(Auditoria.id)).all()

    assert [r.acao for r in registros] == ["LOGIN_FALHOU", "LOGIN"]
    assert all(r.usuario_id == cidadao.id for r in registros)
    assert all(r.ip for r in registros)
    assert "senha-errada-secreta" not in str([r.detalhes for r in registros])


def test_auditoria_registra_bloqueio(cliente, db, cidadao):
    for _ in range(5):
        login(cliente, cidadao.email, "senha-errada")

    acoes = db.scalars(select(Auditoria.acao)).all()

    assert acoes.count("LOGIN_FALHOU") == 5
    assert acoes.count("CONTA_BLOQUEADA") == 1


# ---------- JWT ----------


def test_token_tem_iat_jti_papel_e_exp(cliente, cidadao, gestor):
    token = login(cliente, cidadao.email).json()["access_token"]
    outro = login(cliente, cidadao.email).json()["access_token"]

    dados = jwt.decode(token, SEGREDO, algorithms=[ALGORITMO])

    assert dados["sub"] == str(cidadao.id)
    assert dados["papel"] == "CIDADAO"
    assert {"iat", "exp", "jti"} <= dados.keys()
    assert dados["jti"] != jwt.decode(outro, SEGREDO, algorithms=[ALGORITMO])["jti"]
    gestor_token = login(cliente, gestor.email).json()["access_token"]
    assert jwt.decode(gestor_token, SEGREDO, algorithms=[ALGORITMO])["papel"] == "GESTOR"


@pytest.mark.parametrize(
    "dados",
    [
        {"sub": "1", "iat": 1},  # sem exp: nunca expiraria
        {"sub": "1", "exp": 4102444800},  # sem iat
        {"iat": 1, "exp": 4102444800},  # sem sub
    ],
)
def test_token_sem_claims_obrigatorias_e_recusado(cliente, cidadao, dados):
    dados = {k: (str(cidadao.id) if k == "sub" else v) for k, v in dados.items()}
    token = jwt.encode(dados, SEGREDO, algorithm=ALGORITMO)

    resposta = cliente.get("/api/v1/auth/eu", headers={"Authorization": f"Bearer {token}"})

    assert resposta.status_code == 401


def test_token_alg_none_e_recusado(cliente, cidadao):
    agora = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(cidadao.id), "iat": agora, "exp": agora + timedelta(hours=1)}, key=None, algorithm="none"
    )

    resposta = cliente.get("/api/v1/auth/eu", headers={"Authorization": f"Bearer {token}"})

    assert resposta.status_code == 401


def test_token_expirado_e_recusado(cliente, cidadao):
    passado = datetime.now(timezone.utc) - timedelta(hours=2)
    token = jwt.encode(
        {"sub": str(cidadao.id), "iat": passado, "exp": passado + timedelta(hours=1)}, SEGREDO, algorithm=ALGORITMO
    )

    resposta = cliente.get("/api/v1/auth/eu", headers={"Authorization": f"Bearer {token}"})

    assert resposta.status_code == 401


def test_ip_na_vercel_vem_do_x_real_ip(monkeypatch):
    from starlette.requests import Request

    from app.core.dependencias import ip_do_cliente

    escopo = {"type": "http", "headers": [(b"x-real-ip", b"203.0.113.9")], "client": ("10.0.0.1", 1)}
    assert ip_do_cliente(Request(escopo)) == "10.0.0.1"
    monkeypatch.setenv("VERCEL", "1")
    assert ip_do_cliente(Request(escopo)) == "203.0.113.9"
