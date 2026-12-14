import io
from datetime import timedelta

import pytest
from PIL import Image

from app.models import CodigoVerificacao, Usuario
from tests.conftest import JPEG, PNG, cabecalho, gerar_cpf

CPF_ANA = gerar_cpf(123456789)
CPF_FORMATADO = f"{CPF_ANA[:3]}.{CPF_ANA[3:6]}.{CPF_ANA[6:9]}-{CPF_ANA[9:]}"

REGISTRO = {
    "nome": "Ana Cidadã Souza",
    "email": "ana@example.com",
    "senha": "senha12345",
    "cpf": CPF_FORMATADO,
    "telefone": "(11) 98765-4321",
    "cep": "01001-000",
    "logradouro": "Praça da Sé",
    "numero": "100",
    "complemento": "",
    "bairro": "Sé",
    "cidade": "São Paulo",
    "uf": "sp",
    "aceite_termos": "true",
}


def registrar(cliente, foto=PNG, **alteracoes):
    dados = {**REGISTRO, **alteracoes}
    dados = {chave: valor for chave, valor in dados.items() if valor is not None}
    arquivos = {"foto": ("perfil.png", foto, "image/png")} if foto is not None else None
    return cliente.post("/api/v1/auth/registro", data=dados, files=arquivos)


def entrar(cliente, email="ana@example.com", senha="senha12345") -> dict:
    token = cliente.post("/api/v1/auth/login", json={"email": email, "senha": senha}).json()
    return {"Authorization": f"Bearer {token['access_token']}"}


# ---------- Cadastro ----------


def test_registro_cria_cidadao_sem_expor_cpf(cliente):
    resposta = registrar(cliente)

    assert resposta.status_code == 201, resposta.text
    corpo = resposta.json()
    assert corpo["email"] == "ana@example.com"
    assert corpo["papel"] == "CIDADAO"
    assert corpo["telefone"] == "+5511987654321"
    assert corpo["telefone_verificado"] is False
    assert corpo["tem_foto"] is True
    assert corpo["aceite_termos_em"] is not None
    assert corpo["endereco"]["cep"] == "01001000"
    assert corpo["endereco"]["uf"] == "SP"
    assert corpo["endereco"]["complemento"] is None
    assert corpo["cpf_mascarado"] == f"***.{CPF_ANA[3:6]}.{CPF_ANA[6:9]}-**"
    assert CPF_ANA not in resposta.text and CPF_FORMATADO not in resposta.text
    assert "senha" not in corpo and "senha_hash" not in corpo


def test_cpf_nunca_e_guardado_em_texto_puro(cliente, db):
    registrar(cliente)

    usuario = db.query(Usuario).filter_by(email="ana@example.com").one()
    assert CPF_ANA not in usuario.cpf_hash
    assert CPF_ANA not in usuario.cpf_cifrado
    assert len(usuario.cpf_hash) == 64


def test_cpf_aceito_com_ou_sem_mascara(cliente):
    assert registrar(cliente, cpf=CPF_ANA).status_code == 201


def test_registro_ignora_papel_enviado(cliente):
    resposta = registrar(cliente, papel="GESTOR")

    assert resposta.status_code == 201
    assert resposta.json()["papel"] == "CIDADAO"


@pytest.mark.parametrize(
    "cpf", ["123.456.789-00", "111.111.111-11", "000.000.000-00", "1234567890", "abc"]
)
def test_cpf_invalido(cliente, cpf):
    resposta = registrar(cliente, cpf=cpf)

    assert resposta.status_code == 422
    detalhes = resposta.json()["erro"]["detalhes"]
    assert [d["campo"] for d in detalhes] == ["cpf"]


def test_cpf_repetido(cliente):
    registrar(cliente)

    resposta = registrar(
        cliente, email="outra@example.com", telefone="11912345678", cpf=CPF_ANA
    )

    assert resposta.status_code == 409
    assert resposta.json()["erro"]["codigo"] == "CPF_JA_CADASTRADO"


