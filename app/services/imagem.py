"""Validação das imagens enviadas (fotos de reporte e foto de perfil)."""

from dataclasses import dataclass

from app.core.excecoes import ArquivoInvalido

TAMANHO_MAXIMO_BYTES = 5 * 1024 * 1024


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


def validar_imagem(conteudo: bytes) -> ImagemValidada:
    """Confere tamanho e assinatura. A extensão e o tipo enviados pelo cliente são ignorados."""
    if len(conteudo) > TAMANHO_MAXIMO_BYTES:
        raise ArquivoInvalido("A foto deve ter no máximo 5 MB.", "ARQUIVO_MUITO_GRANDE")
    tipo = detectar_tipo(conteudo)
    if tipo is None:
        raise ArquivoInvalido(
            "Tipo de arquivo não aceito. Envie JPEG, PNG ou WebP.", "TIPO_DE_ARQUIVO_INVALIDO"
        )
    return ImagemValidada(conteudo, *tipo)
