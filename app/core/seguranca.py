import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import obter_configuracoes
from app.core.excecoes import NaoAutenticado

ALGORITMO = "HS256"


def gerar_hash_senha(senha: str) -> str:
    return bcrypt.hashpw(senha.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verificar_senha(senha: str, senha_hash: str) -> bool:
    try:
        return bcrypt.checkpw(senha.encode("utf-8"), senha_hash.encode("utf-8"))
    except ValueError:
        return False


# Um hash bcrypt válido de uma senha aleatória: o login com e-mail inexistente gasta o
# mesmo tempo que o com senha errada, e não revela pela demora se a conta existe.
HASH_FALSO = bcrypt.hashpw(uuid.uuid4().hex.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def criar_token(usuario_id: int, papel: str) -> str:
    """JWT com sub, papel, iat, exp e jti (identificador único do token).

    O papel vai no token só como informação para o cliente: a autorização sempre relê
    o usuário no banco, então rebaixar um gestor vale na hora.
    """
    config = obter_configuracoes()
    emitido_em = datetime.now(timezone.utc)
    dados = {
        "sub": str(usuario_id),
        "papel": papel,
        "iat": emitido_em,
        "exp": emitido_em + timedelta(minutes=config.jwt_expira_minutos),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(dados, config.jwt_secret, algorithm=ALGORITMO)


def ler_token(token: str) -> int:
    """Devolve o id do usuário do token ou levanta NaoAutenticado.

    O algoritmo é fixo (recusa alg=none e troca de algoritmo) e exp, iat e sub são
    obrigatórios: token sem validade não é aceito.
    """
    try:
        dados = jwt.decode(
            token,
            obter_configuracoes().jwt_secret,
            algorithms=[ALGORITMO],
            options={"require": ["exp", "iat", "sub"]},
        )
        return int(dados["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise NaoAutenticado("Token inválido ou expirado.", "TOKEN_INVALIDO")
