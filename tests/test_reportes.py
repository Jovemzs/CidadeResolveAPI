from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.conftest import JPEG, PNG, WEBP, reportar

URL = "/api/v1/ocorrencias"


def meus(cliente, auth) -> list[dict]:
    return cliente.get("/api/v1/auth/eu/reportes", headers=auth).json()


# ---------- Juntar-se a um problema ----------


def test_segundo_cidadao_reporta_e_contador_sobe(cliente, nova_ocorrencia, auth_outro):
    ocorrencia = nova_ocorrencia()

    resposta = reportar(cliente, auth_outro, ocorrencia["id"], fotos=2)

    assert resposta.status_code == 201, resposta.text
    corpo = resposta.json()
    assert corpo["ocorrencia"]["id"] == ocorrencia["id"]
    assert len(corpo["fotos"]) == 2
    assert corpo["pode_editar"] is True
    detalhe = cliente.get(f"{URL}/{ocorrencia['id']}", headers=auth_outro).json()
    assert detalhe["total_reportes"] == 2
    assert detalhe["eu_reportei"] is True


def test_reporte_duplicado(cliente, nova_ocorrencia, auth_outro, auth_cidadao):
    ocorrencia = nova_ocorrencia()
    reportar(cliente, auth_outro, ocorrencia["id"])

    de_novo = reportar(cliente, auth_outro, ocorrencia["id"])
    autor = reportar(cliente, auth_cidadao, ocorrencia["id"])

    for resposta in (de_novo, autor):
        assert resposta.status_code == 409
        assert resposta.json()["erro"]["codigo"] == "REPORTE_DUPLICADO"
    assert cliente.get(f"{URL}/{ocorrencia['id']}").json()["total_reportes"] == 2


def test_reportes_simultaneos_da_mesma_pessoa_contam_uma_vez(nova_ocorrencia, outro_cidadao):
    """O UNIQUE do banco é a garantia final: oito envios ao mesmo tempo, só um entra."""
    from app.core.excecoes import Conflito
    from app.db.sessao import SessaoLocal
    from app.models import Reporte
    from app.services.armazenamento import ArmazenamentoFotosDisco
    from app.services.ocorrencia import OcorrenciaServico
    from tests.conftest import DIRETORIO_UPLOADS

    ocorrencia_id = nova_ocorrencia()["id"]

    def enviar(_):
        with SessaoLocal() as db:
            servico = OcorrenciaServico(db, ArmazenamentoFotosDisco(DIRETORIO_UPLOADS))
            try:
                servico.reportar(
                    ocorrencia_id, "Mesmo problema relatado várias vezes.", [PNG], db.merge(outro_cidadao)
                )
                return "ok"
            except Conflito as erro:
                return erro.codigo

    with ThreadPoolExecutor(max_workers=8) as executor:
        resultados = list(executor.map(enviar, range(8)))

    assert resultados.count("ok") == 1
    assert resultados.count("REPORTE_DUPLICADO") == 7
    with SessaoLocal() as db:
        assert db.query(Reporte).filter_by(usuario_id=outro_cidadao.id).count() == 1
    # Só sobram os arquivos de quem entrou (1 do autor + 1 do vizinho).
    assert len(list(DIRETORIO_UPLOADS.iterdir())) == 2


@pytest.mark.parametrize("final", [["REJEITADA"], ["EM_ANALISE", "EM_ATENDIMENTO", "RESOLVIDA"]])
def test_problema_encerrado_nao_recebe_reporte(cliente, nova_ocorrencia, auth_outro, mudar_status, final):
    ocorrencia = nova_ocorrencia()
    mudar_status(ocorrencia["id"], *final, comentario="Encerrado")

    resposta = reportar(cliente, auth_outro, ocorrencia["id"])

    assert resposta.status_code == 409
    assert resposta.json()["erro"]["codigo"] == "PROBLEMA_ENCERRADO"


