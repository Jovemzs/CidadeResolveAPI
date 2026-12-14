import pytest

from tests.conftest import (
    LATITUDE_BASE,
    LONGITUDE_BASE,
    criar_ocorrencia,
    dados_ocorrencia,
    reportar,
)

URL = "/api/v1/ocorrencias"

# ~1 m de latitude = 0,000009°. 30 m e 80 m ao norte do ponto base.
A_30_METROS = LATITUDE_BASE + 30 * 0.000009
A_80_METROS = LATITUDE_BASE + 80 * 0.000009


def no_ponto(latitude=LATITUDE_BASE, longitude=LONGITUDE_BASE) -> dict:
    return {"latitude": latitude, "longitude": longitude}


# ---------- Criação ----------


def test_criar_problema_com_primeiro_reporte(cliente, categoria, auth_cidadao, db):
    from app.models import Foto, Reporte

    resposta = criar_ocorrencia(cliente, auth_cidadao, categoria.id, fotos=2)

    assert resposta.status_code == 201, resposta.text
    corpo = resposta.json()
    assert corpo["status"] == "ABERTA"
    assert corpo["categoria"] == {"id": categoria.id, "nome": "Buraco na via"}
    assert corpo["total_reportes"] == 1
    assert corpo["eu_reportei"] is True
    assert corpo["termometro"] == {
        "nivel": "VERDE",
        "total": 1,
        "proximo_limite": 50,
        "percentual_ate_vermelho": 0.5,
    }
    assert corpo["dias_em_aberto"] == 0
    assert db.query(Reporte).count() == 1
    assert db.query(Foto).count() == 2


def test_criar_exige_login(cliente, categoria):
    assert criar_ocorrencia(cliente, None, categoria.id).status_code == 401


def test_criar_exige_telefone_verificado(cliente, categoria, cidadaos):
    _, auth = cidadaos(verificado=False)

    resposta = criar_ocorrencia(cliente, auth, categoria.id)

    assert resposta.status_code == 403
    assert resposta.json()["erro"]["codigo"] == "TELEFONE_NAO_VERIFICADO"


def test_gestor_nao_reporta(cliente, categoria, auth_gestor, nova_ocorrencia):
    ocorrencia = nova_ocorrencia()

    criar = criar_ocorrencia(cliente, auth_gestor, categoria.id)
    juntar = reportar(cliente, auth_gestor, ocorrencia["id"])

    assert [criar.status_code, juntar.status_code] == [403, 403]
    assert criar.json()["erro"]["codigo"] == "SEM_PERMISSAO"


def test_reporte_sem_foto(cliente, categoria, auth_cidadao, diretorio_uploads):
    resposta = criar_ocorrencia(cliente, auth_cidadao, categoria.id, fotos=0)

    assert resposta.status_code == 422
    assert resposta.json()["erro"]["detalhes"][0]["campo"] == "arquivos"
    assert cliente.get(URL).json()["total"] == 0


def test_mais_de_cinco_fotos(cliente, categoria, auth_cidadao, diretorio_uploads):
    resposta = criar_ocorrencia(cliente, auth_cidadao, categoria.id, fotos=6)

    assert resposta.status_code == 422
    assert resposta.json()["erro"]["codigo"] == "LIMITE_DE_FOTOS"
    assert list(diretorio_uploads.iterdir()) == []


def test_foto_invalida_nao_deixa_nada_para_tras(cliente, categoria, auth_cidadao, diretorio_uploads):
    from tests.conftest import PNG

    resposta = cliente.post(
        URL,
        data=dados_ocorrencia(categoria.id),
        files=[("arquivos", ("a.png", PNG, "image/png")), ("arquivos", ("b.png", b"nao-imagem", "image/png"))],
        headers=auth_cidadao,
    )

    assert resposta.status_code == 400
    assert list(diretorio_uploads.iterdir()) == []
    assert cliente.get(URL).json()["total"] == 0


