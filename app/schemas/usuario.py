from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from app.core.documentos import cpf_valido, decifrar_cpf, mascarar_cpf, normalizar_celular, somente_digitos
from app.models import Papel, Usuario

UFS = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
    "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
}

Texto = lambda minimo, maximo: Annotated[  # noqa: E731
    str, StringConstraints(strip_whitespace=True, min_length=minimo, max_length=maximo)
]


class UsuarioRegistro(BaseModel):
    """Cadastro do cidadão (multipart/form-data, junto com a foto de perfil).

    Campos extras, como "papel", são ignorados: todo cadastro público é CIDADAO.
    """

    nome: Texto(5, 120)
    email: EmailStr
    senha: str = Field(min_length=8, max_length=72)
    cpf: str
    telefone: str
    cep: str
    logradouro: Texto(1, 255)
    numero: Texto(1, 20)
    complemento: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    bairro: Texto(1, 80)
    cidade: Texto(1, 120)
    uf: str
    aceite_termos: bool = False

    @field_validator("nome")
    @classmethod
    def nome_completo(cls, valor: str) -> str:
        if len(valor.split()) < 2:
            raise ValueError("Informe o nome completo (nome e sobrenome).")
        return " ".join(valor.split())

    @field_validator("senha")
    @classmethod
    def senha_cabe_no_bcrypt(cls, valor: str) -> str:
        if len(valor.encode("utf-8")) > 72:
            raise ValueError("A senha deve ter no máximo 72 bytes.")
        return valor

    @field_validator("cpf")
    @classmethod
    def cpf_com_digitos_validos(cls, valor: str) -> str:
        if not cpf_valido(valor):
            raise ValueError("CPF inválido. Confira os 11 números.")
        return somente_digitos(valor)

    @field_validator("telefone")
    @classmethod
    def celular_brasileiro(cls, valor: str) -> str:
        e164 = normalizar_celular(valor)
        if e164 is None:
            raise ValueError("Informe um celular com DDD, ex.: (11) 98765-4321.")
        return e164

    @field_validator("cep")
    @classmethod
    def cep_com_oito_digitos(cls, valor: str) -> str:
        digitos = somente_digitos(valor)
        if len(digitos) != 8:
            raise ValueError("Informe um CEP com 8 números.")
        return digitos

    @field_validator("uf")
    @classmethod
    def uf_existente(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if valor not in UFS:
            raise ValueError("Informe a sigla do estado, ex.: SP.")
        return valor

    @field_validator("complemento")
    @classmethod
    def complemento_vazio_vira_nulo(cls, valor: str | None) -> str | None:
        return valor or None

    @field_validator("aceite_termos")
    @classmethod
    def termos_aceitos(cls, valor: bool) -> bool:
        if not valor:
            raise ValueError("É preciso aceitar os termos de uso e a política de privacidade.")
        return valor


class LoginEntrada(BaseModel):
    email: str
    senha: str


class TokenSaida(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CodigoEntrada(BaseModel):
    codigo: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{6}$")]


class EnvioCodigoSaida(BaseModel):
    mensagem: str
    expira_em_segundos: int
    # Só em AMBIENTE=dev, para testar sem SMS de verdade. Em produção nunca aparece.
    codigo_dev: str | None = None


class EnderecoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cep: str | None
    logradouro: str | None
    numero: str | None
    complemento: str | None
    bairro: str | None
    cidade: str | None
    uf: str | None


class UsuarioSaida(BaseModel):
    """Dados do próprio usuário. O CPF só aparece mascarado."""

    id: int
    nome: str
    email: str
    papel: Papel
    criado_em: datetime
    cpf_mascarado: str | None
    telefone: str | None
    telefone_verificado: bool
    endereco: EnderecoSaida
    tem_foto: bool
    aceite_termos_em: datetime | None

    @classmethod
    def de(cls, usuario: Usuario) -> "UsuarioSaida":
        return cls(
            id=usuario.id,
            nome=usuario.nome,
            email=usuario.email,
            papel=usuario.papel,
            criado_em=usuario.criado_em,
            cpf_mascarado=mascarar_cpf(decifrar_cpf(usuario.cpf_cifrado)) if usuario.cpf_cifrado else None,
            telefone=usuario.telefone,
            telefone_verificado=usuario.telefone_verificado,
            endereco=EnderecoSaida.model_validate(usuario),
            tem_foto=usuario.foto_arquivo is not None,
            aceite_termos_em=usuario.aceite_termos_em,
        )