def test_problema_em_andamento_ainda_recebe_reporte(cliente, nova_ocorrencia, auth_outro, mudar_status):
    ocorrencia = nova_ocorrencia()
    mudar_status(ocorrencia["id"], "EM_ANALISE", "EM_ATENDIMENTO")

    assert reportar(cliente, auth_outro, ocorrencia["id"]).status_code == 201


def test_reporte_em_problema_inexistente(cliente, auth_outro):
    assert reportar(cliente, auth_outro, 999).status_code == 404


def test_reporte_sem_foto_ou_descricao_curta(cliente, nova_ocorrencia, auth_outro):
    ocorrencia = nova_ocorrencia()

    sem_foto = reportar(cliente, auth_outro, ocorrencia["id"], fotos=0)
    curta = reportar(cliente, auth_outro, ocorrencia["id"], descricao="Muito curta")

    assert sem_foto.status_code == 422
    assert curta.status_code == 422
    assert curta.json()["erro"]["detalhes"][0]["campo"] == "descricao"


def test_reportar_exige_telefone_verificado(cliente, nova_ocorrencia, cidadaos):
    ocorrencia = nova_ocorrencia()
    _, auth = cidadaos(verificado=False)

    resposta = reportar(cliente, auth, ocorrencia["id"])

    assert resposta.status_code == 403
    assert resposta.json()["erro"]["codigo"] == "TELEFONE_NAO_VERIFICADO"


# ---------- Meus reportes ----------


def test_meus_reportes_com_fotos(cliente, nova_ocorrencia, auth_cidadao, auth_outro):
    minha = nova_ocorrencia()
    dele = nova_ocorrencia(auth=auth_outro)
    reportar(cliente, auth_cidadao, dele["id"], fotos=3)

    lista = meus(cliente, auth_cidadao)

    assert [r["ocorrencia"]["id"] for r in lista] == [dele["id"], minha["id"]]
    assert len(lista[0]["fotos"]) == 3
    foto = lista[0]["fotos"][0]
    assert foto["url"] == f"/api/v1/fotos/{foto['id']}/arquivo"
    assert cliente.get(foto["url"], headers=auth_cidadao).status_code == 200


def test_meus_reportes_exige_login(cliente):
    assert cliente.get("/api/v1/auth/eu/reportes").status_code == 401


# ---------- Editar e excluir o próprio reporte ----------


def test_autor_edita_descricao_enquanto_aberta(cliente, nova_ocorrencia, auth_cidadao):
    nova_ocorrencia()
    [reporte] = meus(cliente, auth_cidadao)

    resposta = cliente.put(
        f"/api/v1/reportes/{reporte['id']}",
        json={"descricao": "Descrição corrigida com mais detalhes do buraco."},
        headers=auth_cidadao,
    )

    assert resposta.status_code == 200
    assert resposta.json()["descricao"] == "Descrição corrigida com mais detalhes do buraco."


def test_autor_nao_edita_fora_de_aberta(cliente, nova_ocorrencia, auth_cidadao, mudar_status):
    ocorrencia = nova_ocorrencia()
    [reporte] = meus(cliente, auth_cidadao)
    mudar_status(ocorrencia["id"], "EM_ANALISE")

    editar = cliente.put(
        f"/api/v1/reportes/{reporte['id']}",
        json={"descricao": "Tentando editar depois da análise."},
        headers=auth_cidadao,
    )
    excluir = cliente.delete(f"/api/v1/reportes/{reporte['id']}", headers=auth_cidadao)
    foto = cliente.post(
        f"/api/v1/reportes/{reporte['id']}/fotos",
        files={"arquivo": ("f.png", PNG, "image/png")},
        headers=auth_cidadao,
    )

    for resposta in (editar, excluir, foto):
        assert resposta.status_code == 409
        assert resposta.json()["erro"]["codigo"] == "PROBLEMA_NAO_ESTA_ABERTO"
    assert meus(cliente, auth_cidadao)[0]["pode_editar"] is False


