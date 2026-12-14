"""CPF e telefone: validação, normalização e proteção.

O CPF nunca é guardado em texto puro. Ficam duas formas:
- cpf_hash: HMAC-SHA256 com CPF_PEPPER. Determinístico, serve para UNIQUE e busca,
  e não é reversível sem o pepper (um SHA-256 puro de 11 dígitos se quebra por força bruta).
- cpf_cifrado: Fernet (AES-128-CBC + HMAC) com chave derivada de CPF_CHAVE. Reversível,
  para o gestor ver a versão mascarada.
"""

import base64
import hashlib
import hmac
import re
from functools import lru_cache

from cryptography.fernet import Fernet

from app.core.config import obter_configuracoes


def somente_digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor or "")


# ---------- CPF ----------


def _digito(digitos: str, peso_inicial: int) -> int:
    soma = sum(int(d) * peso for d, peso in zip(digitos, range(peso_inicial, 1, -1)))
    resto = soma * 10 % 11
    return 0 if resto == 10 else resto


def cpf_valido(cpf: str) -> bool:
    """Confere os dois dígitos verificadores e recusa sequências repetidas (111.111.111-11)."""
    digitos = somente_digitos(cpf)
    if len(digitos) != 11 or digitos == digitos[0] * 11:
        return False
    return _digito(digitos[:9], 10) == int(digitos[9]) and _digito(digitos[:10], 11) == int(digitos[10])


def mascarar_cpf(digitos: str) -> str:
    """123.456.789-09 vira ***.456.789-**: o suficiente para conferir, não para usar."""
    return f"***.{digitos[3:6]}.{digitos[6:9]}-**"


def hash_cpf(digitos: str) -> str:
    chave = obter_configuracoes().cpf_pepper.encode("utf-8")
    return hmac.new(chave, digitos.encode("utf-8"), hashlib.sha256).hexdigest()


@lru_cache
def _fernet(cpf_chave: str) -> Fernet:
    # SHA-256 da string configurada vira a chave de 32 bytes que o Fernet exige.
    # Assim qualquer valor aleatório gerado pelo Render serve.
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(cpf_chave.encode("utf-8")).digest()))


def cifrar_cpf(digitos: str) -> str:
    return _fernet(obter_configuracoes().cpf_chave).encrypt(digitos.encode("utf-8")).decode("ascii")


def decifrar_cpf(cifrado: str) -> str:
    return _fernet(obter_configuracoes().cpf_chave).decrypt(cifrado.encode("ascii")).decode("utf-8")


# ---------- Telefone ----------


def normalizar_celular(telefone: str) -> str | None:
    """Devolve o celular brasileiro em E.164 (+55DD9XXXXXXXX) ou None se não for celular válido."""
    digitos = somente_digitos(telefone)
    if len(digitos) == 13 and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) != 11:
        return None
    ddd, numero = digitos[:2], digitos[2:]
    if ddd[0] == "0" or ddd[1] == "0" or numero[0] != "9":
        return None
    return f"+55{digitos}"


def mascarar_telefone(e164: str) -> str:
    """+5511987654321 vira (11) 9****-4321."""
    return f"({e164[3:5]}) {e164[5]}****-{e164[-4:]}"
