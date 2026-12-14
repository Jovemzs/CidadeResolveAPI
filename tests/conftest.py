import os
import shutil
import tempfile
from pathlib import Path

# As variáveis precisam estar definidas antes de importar a aplicação.
URL_TESTE = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://cidaderesolve:cidaderesolve@localhost:5440/cidaderesolve_test",
)
DIRETORIO_UPLOADS = Path(tempfile.mkdtemp(prefix="cidaderesolve-uploads-"))
os.environ["DATABASE_URL"] = URL_TESTE
os.environ["JWT_SECRET"] = "segredo-usado-apenas-nos-testes-automatizados"
os.environ["JWT_EXPIRA_MINUTOS"] = "60"
os.environ["UPLOAD_DIR"] = str(DIRETORIO_UPLOADS)
os.environ["AMBIENTE"] = "dev"
os.environ["CPF_PEPPER"] = "pepper-usado-apenas-nos-testes"
os.environ["CPF_CHAVE"] = "chave-usada-apenas-nos-testes"
os.environ["RAIO_DUPLICIDADE_METROS"] = "50"
os.environ["TERMOMETRO_FAIXAS"] = "50,100,200"
# Desligado por padrão: muitos testes cadastram várias pessoas do mesmo "IP".
# Os testes do limitador ligam com a fixture `limites`.
os.environ["LIMITES_ATIVOS"] = "false"

import io  # noqa: E402
import itertools  # noqa: E402

import pytest  # noqa: E402
from PIL import Image  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.core.dependencias import obter_limitador  # noqa: E402
from app.core.documentos import cifrar_cpf, hash_cpf  # noqa: E402
from app.core.seguranca import criar_token, gerar_hash_senha  # noqa: E402
from app.db.base import Base, agora  # noqa: E402
from app.db.sessao import SessaoLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Categoria, Papel, Usuario  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent



def imagem(formato: str, tamanho=(8, 6), cor=(11, 78, 162)) -> bytes:
    """Imagem de verdade (decodificável), pequena."""
    saida = io.BytesIO()
    Image.new("RGB", tamanho, cor).save(saida, format=formato)
    return saida.getvalue()


PNG = imagem("PNG")
JPEG = imagem("JPEG")
WEBP = imagem("WEBP")


def gerar_cpf(semente: int) -> str:
    """CPF válido (dígitos verificadores corretos) a partir de um número."""
    base = [int(d) for d in f"{semente % 10**9:09d}"]
    if len(set(base)) == 1:
        base[-1] = (base[-1] + 1) % 10
    for peso_inicial in (10, 11):
        soma = sum(d * p for d, p in zip(base, range(peso_inicial, 1, -1)))
        resto = soma * 10 % 11
        base.append(0 if resto == 10 else resto)
    return "".join(map(str, base))


_sequencia = itertools.count(1)


def novo_celular() -> str:
    return f"+55119{next(_sequencia) + 10000000:08d}"


@pytest.fixture(scope="session", autouse=True)
def banco_de_teste():
    """Recria o banco de teste a cada execução e aplica as migrações."""
    url = make_url(URL_TESTE)
    administracao = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with administracao.connect() as conexao:
        conexao.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        conexao.execute(text(f'CREATE DATABASE "{url.database}"'))
    administracao.dispose()

    configuracao = Config(str(RAIZ / "alembic.ini"))
    configuracao.set_main_option("script_location", str(RAIZ / "alembic"))
    configuracao.attributes["configurar_logs"] = False
    command.upgrade(configuracao, "head")

    yield

    engine.dispose()
    shutil.rmtree(DIRETORIO_UPLOADS, ignore_errors=True)


@pytest.fixture(autouse=True)
def limpar_dados():
    tabelas = ", ".join(tabela.name for tabela in Base.metadata.sorted_tables)
    with engine.begin() as conexao:
        conexao.execute(text(f"TRUNCATE {tabelas} RESTART IDENTITY CASCADE"))
    for arquivo in DIRETORIO_UPLOADS.iterdir():
        arquivo.unlink()
    yield


@pytest.fixture
def limites():
    """Liga o limite de requisições, zerado, só durante o teste."""
    limitador = obter_limitador()
    limitador.limpar()
    limitador.ativo = True
    yield limitador
    limitador.ativo = False
    limitador.limpar()


@pytest.fixture
def cliente():
    with TestClient(app) as cliente_teste:
        yield cliente_teste


@pytest.fixture
def db():
    with SessaoLocal() as sessao:
        yield sessao


@pytest.fixture
def diretorio_uploads() -> Path:
    return DIRETORIO_UPLOADS