def test_excluir_unico_reporte_exclui_o_problema(
    cliente, nova_ocorrencia, auth_cidadao, diretorio_uploads
):
    ocorrencia = nova_ocorrencia()
    [reporte] = meus(cliente, auth_cidadao)

    resposta = cliente.delete(f"/api/v1/reportes/{reporte['id']}", headers=auth_cidadao)

    assert resposta.status_code == 204
    assert cliente.get(f"{URL}/{ocorrencia['id']}").status_code == 404
    assert list(diretorio_uploads.iterdir()) == []


def test_excluir_um_de_varios_reportes_mantem_o_problema(
    cliente, nova_ocorrencia, auth_cidadao, auth_outro
):
    ocorrencia = nova_ocorrencia()
    reportar(cliente, auth_outro, ocorrencia["id"])
    [reporte] = meus(cliente, auth_outro)

    assert cliente.delete(f"/api/v1/reportes/{reporte['id']}", headers=auth_outro).status_code == 204

    assert cliente.get(f"{URL}/{ocorrencia['id']}").json()["total_reportes"] == 1
    # Depois de excluir, a pessoa pode reportar de novo.
    assert reportar(cliente, auth_outro, ocorrencia["id"]).status_code == 201


# ---------- Fotos do reporte ----------


def adicionar_foto(cliente, reporte_id, auth, conteudo=PNG):
    return cliente.post(
        f"/api/v1/reportes/{reporte_id}/fotos",
        files={"arquivo": ("f.png", conteudo, "image/png")},
        headers=auth,
    )


