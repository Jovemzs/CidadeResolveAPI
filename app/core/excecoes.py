"""Exceções de negócio. Não conhecem HTTP: a conversão em resposta fica em main.py."""


class ErroNegocio(Exception):
    codigo = "ERRO_NEGOCIO"

    def __init__(self, mensagem: str, codigo: str | None = None, **extras):
        super().__init__(mensagem)
        self.mensagem = mensagem
        if codigo:
            self.codigo = codigo
        # Dados adicionais que vão junto no corpo do erro (ex.: candidatos próximos).
        self.extras = extras


class DadosInvalidos(ErroNegocio):
    codigo = "DADOS_INVALIDOS"


class ArquivoInvalido(ErroNegocio):
    codigo = "ARQUIVO_INVALIDO"


class NaoAutenticado(ErroNegocio):
    codigo = "NAO_AUTENTICADO"


class SemPermissao(ErroNegocio):
    codigo = "SEM_PERMISSAO"


class NaoEncontrado(ErroNegocio):
    codigo = "NAO_ENCONTRADO"


class Conflito(ErroNegocio):
    codigo = "CONFLITO"


class MuitasTentativas(ErroNegocio):
    codigo = "MUITAS_TENTATIVAS"
