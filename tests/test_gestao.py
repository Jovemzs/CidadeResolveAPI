"""Mesclagem de problemas, trilha de auditoria do gestor e cabeçalhos de segurança."""

import pytest
from sqlalchemy import select
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app.core.cabecalhos import CabecalhosDeSeguranca
from app.models import Auditoria
from tests.conftest import reportar


def mesclar(cliente, auth, destino_id, origem_id):
    return cliente.post(
        f"/api/v1/ocorrencias/{destino_id}/mesclar", json={"origem_id": origem_id}, headers=auth
    )


# ---------- Mesclagem ----------


def test_mesclar_move_reportes_e_exclui_a_origem(cliente, nova_ocorrencia, cidadaos, auth_gestor, db):
    destino = nova_ocorrencia()
    _, auth_b = cidadaos()
    _, auth_c = cidadaos()
    origem = nova_ocorrencia(auth=auth_b)
    assert reportar(cliente, auth_c, origem["id"]).status_code == 201

    resposta = mesclar(cliente, auth_gestor, destino["id"], origem["id"])

    assert resposta.status_code == 200
    assert resposta.json()["total_reportes"] == 3
    assert cliente.get(f"/api/v1/ocorrencias/{origem['id']}").status_code == 404
    reportes = cliente.get(f"/api/v1/ocorrencias/{destino['id']}/reportes", headers=auth_gestor).json()
    assert all(r["fotos"] for r in reportes)  # as fotos foram junto


def test_mesclar_quem_reportou_os_dois_conta_uma_vez(
    cliente, nova_ocorrencia, cidadaos, auth_gestor, diretorio_uploads
):
    _, auth_b = cidadaos()
    destino = nova_ocorrencia()
    origem = nova_ocorrencia(auth=auth_b)
    assert reportar(cliente, auth_b, destino["id"]).status_code == 201  # B está nos dois
    arquivos_antes = len(list(diretorio_uploads.iterdir()))

    resposta = mesclar(cliente, auth_gestor, destino["id"], origem["id"])

    assert resposta.json()["total_reportes"] == 2
    # A foto do reporte descartado saiu do disco.
    assert len(list(diretorio_uploads.iterdir())) == arquivos_antes - 1


def test_mesclar_registra_auditoria(cliente, nova_ocorrencia, cidadaos, auth_gestor, gestor, db):
    _, auth_b = cidadaos()
    destino = nova_ocorrencia()
    origem = nova_ocorrencia(auth=auth_b)

    mesclar(cliente, auth_gestor, destino["id"], origem["id"])

    registro = db.scalar(select(Auditoria).where(Auditoria.acao == "PROBLEMA_MESCLADO"))
    assert registro.usuario_id == gestor.id
    assert registro.alvo_id == destino["id"]
    assert registro.detalhes["origem_id"] == origem["id"]
    assert registro.detalhes["reportes_movidos"] == 1


def test_so_gestor_mescla(cliente, nova_ocorrencia, cidadaos, auth_cidadao):
    _, auth_b = cidadaos()
    destino = nova_ocorrencia()
    origem = nova_ocorrencia(auth=auth_b)

    assert mesclar(cliente, auth_cidadao, destino["id"], origem["id"]).status_code == 403


def test_mesclar_com_ele_mesmo_ou_inexistente(cliente, nova_ocorrencia, auth_gestor):
    destino = nova_ocorrencia()

    assert mesclar(cliente, auth_gestor, destino["id"], destino["id"]).status_code == 422
    assert mesclar(cliente, auth_gestor, destino["id"], 999999).status_code == 404
    assert mesclar(cliente, auth_gestor, 999999, destino["id"]).status_code == 404


def test_nao_mescla_problema_encerrado(cliente, nova_ocorrencia, cidadaos, auth_gestor, mudar_status):
    _, auth_b = cidadaos()
    destino = nova_ocorrencia()
    origem = nova_ocorrencia(auth=auth_b)
    mudar_status(origem["id"], "REJEITADA", comentario="Duplicado")

    resposta = mesclar(cliente, auth_gestor, destino["id"], origem["id"])

    assert resposta.status_code == 409
    assert resposta.json()["erro"]["codigo"] == "PROBLEMA_ENCERRADO"