@pytest.mark.parametrize("conteudo,tipo", [(PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")])
def test_adicionar_foto_valida(cliente, nova_ocorrencia, auth_cidadao, conteudo, tipo):
    nova_ocorrencia()
    [reporte] = meus(cliente, auth_cidadao)

    resposta = adicionar_foto(cliente, reporte["id"], auth_cidadao, conteudo)

    assert resposta.status_code == 201
    assert resposta.json()["tipo_conteudo"] == tipo


def test_limite_de_cinco_fotos_por_reporte(cliente, nova_ocorrencia, auth_cidadao):
    nova_ocorrencia()
    [reporte] = meus(cliente, auth_cidadao)
    for _ in range(4):
        assert adicionar_foto(cliente, reporte["id"], auth_cidadao).status_code == 201

    resposta = adicionar_foto(cliente, reporte["id"], auth_cidadao)

    assert resposta.status_code == 409
    assert resposta.json()["erro"]["codigo"] == "LIMITE_DE_FOTOS"


def test_nao_remove_a_ultima_foto(cliente, nova_ocorrencia, auth_cidadao):
    nova_ocorrencia()
    [reporte] = meus(cliente, auth_cidadao)
    [foto] = reporte["fotos"]

    resposta = cliente.delete(f"/api/v1/fotos/{foto['id']}", headers=auth_cidadao)

    assert resposta.status_code == 409
    assert resposta.json()["erro"]["codigo"] == "FOTO_OBRIGATORIA"


def test_remove_foto_quando_ha_outra(cliente, nova_ocorrencia, auth_cidadao, diretorio_uploads):
    nova_ocorrencia()
    [reporte] = meus(cliente, auth_cidadao)
    adicionar_foto(cliente, reporte["id"], auth_cidadao)
    foto = reporte["fotos"][0]

    resposta = cliente.delete(f"/api/v1/fotos/{foto['id']}", headers=auth_cidadao)

    assert resposta.status_code == 204
    assert len(meus(cliente, auth_cidadao)[0]["fotos"]) == 1
    assert len(list(diretorio_uploads.iterdir())) == 1


def test_tipo_invalido_mesmo_com_extensao_de_imagem(cliente, nova_ocorrencia, auth_cidadao):
    nova_ocorrencia()
    [reporte] = meus(cliente, auth_cidadao)

    resposta = adicionar_foto(cliente, reporte["id"], auth_cidadao, b"%PDF-1.7 isto nao e imagem")

    assert resposta.status_code == 400
    assert resposta.json()["erro"]["codigo"] == "TIPO_DE_ARQUIVO_INVALIDO"


def test_tamanho_excedido(cliente, nova_ocorrencia, auth_cidadao):
    nova_ocorrencia()
    [reporte] = meus(cliente, auth_cidadao)
    conteudo = PNG + b"\x00" * (5 * 1024 * 1024)

    resposta = adicionar_foto(cliente, reporte["id"], auth_cidadao, conteudo)

    assert resposta.status_code == 400
    assert resposta.json()["erro"]["codigo"] == "ARQUIVO_MUITO_GRANDE"


# ---------- Visão do gestor ----------


def test_gestor_ve_reportes_com_nome_abreviado_e_fotos(
    cliente, nova_ocorrencia, cidadaos, auth_gestor
):
    ocorrencia = nova_ocorrencia()
    vizinho, auth = cidadaos(bairro="Mooca")
    reportar(cliente, auth, ocorrencia["id"], fotos=2)

    resposta = cliente.get(f"{URL}/{ocorrencia['id']}/reportes", headers=auth_gestor)

    assert resposta.status_code == 200
    [primeiro, segundo] = resposta.json()
    assert primeiro["autor"] == "Ana C."
    assert segundo["autor"] == "Vizinho1 S."
    assert segundo["bairro_morador"] == "Mooca"
    assert len(segundo["fotos"]) == 2
    assert vizinho.email not in resposta.text
    assert "cpf" not in resposta.text and "telefone" not in resposta.text
    foto = segundo["fotos"][0]
    assert cliente.get(foto["url"], headers=auth_gestor).status_code == 200


def test_reportes_do_problema_so_para_gestor(cliente, nova_ocorrencia, auth_cidadao):
    ocorrencia = nova_ocorrencia()

    assert cliente.get(f"{URL}/{ocorrencia['id']}/reportes").status_code == 401
    assert cliente.get(f"{URL}/{ocorrencia['id']}/reportes", headers=auth_cidadao).status_code == 403


# ---------- IDOR / BOLA: B nunca alcança o que é de A ----------


def test_cidadao_b_nao_acessa_nada_de_a(cliente, nova_ocorrencia, auth_cidadao, auth_outro):
    nova_ocorrencia()
    [reporte_a] = meus(cliente, auth_cidadao)
    foto_a = reporte_a["fotos"][0]

    tentativas = [
        cliente.get(foto_a["url"], headers=auth_outro),
        cliente.delete(f"/api/v1/fotos/{foto_a['id']}", headers=auth_outro),
        cliente.put(
            f"/api/v1/reportes/{reporte_a['id']}",
            json={"descricao": "Tentativa de editar o reporte de outra pessoa."},
            headers=auth_outro,
        ),
        cliente.delete(f"/api/v1/reportes/{reporte_a['id']}", headers=auth_outro),
        adicionar_foto(cliente, reporte_a["id"], auth_outro),
    ]

    # Para B, os recursos de A não existem: 404, sem confirmar que o id é válido.
    assert [r.status_code for r in tentativas] == [404] * 5
    assert meus(cliente, auth_outro) == []
    assert meus(cliente, auth_cidadao)[0]["descricao"] == reporte_a["descricao"]
    assert len(meus(cliente, auth_cidadao)[0]["fotos"]) == 1


def test_visitante_nao_acessa_fotos(cliente, nova_ocorrencia, auth_cidadao):
    nova_ocorrencia()
    foto = meus(cliente, auth_cidadao)[0]["fotos"][0]

    assert cliente.get(foto["url"]).status_code == 401


def test_arquivo_privado_tem_cabecalhos_de_protecao(cliente, nova_ocorrencia, auth_cidadao):
    nova_ocorrencia()
    foto = meus(cliente, auth_cidadao)[0]["fotos"][0]

    resposta = cliente.get(foto["url"], headers=auth_cidadao)

    assert resposta.headers["cache-control"] == "private, no-store"
    assert resposta.headers["x-content-type-options"] == "nosniff"
    assert resposta.headers["content-type"] == "image/png"
