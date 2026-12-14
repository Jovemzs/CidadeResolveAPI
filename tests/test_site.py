def test_site_e_servido_na_raiz(cliente):
    resposta = cliente.get("/")

    assert resposta.status_code == 200
    assert resposta.headers["content-type"].startswith("text/html")
    assert "CidadeResolve" in resposta.text


def test_arquivos_do_site(cliente):
    for caminho in ("/estilo.css", "/js/app.js", "/js/paginas/lista.js", "/favicon.svg"):
        assert cliente.get(caminho).status_code == 200, caminho


def test_site_nao_encobre_a_api_nem_o_swagger(cliente):
    assert cliente.get("/docs").status_code == 200
    assert cliente.get("/saude").json() == {"status": "ok"}
    assert cliente.get("/api/v1/categorias").status_code == 200
    assert cliente.get("/api/v1/nao-existe").json()["erro"]["codigo"] == "NAO_ENCONTRADO"


def test_mensagens_de_validacao_em_portugues(cliente):
    resposta = cliente.post(
        "/api/v1/auth/registro",
        data={"nome": "A", "email": "nao-e-email", "senha": "123", "cpf": "111.111.111-11"},
    )

    mensagens = {d["campo"]: d["mensagem"] for d in resposta.json()["erro"]["detalhes"]}
    assert mensagens["nome"] == "Deve ter pelo menos 5 caractere(s)."
    assert mensagens["email"] == "Informe um e-mail válido."
    assert mensagens["senha"] == "Deve ter pelo menos 8 caractere(s)."
    assert mensagens["cpf"] == "CPF inválido. Confira os 11 números."
    assert mensagens["foto"] == "Campo obrigatório."


def test_mensagem_de_regra_propria_e_preservada(cliente, categoria, auth_cidadao):
    from tests.conftest import arquivos, dados_ocorrencia

    resposta = cliente.post(
        "/api/v1/ocorrencias",
        data=dados_ocorrencia(categoria.id, descricao="Curta demais aqui"),
        files=arquivos(),
        headers=auth_cidadao,
    )

    assert resposta.json()["erro"]["detalhes"][0]["mensagem"] == "Deve ter pelo menos 20 caractere(s)."


def test_campo_vazio_vira_campo_obrigatorio(cliente, auth_cidadao):
    resposta = cliente.post("/api/v1/ocorrencias", data={"titulo": "Buraco"}, headers=auth_cidadao)

    mensagens = {d["campo"]: d["mensagem"] for d in resposta.json()["erro"]["detalhes"]}
    assert mensagens["categoria_id"] == "Campo obrigatório."
    assert set(mensagens) == {"descricao", "categoria_id", "endereco", "bairro", "latitude", "longitude", "arquivos"}


def test_pwa_manifesto_e_icones(cliente):
    manifesto = cliente.get("/manifest.json")

    assert manifesto.status_code == 200
    dados = manifesto.json()
    assert dados["display"] == "standalone"
    assert dados["start_url"] == "/"
    for icone in dados["icons"]:
        assert cliente.get(icone["src"]).status_code == 200, icone["src"]
    assert 'rel="manifest"' in cliente.get("/").text


def test_service_worker_guarda_so_a_casca_e_nunca_a_api(cliente):
    import re

    resposta = cliente.get("/sw.js")

    assert resposta.status_code == 200
    codigo = resposta.text
    casca = re.search(r"const CASCA = \[(.*?)\];", codigo, re.S).group(1)
    caminhos = re.findall(r'"([^"]+)"', casca)
    assert caminhos and not any(c.startswith(("/api", "/docs", "/saude")) for c in caminhos)
    for caminho in caminhos:  # tudo o que ele pré-carrega existe
        assert cliente.get(caminho).status_code == 200, caminho
    assert '"/api/"' in codigo  # a API está na lista do que nunca é guardado


def test_service_worker_lista_todos_os_scripts_do_site(cliente):
    from pathlib import Path

    frontend = Path(__file__).resolve().parent.parent / "frontend"
    codigo = (frontend / "sw.js").read_text(encoding="utf-8")
    for arquivo in frontend.glob("js/**/*.js"):
        caminho = "/" + arquivo.relative_to(frontend).as_posix()
        assert f'"{caminho}"' in codigo, f"{caminho} faltando na casca do sw.js"