def criar_usuario(
    db,
    email: str,
    papel: Papel = Papel.CIDADAO,
    nome: str = "Usuário Teste",
    verificado: bool = True,
    bairro: str = "Centro",
) -> Usuario:
    """Cidadão completo (CPF, celular, endereço) ou gestor (sem esses dados, como na carga)."""
    usuario = Usuario(
        nome=nome, email=email, senha_hash=gerar_hash_senha("senha12345"), papel=papel
    )
    if papel == Papel.CIDADAO:
        cpf = gerar_cpf(next(_sequencia) * 7919)
        usuario.cpf_hash = hash_cpf(cpf)
        usuario.cpf_cifrado = cifrar_cpf(cpf)
        usuario.telefone = novo_celular()
        usuario.telefone_verificado_em = agora() if verificado else None
        usuario.cep, usuario.logradouro, usuario.numero = "01001000", "Praça da Sé", "100"
        usuario.bairro, usuario.cidade, usuario.uf = bairro, "São Paulo", "SP"
        usuario.aceite_termos_em = agora()
    db.add(usuario)
    db.commit()
    return usuario


def cabecalho(usuario: Usuario) -> dict[str, str]:
    return {"Authorization": f"Bearer {criar_token(usuario.id, usuario.papel.value)}"}


@pytest.fixture
def cidadao(db) -> Usuario:
    return criar_usuario(db, "ana@example.com", nome="Ana Cidadã")


@pytest.fixture
def outro_cidadao(db) -> Usuario:
    return criar_usuario(db, "bruno@example.com", nome="Bruno Vizinho")


@pytest.fixture
def gestor(db) -> Usuario:
    return criar_usuario(db, "gestor@example.com", Papel.GESTOR, nome="Gestora Carla")


@pytest.fixture
def auth_cidadao(cidadao) -> dict[str, str]:
    return cabecalho(cidadao)


@pytest.fixture
def auth_outro(outro_cidadao) -> dict[str, str]:
    return cabecalho(outro_cidadao)


@pytest.fixture
def auth_gestor(gestor) -> dict[str, str]:
    return cabecalho(gestor)


@pytest.fixture
def categoria(db) -> Categoria:
    registro = Categoria(nome="Buraco na via", descricao="Buracos no asfalto")
    db.add(registro)
    db.commit()
    return registro


@pytest.fixture
def outra_categoria(db) -> Categoria:
    registro = Categoria(nome="Iluminação pública")
    db.add(registro)
    db.commit()
    return registro


_coordenada = itertools.count(0)

LATITUDE_BASE, LONGITUDE_BASE = -23.55052, -46.633308


def dados_ocorrencia(categoria_id: int, **alteracoes) -> dict:
    """Campos do formulário. Cada chamada cai num ponto diferente (~110 m de distância),
    para que problemas criados em sequência não sejam tratados como o mesmo."""
    deslocamento = next(_coordenada) * 0.001
    dados = {
        "titulo": "Buraco grande na rua",
        "descricao": "Há um buraco fundo em frente ao número 120, perigoso para motos.",
        "categoria_id": categoria_id,
        "endereco": "Rua das Flores, 120",
        "bairro": "Centro",
        "latitude": LATITUDE_BASE + deslocamento,
        "longitude": LONGITUDE_BASE,
    }
    dados.update(alteracoes)
    return {chave: valor for chave, valor in dados.items() if valor is not None}


def arquivos(quantidade: int = 1, conteudo: bytes = PNG, tipo: str = "image/png") -> list:
    return [("arquivos", (f"foto{i}.png", conteudo, tipo)) for i in range(quantidade)]


def criar_ocorrencia(cliente, auth, categoria_id: int, fotos: int = 1, **alteracoes):
    return cliente.post(
        "/api/v1/ocorrencias",
        data=dados_ocorrencia(categoria_id, **alteracoes),
        files=arquivos(fotos) if fotos else None,
        headers=auth,
    )


def reportar(cliente, auth, ocorrencia_id: int, fotos: int = 1, descricao: str | None = None):
    return cliente.post(
        f"/api/v1/ocorrencias/{ocorrencia_id}/reportes",
        data={"descricao": descricao or "Também vi esse problema, está cada dia pior."},
        files=arquivos(fotos) if fotos else None,
        headers=auth,
    )


@pytest.fixture
def nova_ocorrencia(cliente, categoria, auth_cidadao):
    """Função que cria um problema (com um reporte e uma foto) pela API e devolve o JSON."""

    def criar(auth: dict | None = None, **alteracoes) -> dict:
        alteracoes.setdefault("categoria_id", categoria.id)
        resposta = criar_ocorrencia(cliente, auth or auth_cidadao, **alteracoes)
        assert resposta.status_code == 201, resposta.text
        return resposta.json()

    return criar


@pytest.fixture
def cidadaos(db):
    """Fábrica de cidadãos verificados: devolve (usuario, cabecalho)."""
    contador = itertools.count(1)

    def criar(bairro: str = "Centro", verificado: bool = True):
        n = next(contador)
        usuario = criar_usuario(
            db, f"vizinho{n}@example.com", nome=f"Vizinho{n} Sobrenome", bairro=bairro, verificado=verificado
        )
        return usuario, cabecalho(usuario)

    return criar


@pytest.fixture
def mudar_status(cliente, auth_gestor):
    def mudar(ocorrencia_id: int, *sequencia: str, comentario: str | None = None):
        resposta = None
        for status in sequencia:
            resposta = cliente.patch(
                f"/api/v1/ocorrencias/{ocorrencia_id}/status",
                json={"status": status, "comentario": comentario},
                headers=auth_gestor,
            )
        return resposta

    return mudar