def test_telefone_repetido_em_outro_formato(cliente):
    registrar(cliente)

    resposta = registrar(
        cliente, email="outra@example.com", cpf=gerar_cpf(987654321), telefone="+55 11 98765-4321"
    )

    assert resposta.status_code == 409
    assert resposta.json()["erro"]["codigo"] == "TELEFONE_JA_CADASTRADO"


def test_email_duplicado(cliente):
    registrar(cliente)

    resposta = registrar(
        cliente, email="ANA@example.com", cpf=gerar_cpf(987654321), telefone="11912345678"
    )

    assert resposta.status_code == 409
    assert resposta.json()["erro"]["codigo"] == "EMAIL_JA_CADASTRADO"


@pytest.mark.parametrize("telefone", ["1133334444", "(11) 8765-4321", "123", "(01) 98765-4321"])
def test_telefone_precisa_ser_celular(cliente, telefone):
    resposta = registrar(cliente, telefone=telefone)

    assert resposta.status_code == 422
    assert [d["campo"] for d in resposta.json()["erro"]["detalhes"]] == ["telefone"]


def test_aceite_dos_termos_e_obrigatorio(cliente):
    resposta = registrar(cliente, aceite_termos="false")

    assert resposta.status_code == 422
    assert resposta.json()["erro"]["detalhes"][0]["campo"] == "aceite_termos"


def test_foto_de_perfil_obrigatoria(cliente):
    resposta = registrar(cliente, foto=None)

    assert resposta.status_code == 422
    assert resposta.json()["erro"]["detalhes"][0]["campo"] == "foto"


def test_foto_de_perfil_precisa_ser_imagem(cliente, diretorio_uploads):
    resposta = registrar(cliente, foto=b"%PDF-1.7 nao e imagem")

    assert resposta.status_code == 400
    assert resposta.json()["erro"]["codigo"] == "TIPO_DE_ARQUIVO_INVALIDO"
    assert list(diretorio_uploads.iterdir()) == []


def test_registro_dados_invalidos(cliente):
    resposta = cliente.post(
        "/api/v1/auth/registro",
        data={"nome": "Ana", "email": "nao-e-email", "senha": "123"},
        files={"foto": ("f.png", PNG, "image/png")},
    )

    assert resposta.status_code == 422
    campos = {d["campo"] for d in resposta.json()["erro"]["detalhes"]}
    assert {"nome", "email", "senha", "cpf", "telefone", "cep", "uf"} <= campos


# ---------- Login e /eu ----------


