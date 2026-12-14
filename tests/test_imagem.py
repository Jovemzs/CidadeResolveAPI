import io

import pytest
from PIL import Image

from app.core.excecoes import ArquivoInvalido
from app.services.imagem import LADO_MAXIMO_PX, validar_imagem
from tests.conftest import JPEG, PNG, WEBP

GPS = 0x8825
MODELO = 0x0110


def jpeg_com_exif(tamanho=(40, 30), orientacao=None) -> bytes:
    imagem = Image.new("RGB", tamanho, (200, 60, 30))
    exif = Image.Exif()
    exif[MODELO] = "Celular da Ana"
    exif[GPS] = {1: "S", 2: (23.0, 33.0, 0.0), 3: "W", 4: (46.0, 38.0, 0.0)}
    if orientacao:
        exif[0x0112] = orientacao
    saida = io.BytesIO()
    imagem.save(saida, format="JPEG", exif=exif)
    return saida.getvalue()


def abrir(conteudo: bytes) -> Image.Image:
    return Image.open(io.BytesIO(conteudo))


@pytest.mark.parametrize("conteudo, tipo", [(JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp")])
def test_imagem_valida_continua_no_mesmo_formato(conteudo, tipo):
    imagem = validar_imagem(conteudo)

    assert imagem.tipo_conteudo == tipo
    assert abrir(imagem.conteudo).size == (8, 6)


def test_exif_com_gps_e_removido():
    original = jpeg_com_exif()
    assert abrir(original).getexif().get(GPS) is not None

    limpa = validar_imagem(original).conteudo

    exif = abrir(limpa).getexif()
    assert GPS not in exif
    assert MODELO not in exif
    assert b"Celular da Ana" not in limpa


def test_rotacao_do_exif_e_aplicada_antes_de_remover():
    # Orientação 6 = girar 90°: a foto deitada de 40x30 vira 30x40 em pé.
    limpa = validar_imagem(jpeg_com_exif((40, 30), orientacao=6)).conteudo

    assert abrir(limpa).size == (30, 40)


def test_conteudo_escondido_depois_da_imagem_e_descartado():
    poliglota = PNG + b"<script>alert(1)</script>"

    limpa = validar_imagem(poliglota).conteudo

    assert b"<script>" not in limpa


def test_imagem_maior_que_4096_px_e_reduzida():
    saida = io.BytesIO()
    Image.new("RGB", (5000, 100), (0, 0, 0)).save(saida, format="PNG")

    limpa = validar_imagem(saida.getvalue()).conteudo

    largura, altura = abrir(limpa).size
    assert largura == LADO_MAXIMO_PX
    assert altura <= 100


def test_assinatura_certa_mas_conteudo_quebrado():
    with pytest.raises(ArquivoInvalido) as erro:
        validar_imagem(b"\x89PNG\r\n\x1a\n" + b"lixo" * 100)

    assert erro.value.codigo == "IMAGEM_ILEGIVEL"


def test_bomba_de_descompressao_e_recusada():
    # PNG de poucos KB que declara 20000 x 20000 pixels (400 megapixels).
    saida = io.BytesIO()
    Image.new("1", (20000, 20000)).save(saida, format="PNG")
    assert len(saida.getvalue()) < 5 * 1024 * 1024

    with pytest.raises(ArquivoInvalido) as erro:
        validar_imagem(saida.getvalue())

    assert erro.value.codigo == "IMAGEM_GRANDE_DEMAIS"


def test_foto_baixada_pela_api_nao_tem_exif(cliente, auth_cidadao, nova_ocorrencia):
    nova_ocorrencia()
    [reporte] = cliente.get("/api/v1/auth/eu/reportes", headers=auth_cidadao).json()
    reporte_id = reporte["id"]

    resposta = cliente.post(
        f"/api/v1/reportes/{reporte_id}/fotos",
        files={"arquivo": ("foto.jpg", jpeg_com_exif(), "image/jpeg")},
        headers=auth_cidadao,
    )
    assert resposta.status_code == 201
    baixada = cliente.get(resposta.json()["url"], headers=auth_cidadao)

    assert baixada.status_code == 200
    assert GPS not in abrir(baixada.content).getexif()
