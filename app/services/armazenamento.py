from abc import ABC, abstractmethod
from pathlib import Path


class ArmazenamentoFotos(ABC):
    """Onde os arquivos das fotos ficam guardados. Os serviços só conhecem esta interface."""

    @abstractmethod
    def salvar(self, nome_arquivo: str, conteudo: bytes) -> None: ...

    @abstractmethod
    def ler(self, nome_arquivo: str) -> bytes | None: ...

    @abstractmethod
    def excluir(self, nome_arquivo: str) -> None: ...


class ArmazenamentoFotosDisco(ArmazenamentoFotos):
    """Grava em disco, fora da pasta do site. Nenhum arquivo é servido diretamente:
    tudo passa por um endpoint que confere a permissão de quem pede."""

    def __init__(self, diretorio: str | Path):
        self.diretorio = Path(diretorio)
        self.diretorio.mkdir(parents=True, exist_ok=True)

    def _caminho(self, nome_arquivo: str) -> Path:
        # Os nomes são gerados pelo servidor (uuid), mas a checagem fica como segunda camada.
        caminho = (self.diretorio / nome_arquivo).resolve()
        if caminho.parent != self.diretorio.resolve():
            raise ValueError("Nome de arquivo inválido.")
        return caminho

    def salvar(self, nome_arquivo: str, conteudo: bytes) -> None:
        self._caminho(nome_arquivo).write_bytes(conteudo)

    def ler(self, nome_arquivo: str) -> bytes | None:
        caminho = self._caminho(nome_arquivo)
        return caminho.read_bytes() if caminho.is_file() else None

    def excluir(self, nome_arquivo: str) -> None:
        self._caminho(nome_arquivo).unlink(missing_ok=True)


class ArmazenamentoFotosBlob(ArmazenamentoFotos):
    """Grava num store privado do Vercel Blob (na Vercel o disco some a cada execução).
    O store é privado: a leitura exige o token, e a permissão continua sendo conferida
    pelos mesmos endpoints autenticados."""

    PREFIXO = "fotos/"

    def __init__(self):
        # Importado aqui para o pacote só ser exigido quando o Blob está em uso.
        from vercel.blob import sync as blob

        self._blob = blob

    def _caminho(self, nome_arquivo: str) -> str:
        if not nome_arquivo or "/" in nome_arquivo or "\\" in nome_arquivo or ".." in nome_arquivo:
            raise ValueError("Nome de arquivo inválido.")
        return self.PREFIXO + nome_arquivo

    def salvar(self, nome_arquivo: str, conteudo: bytes) -> None:
        self._blob.put_blob(self._caminho(nome_arquivo), conteudo, access="private", allow_overwrite=True)

    def ler(self, nome_arquivo: str) -> bytes | None:
        from vercel.blob import BlobNotFoundError

        try:
            return self._blob.get_blob(self._caminho(nome_arquivo), access="private").body
        except BlobNotFoundError:
            return None

    def excluir(self, nome_arquivo: str) -> None:
        self._blob.delete_blob(self._caminho(nome_arquivo))


def criar_armazenamento(config) -> ArmazenamentoFotos:
    """Vercel Blob quando há token (deploy na Vercel); disco nos outros casos."""
    if config.blob_read_write_token:
        return ArmazenamentoFotosBlob()
    return ArmazenamentoFotosDisco(config.upload_dir)