@pytest.mark.parametrize(
    "alteracoes",
    [
        {"titulo": "Oi"},
        {"descricao": "curta demais"},
        {"endereco": ""},
        {"bairro": "   "},
        {"latitude": 91},
        {"longitude": -181},
    ],
)
def test_validacoes_de_entrada(cliente, categoria, auth_cidadao, alteracoes):
    resposta = criar_ocorrencia(cliente, auth_cidadao, categoria.id, **alteracoes)

    assert resposta.status_code == 422
    assert resposta.json()["erro"]["codigo"] == "DADOS_INVALIDOS"


@pytest.mark.parametrize("campo", ["latitude", "longitude"])
def test_coordenadas_sao_obrigatorias(cliente, categoria, auth_cidadao, campo):
    dados = dados_ocorrencia(categoria.id)
    del dados[campo]

    resposta = cliente.post(
        URL, data=dados, files=[("arquivos", ("a.png", b"x", "image/png"))], headers=auth_cidadao
    )

    assert resposta.status_code == 422
    assert [d["campo"] for d in resposta.json()["erro"]["detalhes"]] == [campo]


def test_categoria_inexistente_ou_inativa(cliente, db, categoria, auth_cidadao):
    inexistente = criar_ocorrencia(cliente, auth_cidadao, 999)
    categoria.ativa = False
    db.commit()
    inativa = criar_ocorrencia(cliente, auth_cidadao, categoria.id)

    assert inexistente.status_code == 422
    assert inativa.status_code == 422
    assert inativa.json()["erro"]["codigo"] == "CATEGORIA_INVALIDA"


# ---------- Proximidade e duplicidade ----------


def test_proximas_dentro_do_raio(cliente, categoria, nova_ocorrencia):
    ocorrencia = nova_ocorrencia(**no_ponto())

    resposta = cliente.get(
        f"{URL}/proximas",
        params={"latitude": A_30_METROS, "longitude": LONGITUDE_BASE, "categoria_id": categoria.id},
    )

    assert resposta.status_code == 200
    [candidato] = resposta.json()
    assert candidato["id"] == ocorrencia["id"]
    assert candidato["total_reportes"] == 1
    assert 25 <= candidato["distancia_metros"] <= 35
    assert candidato["eu_reportei"] is None  # visitante


def test_proximas_fora_do_raio(cliente, categoria, nova_ocorrencia):
    nova_ocorrencia(**no_ponto())

    resposta = cliente.get(
        f"{URL}/proximas",
        params={"latitude": A_80_METROS, "longitude": LONGITUDE_BASE, "categoria_id": categoria.id},
    )

    assert resposta.json() == []


def test_proximas_ignora_outra_categoria(cliente, outra_categoria, nova_ocorrencia):
    nova_ocorrencia(**no_ponto())

    resposta = cliente.get(
        f"{URL}/proximas",
        params={"latitude": LATITUDE_BASE, "longitude": LONGITUDE_BASE, "categoria_id": outra_categoria.id},
    )

    assert resposta.json() == []


def test_proximas_ignora_finalizadas(cliente, categoria, nova_ocorrencia, mudar_status):
    ocorrencia = nova_ocorrencia(**no_ponto())
    mudar_status(ocorrencia["id"], "REJEITADA", comentario="Fora da área")

    resposta = cliente.get(
        f"{URL}/proximas",
        params={"latitude": LATITUDE_BASE, "longitude": LONGITUDE_BASE, "categoria_id": categoria.id},
    )

    assert resposta.json() == []


def test_problema_proximo_de_outra_pessoa_pede_confirmacao(
    cliente, categoria, nova_ocorrencia, auth_outro
):
    existente = nova_ocorrencia(**no_ponto())

    resposta = criar_ocorrencia(
        cliente, auth_outro, categoria.id, **no_ponto(latitude=A_30_METROS)
    )

    assert resposta.status_code == 409
    erro = resposta.json()["erro"]
    assert erro["codigo"] == "PROBLEMA_PROXIMO_EXISTENTE"
    assert [c["id"] for c in erro["candidatos"]] == [existente["id"]]
    assert erro["candidatos"][0]["total_reportes"] == 1
    assert "distancia_metros" in erro["candidatos"][0]


