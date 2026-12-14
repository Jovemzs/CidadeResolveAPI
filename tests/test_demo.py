from app.core.config import obter_configuracoes
from app.demo import executar_demo
from app.models import Ocorrencia
from tests.conftest import criar_usuario
from app.models import Papel


def test_demonstracao_cobre_todos_os_niveis_do_termometro(cliente, db, monkeypatch):
    config = obter_configuracoes()
    monkeypatch.setattr(config, "gestor_email", "gestor.demo@example.com")
    monkeypatch.setattr(config, "gestor_senha", "senha-do-gestor")
    criar_usuario(db, "gestor.demo@example.com", Papel.GESTOR)

    executar_demo()
    executar_demo()  # idempotente

    assert db.query(Ocorrencia).count() == 8
    itens = cliente.get("/api/v1/ocorrencias", params={"tamanho": 100}).json()["itens"]
    assert {i["termometro"]["nivel"] for i in itens} == {"VERDE", "AMARELO", "LARANJA", "VERMELHO"}
    assert {i["status"] for i in itens} == {
        "ABERTA", "EM_ANALISE", "EM_ATENDIMENTO", "RESOLVIDA", "REJEITADA"
    }
    login = cliente.post(
        "/api/v1/auth/login", json={"email": "maria.demo@cidaderesolve.com", "senha": "demo12345"}
    )
    auth = {"Authorization": f"Bearer {login.json()['access_token']}"}
    meus = cliente.get("/api/v1/auth/eu/reportes", headers=auth).json()
    assert len(meus) >= 2 and all(r["fotos"] for r in meus)