def test_login_valido_devolve_token_utilizavel(cliente):
    registrar(cliente)

    resposta = cliente.post(
        "/api/v1/auth/login", json={"email": REGISTRO["email"], "senha": REGISTRO["senha"]}
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["token_type"] == "bearer"
    eu = cliente.get("/api/v1/auth/eu", headers={"Authorization": f"Bearer {corpo['access_token']}"})
    assert eu.status_code == 200
    assert eu.json()["email"] == "ana@example.com"
    assert eu.json()["cpf_mascarado"].startswith("***.")
    assert CPF_ANA not in eu.text


def test_login_senha_errada(cliente):
    registrar(cliente)

    resposta = cliente.post(
        "/api/v1/auth/login", json={"email": REGISTRO["email"], "senha": "senha-errada"}
    )

    assert resposta.status_code == 401
    assert resposta.json()["erro"]["codigo"] == "CREDENCIAIS_INVALIDAS"


def test_login_usuario_inexistente(cliente):
    resposta = cliente.post(
        "/api/v1/auth/login", json={"email": "ninguem@example.com", "senha": "senha12345"}
    )

    assert resposta.status_code == 401
    assert resposta.json()["erro"]["codigo"] == "CREDENCIAIS_INVALIDAS"


def test_gestor_sem_cpf_tem_eu_valido(cliente, auth_gestor):
    corpo = cliente.get("/api/v1/auth/eu", headers=auth_gestor).json()

    assert corpo["papel"] == "GESTOR"
    assert corpo["cpf_mascarado"] is None
    assert corpo["tem_foto"] is False


def test_rota_protegida_sem_token(cliente):
    resposta = cliente.get("/api/v1/auth/eu")

    assert resposta.status_code == 401
    assert resposta.json()["erro"]["codigo"] == "NAO_AUTENTICADO"


def test_rota_protegida_com_token_invalido(cliente):
    resposta = cliente.get("/api/v1/auth/eu", headers={"Authorization": "Bearer token-falso"})

    assert resposta.status_code == 401
    assert resposta.json()["erro"]["codigo"] == "TOKEN_INVALIDO"


def test_rota_inexistente_usa_formato_unico_de_erro(cliente):
    resposta = cliente.get("/api/v1/nao-existe")

    assert resposta.status_code == 404
    assert set(resposta.json()["erro"]) == {"codigo", "mensagem"}


# ---------- Foto de perfil (privada) ----------


def test_foto_de_perfil_so_pelo_dono(cliente, diretorio_uploads):
    registrar(cliente, foto=JPEG)
    auth = entrar(cliente)

    resposta = cliente.get("/api/v1/auth/eu/foto", headers=auth)

    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "image/jpeg"
    assert resposta.headers["cache-control"] == "private, no-store"
    assert resposta.headers["x-content-type-options"] == "nosniff"
    # A foto é recodificada no envio (sem metadados): volta um JPEG legível, não os mesmos bytes.
    assert Image.open(io.BytesIO(resposta.content)).size == (8, 6)
    assert cliente.get("/api/v1/auth/eu/foto").status_code == 401


def test_pasta_de_uploads_nao_e_publica(cliente, diretorio_uploads):
    registrar(cliente)
    nome = next(diretorio_uploads.iterdir()).name

    resposta = cliente.get(f"/uploads/{nome}")

    assert resposta.status_code == 404


# ---------- Verificação do celular ----------


@pytest.fixture
def cadastrada(cliente):
    registrar(cliente)
    return entrar(cliente)


def enviar_codigo(cliente, auth):
    return cliente.post("/api/v1/auth/telefone/enviar-codigo", headers=auth)


def confirmar(cliente, auth, codigo):
    return cliente.post("/api/v1/auth/telefone/confirmar", json={"codigo": codigo}, headers=auth)


def test_fluxo_de_verificacao(cliente, cadastrada):
    envio = enviar_codigo(cliente, cadastrada)

    assert envio.status_code == 200
    codigo = envio.json()["codigo_dev"]
    assert len(codigo) == 6 and codigo.isdigit()
    assert envio.json()["expira_em_segundos"] == 600

    resposta = confirmar(cliente, cadastrada, codigo)

    assert resposta.status_code == 200
    assert resposta.json()["telefone_verificado"] is True


def test_codigo_guardado_so_como_hash(cliente, cadastrada, db):
    codigo = enviar_codigo(cliente, cadastrada).json()["codigo_dev"]

    registro = db.query(CodigoVerificacao).one()
    assert codigo not in registro.codigo_hash


def test_codigo_dev_nao_aparece_em_producao(cliente, cadastrada, monkeypatch):
    from app.core.config import obter_configuracoes

    monkeypatch.setattr(obter_configuracoes(), "ambiente", "producao")

    resposta = enviar_codigo(cliente, cadastrada)

    assert resposta.status_code == 200
    assert "codigo_dev" not in resposta.json()


def test_codigo_na_tela_em_producao_quando_ligado(cliente, cadastrada, monkeypatch):
    from app.core.config import obter_configuracoes

    monkeypatch.setattr(obter_configuracoes(), "ambiente", "producao")
    monkeypatch.setattr(obter_configuracoes(), "sms_codigo_na_tela", True)

    assert enviar_codigo(cliente, cadastrada).json()["codigo_dev"]


def test_codigo_errado_conta_tentativas_e_bloqueia(cliente, cadastrada):
    codigo = enviar_codigo(cliente, cadastrada).json()["codigo_dev"]
    errado = "000000" if codigo != "000000" else "111111"

    respostas = [confirmar(cliente, cadastrada, errado) for _ in range(5)]

    assert [r.status_code for r in respostas] == [422, 422, 422, 422, 429]
    assert respostas[0].json()["erro"]["codigo"] == "CODIGO_INVALIDO"
    assert respostas[-1].json()["erro"]["codigo"] == "TENTATIVAS_ESGOTADAS"
    # Mesmo o código certo não vale mais depois de esgotar as tentativas.
    depois = confirmar(cliente, cadastrada, codigo)
    assert depois.status_code == 422
    assert depois.json()["erro"]["codigo"] == "CODIGO_INEXISTENTE"


def test_codigo_expirado(cliente, cadastrada, db):
    codigo = enviar_codigo(cliente, cadastrada).json()["codigo_dev"]
    registro = db.query(CodigoVerificacao).one()
    registro.expira_em = registro.criado_em - timedelta(seconds=1)
    db.commit()

    resposta = confirmar(cliente, cadastrada, codigo)

    assert resposta.status_code == 422
    assert resposta.json()["erro"]["codigo"] == "CODIGO_EXPIRADO"


def test_codigo_de_uso_unico(cliente, cadastrada):
    codigo = enviar_codigo(cliente, cadastrada).json()["codigo_dev"]
    assert confirmar(cliente, cadastrada, codigo).status_code == 200

    segunda = confirmar(cliente, cadastrada, codigo)

    assert segunda.status_code == 409
    assert segunda.json()["erro"]["codigo"] == "TELEFONE_JA_VERIFICADO"


def test_reenvio_no_maximo_um_por_minuto(cliente, cadastrada, db):
    primeiro = enviar_codigo(cliente, cadastrada).json()["codigo_dev"]

    cedo = enviar_codigo(cliente, cadastrada)

    assert cedo.status_code == 429
    assert cedo.json()["erro"]["codigo"] == "AGUARDE_REENVIO"

    registro = db.query(CodigoVerificacao).one()
    registro.criado_em -= timedelta(minutes=2)
    db.commit()
    novo = enviar_codigo(cliente, cadastrada)
    assert novo.status_code == 200
    # O código anterior deixa de valer quando um novo é enviado.
    if primeiro != novo.json()["codigo_dev"]:
        assert confirmar(cliente, cadastrada, primeiro).json()["erro"]["codigo"] == "CODIGO_INVALIDO"
    assert confirmar(cliente, cadastrada, novo.json()["codigo_dev"]).status_code == 200


def test_confirmar_sem_codigo_enviado(cliente, cadastrada):
    resposta = confirmar(cliente, cadastrada, "123456")

    assert resposta.status_code == 422
    assert resposta.json()["erro"]["codigo"] == "CODIGO_INEXISTENTE"


@pytest.mark.parametrize("codigo", ["12345", "1234567", "abcdef"])
def test_formato_do_codigo(cliente, cadastrada, codigo):
    assert confirmar(cliente, cadastrada, codigo).status_code == 422


def test_verificacao_exige_login(cliente):
    assert enviar_codigo(cliente, None).status_code == 401
    assert confirmar(cliente, None, "123456").status_code == 401


def test_gestor_sem_telefone_nao_pede_codigo(cliente, auth_gestor):
    resposta = enviar_codigo(cliente, auth_gestor)

    assert resposta.status_code == 409
    assert resposta.json()["erro"]["codigo"] == "TELEFONE_AUSENTE"


def test_cabecalho_helper_funciona_com_cidadao(cliente, cidadao):
    assert cliente.get("/api/v1/auth/eu", headers=cabecalho(cidadao)).json()["telefone_verificado"]


# ---------- CORS ----------


def test_cors_libera_o_front_end_local(cliente):
    resposta = cliente.options(
        "/api/v1/ocorrencias",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
    )

    assert resposta.status_code == 200
    assert resposta.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_bloqueia_origem_desconhecida(cliente):
    resposta = cliente.get("/api/v1/categorias", headers={"Origin": "https://site-qualquer.com"})

    assert "access-control-allow-origin" not in resposta.headers