def test_forcar_nova_cria_outro_problema(cliente, categoria, nova_ocorrencia, auth_outro):
    nova_ocorrencia(**no_ponto())

    resposta = criar_ocorrencia(
        cliente, auth_outro, categoria.id, forcar_nova="true", **no_ponto(latitude=A_30_METROS)
    )

    assert resposta.status_code == 201
    assert cliente.get(URL).json()["total"] == 2


def test_fora_do_raio_ou_outra_categoria_cria_sem_perguntar(
    cliente, categoria, outra_categoria, nova_ocorrencia, auth_outro
):
    nova_ocorrencia(**no_ponto())

    longe = criar_ocorrencia(cliente, auth_outro, categoria.id, **no_ponto(latitude=A_80_METROS))
    outra = criar_ocorrencia(cliente, auth_outro, outra_categoria.id, **no_ponto())

    assert [longe.status_code, outra.status_code] == [201, 201]


@pytest.mark.parametrize("forcar", [None, "true"])
def test_anti_trapaca_nao_cria_problema_colado_ao_seu(
    cliente, categoria, nova_ocorrencia, auth_cidadao, forcar
):
    existente = nova_ocorrencia(**no_ponto())

    resposta = criar_ocorrencia(
        cliente, auth_cidadao, categoria.id, forcar_nova=forcar, **no_ponto(latitude=A_30_METROS)
    )

    assert resposta.status_code == 409
    erro = resposta.json()["erro"]
    assert erro["codigo"] == "REPORTE_DUPLICADO"
    assert erro["ocorrencia_id"] == existente["id"]


def test_anti_trapaca_vale_para_problema_onde_voce_so_reportou(
    cliente, categoria, nova_ocorrencia, auth_outro
):
    existente = nova_ocorrencia(**no_ponto())
    assert reportar(cliente, auth_outro, existente["id"]).status_code == 201

    resposta = criar_ocorrencia(
        cliente, auth_outro, categoria.id, forcar_nova="true", **no_ponto(latitude=A_30_METROS)
    )

    assert resposta.status_code == 409
    assert resposta.json()["erro"]["codigo"] == "REPORTE_DUPLICADO"


def test_problema_resolvido_nao_bloqueia_novo_no_mesmo_lugar(
    cliente, categoria, nova_ocorrencia, auth_cidadao, mudar_status
):
    antigo = nova_ocorrencia(**no_ponto())
    mudar_status(antigo["id"], "EM_ANALISE", "EM_ATENDIMENTO", "RESOLVIDA")

    resposta = criar_ocorrencia(cliente, auth_cidadao, categoria.id, **no_ponto())

    assert resposta.status_code == 201
    assert resposta.json()["id"] != antigo["id"]


# ---------- Privacidade das respostas públicas ----------


def test_respostas_publicas_sem_dados_pessoais(cliente, nova_ocorrencia, cidadao, mudar_status):
    ocorrencia = nova_ocorrencia()
    mudar_status(ocorrencia["id"], "EM_ANALISE", comentario="Equipe a caminho.")

    lista = cliente.get(URL)
    detalhe = cliente.get(f"{URL}/{ocorrencia['id']}")
    historico = cliente.get(f"{URL}/{ocorrencia['id']}/historico")

    for resposta in (lista, detalhe, historico):
        assert resposta.status_code == 200
        texto = resposta.text
        assert cidadao.nome not in texto and "Ana" not in texto
        assert cidadao.email not in texto
        assert "Gestora" not in texto and "gestor@example.com" not in texto
        for proibido in ("autor", "criado_por", "fotos", "\"reportes\"", "telefone", "cpf", "/fotos/"):
            assert proibido not in texto, proibido
    assert detalhe.json()["total_reportes"] == 1
    assert detalhe.json()["eu_reportei"] is None
    assert [r["responsavel"] for r in historico.json()] == ["Cidadão", "Equipe de gestão"]
    assert historico.json()[1]["comentario"] == "Equipe a caminho."


def test_eu_reportei_para_cidadao(cliente, nova_ocorrencia, auth_cidadao, auth_outro, auth_gestor):
    ocorrencia = nova_ocorrencia()
    url = f"{URL}/{ocorrencia['id']}"

    assert cliente.get(url, headers=auth_cidadao).json()["eu_reportei"] is True
    assert cliente.get(url, headers=auth_outro).json()["eu_reportei"] is False
    assert cliente.get(url, headers=auth_gestor).json()["eu_reportei"] is None
    assert cliente.get(URL, headers=auth_cidadao).json()["itens"][0]["eu_reportei"] is True


