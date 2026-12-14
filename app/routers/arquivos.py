"""Apoio HTTP para arquivos enviados e arquivos privados."""

from fastapi import Response, UploadFile

from app.services.imagem import TAMANHO_MAXIMO_BYTES


def ler_upload(arquivo: UploadFile) -> bytes:
    # Lê um byte além do limite: basta para o serviço recusar sem carregar o arquivo inteiro.
    return arquivo.file.read(TAMANHO_MAXIMO_BYTES + 1)


def resposta_arquivo_privado(conteudo: bytes, tipo_conteudo: str) -> Response:
    """Arquivo que só o dono (ou o gestor) pode ver: nada de cache compartilhado nem sniffing."""
    return Response(
        content=conteudo,
        media_type=tipo_conteudo,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
        },
    )