# ---------- Auditoria das ações do gestor ----------


def test_acoes_do_gestor_ficam_na_auditoria(
    cliente, nova_ocorrencia, auth_gestor, mudar_status, categoria
):
    problema = nova_ocorrencia()
    mudar_status(problema["id"], "EM_ANALISE")
    cliente.put(
        f"/api/v1/ocorrencias/{problema['id']}",
        json={
            "titulo": "Título corrigido pelo gestor",
            "descricao": problema["descricao"],
            "categoria_id": categoria.id,
            "endereco": problema["endereco"],
            "bairro": problema["bairro"],
            "latitude": problema["latitude"],
            "longitude": problema["longitude"],
        },
        headers=auth_gestor,
    )
    cliente.delete(f"/api/v1/ocorrencias/{problema['id']}", headers=auth_gestor)

    resposta = cliente.get("/api/v1/auditoria", headers=auth_gestor)

    assert resposta.status_code == 200
    itens = resposta.json()["itens"]
    assert [i["acao"] for i in itens] == ["PROBLEMA_EXCLUIDO", "PROBLEMA_ALTERADO", "STATUS_ALTERADO"]
    alterado = itens[1]["detalhes"]
    assert alterado == {"titulo": {"antes": problema["titulo"], "depois": "Título corrigido pelo gestor"}}
    assert itens[2]["detalhes"] == {"de": "ABERTA", "para": "EM_ANALISE"}


def test_auditoria_filtra_por_acao(cliente, nova_ocorrencia, auth_gestor, mudar_status):
    problema = nova_ocorrencia()
    mudar_status(problema["id"], "EM_ANALISE", "EM_ATENDIMENTO")

    resposta = cliente.get("/api/v1/auditoria", params={"acao": "STATUS_ALTERADO"}, headers=auth_gestor)

    assert resposta.json()["total"] == 2


def test_auditoria_so_para_gestor(cliente, auth_cidadao):
    assert cliente.get("/api/v1/auditoria", headers=auth_cidadao).status_code == 403
    assert cliente.get("/api/v1/auditoria").status_code == 401


# ---------- Cabeçalhos de segurança ----------


@pytest.mark.parametrize("caminho", ["/", "/api/v1/categorias", "/api/v1/nao-existe", "/saude"])
def test_cabecalhos_em_todas_as_respostas(cliente, caminho):
    resposta = cliente.get(caminho)

    assert resposta.headers["x-content-type-options"] == "nosniff"
    assert resposta.headers["x-frame-options"] == "DENY"
    assert resposta.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "geolocation=(self)" in resposta.headers["permissions-policy"]
    csp = resposta.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in csp
    assert "https://unpkg.com" in csp  # Leaflet
    assert "tile.openstreetmap.org" in csp  # mapa
    assert "https://viacep.com.br" in csp  # CEP
    assert "script-src 'self' https://unpkg.com" in csp  # nenhum script inline


def test_swagger_continua_funcionando(cliente):
    resposta = cliente.get("/docs")

    assert resposta.status_code == 200
    assert "content-security-policy" not in resposta.headers
    assert resposta.headers["x-frame-options"] == "DENY"


def test_sem_hsts_em_dev(cliente):
    assert "strict-transport-security" not in cliente.get("/saude").headers


def test_hsts_em_producao():
    app = Starlette(routes=[Route("/", lambda request: PlainTextResponse("ok"))])
    resposta = TestClient(CabecalhosDeSeguranca(app, hsts=True)).get("/")

    assert resposta.headers["strict-transport-security"].startswith("max-age=31536000")


def test_arquivo_privado_mantem_cache_no_store(cliente, nova_ocorrencia, auth_cidadao):
    nova_ocorrencia()
    [reporte] = cliente.get("/api/v1/auth/eu/reportes", headers=auth_cidadao).json()

    resposta = cliente.get(reporte["fotos"][0]["url"], headers=auth_cidadao)

    assert resposta.headers["cache-control"] == "private, no-store"
    assert resposta.headers["x-content-type-options"] == "nosniff"