def test_detalhar_inexistente(cliente):
    resposta = cliente.get(f"{URL}/999")

    assert resposta.status_code == 404
    assert resposta.json()["erro"]["codigo"] == "OCORRENCIA_NAO_ENCONTRADA"


# ---------- Listagem ----------


def test_lista_mais_recentes_primeiro(cliente, nova_ocorrencia):
    primeira = nova_ocorrencia(titulo="Primeiro problema")
    segunda = nova_ocorrencia(titulo="Segundo problema")

    corpo = cliente.get(URL).json()

    assert [item["id"] for item in corpo["itens"]] == [segunda["id"], primeira["id"]]
    assert (corpo["total"], corpo["pagina"], corpo["tamanho"]) == (2, 1, 20)


def test_filtros(cliente, nova_ocorrencia, outra_categoria, mudar_status):
    centro = nova_ocorrencia(bairro="Centro")
    nova_ocorrencia(bairro="Jardim América")
    iluminacao = nova_ocorrencia(bairro="Vila Nova", categoria_id=outra_categoria.id)
    mudar_status(centro["id"], "EM_ANALISE")

    def ids(**params):
        return [item["id"] for item in cliente.get(URL, params=params).json()["itens"]]

    assert ids(bairro="cENTRO") == [centro["id"]]
    assert ids(categoria_id=outra_categoria.id) == [iluminacao["id"]]
    assert ids(status="EM_ANALISE") == [centro["id"]]
    assert ids(bairro="centro", status="ABERTA") == []


def test_ordem_mais_reportadas_e_contador(cliente, nova_ocorrencia, cidadaos):
    pouco = nova_ocorrencia(titulo="Pouco reportado")
    muito = nova_ocorrencia(titulo="Muito reportado")
    for _ in range(3):
        _, auth = cidadaos()
        assert reportar(cliente, auth, muito["id"]).status_code == 201
    _, auth = cidadaos()
    reportar(cliente, auth, pouco["id"])

    itens = cliente.get(URL, params={"ordem": "mais_reportadas"}).json()["itens"]

    assert [(i["id"], i["total_reportes"]) for i in itens] == [(muito["id"], 4), (pouco["id"], 2)]


def test_ordem_mais_antigas_abertas_ignora_finalizadas(cliente, nova_ocorrencia, mudar_status):
    antiga = nova_ocorrencia()
    resolvida = nova_ocorrencia()
    recente = nova_ocorrencia()
    mudar_status(resolvida["id"], "REJEITADA", comentario="Duplicada")

    itens = cliente.get(URL, params={"ordem": "mais_antigas_abertas"}).json()["itens"]

    assert [i["id"] for i in itens] == [antiga["id"], recente["id"]]


def test_ordem_invalida(cliente):
    assert cliente.get(URL, params={"ordem": "aleatoria"}).status_code == 422


def test_filtro_por_nivel_do_termometro(cliente, db, nova_ocorrencia, monkeypatch):
    from app.core.config import obter_configuracoes

    # Faixas pequenas para o teste: VERDE < 2 ≤ AMARELO < 3 ≤ LARANJA < 4 ≤ VERMELHO.
    monkeypatch.setattr(obter_configuracoes(), "termometro_faixas", "2,3,4")
    verde = nova_ocorrencia()
    amarela = nova_ocorrencia()
    _, auth = criar_vizinho(db)
    reportar(cliente, auth, amarela["id"])

    def ids(nivel):
        return [i["id"] for i in cliente.get(URL, params={"nivel_termometro": nivel}).json()["itens"]]

    assert ids("VERDE") == [verde["id"]]
    assert ids("AMARELO") == [amarela["id"]]
    assert ids("VERMELHO") == []
    assert cliente.get(f"{URL}/{amarela['id']}").json()["termometro"]["nivel"] == "AMARELO"


