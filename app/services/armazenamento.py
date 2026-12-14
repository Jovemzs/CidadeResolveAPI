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
