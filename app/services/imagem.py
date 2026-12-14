"""Validação e limpeza das imagens enviadas (fotos de reporte e foto de perfil).

Toda imagem aceita é decodificada e gravada de novo pelo Pillow. Isso:
- descarta metadados (EXIF com GPS, modelo do celular, data), que podem revelar onde a
  pessoa mora;
- descarta qualquer conteúdo escondido depois dos dados da imagem (polyglots);
- limita o lado maior a 4096 px.
"""

import io
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.excecoes import ArquivoInvalido

TAMANHO_MAXIMO_BYTES = 5 * 1024 * 1024
LADO_MAXIMO_PX = 4096
# Teto de pixels para decodificar: impede "bombas de descompressão" (arquivo pequeno que
# vira gigabytes na memória). 50 megapixels cobre qualquer câmera de celular comum.
MAXIMO_PIXELS = 50_000_000
Image.MAX_IMAGE_PIXELS = MAXIMO_PIXELS

FORMATOS = {
    "image/jpeg": ("JPEG", {"quality": 85, "optimize": True}),
    "image/png": ("PNG", {"optimize": True}),
    "image/webp": ("WEBP", {"quality": 85}),
}


@dataclass(frozen=True)
class ImagemValidada:
    conteudo: bytes
    tipo_conteudo: str
    extensao: str


def detectar_tipo(conteudo: bytes) -> tuple[str, str] | None:
    """Identifica o tipo pela assinatura do arquivo. Devolve (tipo_conteudo, extensão)."""
    if conteudo.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if conteudo.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if conteudo[:4] == b"RIFF" and conteudo[8:12] == b"WEBP":
        return "image/webp", ".webp"
    return None


def _imagem_ilegivel() -> ArquivoInvalido:
    return ArquivoInvalido("Não foi possível ler a imagem. Envie outro arquivo.", "IMAGEM_ILEGIVEL")


def recodificar(conteudo: bytes, tipo_conteudo: str) -> bytes:
    """Decodifica, corrige a rotação, reduz se preciso e grava de novo, sem metadados."""
    formato, opcoes = FORMATOS[tipo_conteudo]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(conteudo)) as original:
                largura, altura = original.size
                if largura * altura > MAXIMO_PIXELS:
                    raise ArquivoInvalido(
                        "A imagem tem resolução grande demais.", "IMAGEM_GRANDE_DEMAIS"
                    )
                original.load()
                imagem = ImageOps.exif_transpose(original)
    except ArquivoInvalido:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ArquivoInvalido("A imagem tem resolução grande demais.", "IMAGEM_GRANDE_DEMAIS")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise _imagem_ilegivel()

    imagem.thumbnail((LADO_MAXIMO_PX, LADO_MAXIMO_PX))
    if formato == "JPEG" and imagem.mode not in ("RGB", "L"):
        imagem = imagem.convert("RGB")
    elif imagem.mode not in ("RGB", "RGBA", "L", "LA", "P"):
        imagem = imagem.convert("RGBA")

    # Alguns formatos copiam metadados de imagem.info ao gravar; só a transparência fica.
    transparencia = imagem.info.get("transparency")
    imagem.info = {} if transparencia is None else {"transparency": transparencia}
    imagem.getexif().clear()

    saida = io.BytesIO()
    imagem.save(saida, format=formato, **opcoes)
    return saida.getvalue()


def validar_imagem(conteudo: bytes) -> ImagemValidada:
    """Confere tamanho e assinatura e devolve a imagem limpa.

    A extensão e o tipo enviados pelo cliente são ignorados.
    """
    if len(conteudo) > TAMANHO_MAXIMO_BYTES:
        raise ArquivoInvalido("A foto deve ter no máximo 5 MB.", "ARQUIVO_MUITO_GRANDE")
    tipo = detectar_tipo(conteudo)
    if tipo is None:
        raise ArquivoInvalido(
            "Tipo de arquivo não aceito. Envie JPEG, PNG ou WebP.", "TIPO_DE_ARQUIVO_INVALIDO"
        )
    tipo_conteudo, extensao = tipo
    return ImagemValidada(recodificar(conteudo, tipo_conteudo), tipo_conteudo, extensao)