def criar_vizinho(db):
    from tests.conftest import cabecalho, criar_usuario

    usuario = criar_usuario(db, "vizinho.nivel@example.com", nome="Vizinho Nivel")
    return usuario, cabecalho(usuario)


def test_filtro_minhas_traz_os_que_eu_reportei(cliente, nova_ocorrencia, auth_outro, auth_cidadao):
    minha = nova_ocorrencia()
    dele = nova_ocorrencia(auth=auth_outro)
    reportar(cliente, auth_cidadao, dele["id"])
    nova_ocorrencia(auth=auth_outro)

    resposta = cliente.get(URL, params={"minhas": True}, headers=auth_cidadao)

    assert {item["id"] for item in resposta.json()["itens"]} == {minha["id"], dele["id"]}


def test_filtro_minhas_exige_login(cliente):
    assert cliente.get(URL, params={"minhas": True}).status_code == 401


def test_paginacao(cliente, nova_ocorrencia):
    criadas = [nova_ocorrencia(titulo=f"Problema número {i}")["id"] for i in range(5)]

    pagina_2 = cliente.get(URL, params={"pagina": 2, "tamanho": 2}).json()
    pagina_3 = cliente.get(URL, params={"pagina": 3, "tamanho": 2}).json()

    assert [item["id"] for item in pagina_2["itens"]] == [criadas[2], criadas[1]]
    assert [item["id"] for item in pagina_3["itens"]] == [criadas[0]]
    assert (pagina_2["total"], pagina_2["pagina"], pagina_2["tamanho"]) == (5, 2, 2)


@pytest.mark.parametrize("params", [{"tamanho": 101}, {"tamanho": 0}, {"pagina": 0}])
def test_paginacao_fora_dos_limites(cliente, params):
    assert cliente.get(URL, params=params).status_code == 422


# ---------- Edição e exclusão do problema: só o gestor ----------


def alteracao(categoria_id: int, **mudancas) -> dict:
    dados = {
        "titulo": "Buraco grande na rua",
        "descricao": "Descrição ajustada pela equipe de gestão.",
        "categoria_id": categoria_id,
        "endereco": "Rua das Flores, 120",
        "bairro": "Centro",
        "latitude": LATITUDE_BASE,
        "longitude": LONGITUDE_BASE,
    }
    dados.update(mudancas)
    return dados


def test_gestor_altera_e_exclui_em_qualquer_status(
    cliente, categoria, nova_ocorrencia, auth_gestor, mudar_status, diretorio_uploads
):
    ocorrencia = nova_ocorrencia()
    mudar_status(ocorrencia["id"], "EM_ANALISE")

    alterar = cliente.put(
        f"{URL}/{ocorrencia['id']}",
        json=alteracao(categoria.id, titulo="Ajustado pelo gestor"),
        headers=auth_gestor,
    )
    excluir = cliente.delete(f"{URL}/{ocorrencia['id']}", headers=auth_gestor)

    assert alterar.status_code == 200
    assert alterar.json()["titulo"] == "Ajustado pelo gestor"
    assert alterar.json()["status"] == "EM_ANALISE"
    assert excluir.status_code == 204
    assert cliente.get(f"{URL}/{ocorrencia['id']}").status_code == 404
    assert list(diretorio_uploads.iterdir()) == []


def test_cidadao_nao_altera_nem_exclui_problema(cliente, categoria, nova_ocorrencia, auth_cidadao):
    ocorrencia = nova_ocorrencia()

    alterar = cliente.put(f"{URL}/{ocorrencia['id']}", json=alteracao(categoria.id), headers=auth_cidadao)
    excluir = cliente.delete(f"{URL}/{ocorrencia['id']}", headers=auth_cidadao)

    assert [alterar.status_code, excluir.status_code] == [403, 403]
    assert cliente.get(f"{URL}/{ocorrencia['id']}").status_code == 200


def test_alterar_e_excluir_exigem_login(cliente, categoria, nova_ocorrencia):
    ocorrencia = nova_ocorrencia()

    alterar = cliente.put(f"{URL}/{ocorrencia['id']}", json=alteracao(categoria.id))
    excluir = cliente.delete(f"{URL}/{ocorrencia['id']}")

    assert [alterar.status_code, excluir.status_code] == [401, 401]
