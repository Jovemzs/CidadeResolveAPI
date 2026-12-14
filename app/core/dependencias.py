import os
from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import obter_configuracoes
from app.core.excecoes import NaoAutenticado
from app.core.limites import Limitador
from app.db.sessao import SessaoLocal
from app.models import Usuario
from app.services.armazenamento import ArmazenamentoFotos, criar_armazenamento
from app.services.auditoria import AuditoriaServico
from app.services.auth import AuthServico
from app.services.categoria import CategoriaServico
from app.services.indicadores import IndicadoresServico
from app.services.ocorrencia import OcorrenciaServico
from app.services.reporte import ReporteServico
from app.services.sms import EnvioSms, SmsSimulado

esquema_bearer = HTTPBearer(auto_error=False, description="Token JWT obtido em /api/v1/auth/login")


def obter_db() -> Iterator[Session]:
    db = SessaoLocal()
    try:
        yield db
    finally:
        db.close()


SessaoDb = Annotated[Session, Depends(obter_db)]
Credenciais = Annotated[HTTPAuthorizationCredentials | None, Depends(esquema_bearer)]


@lru_cache
def obter_armazenamento() -> ArmazenamentoFotos:
    return criar_armazenamento(obter_configuracoes())


Armazenamento = Annotated[ArmazenamentoFotos, Depends(obter_armazenamento)]


@lru_cache
def obter_sms() -> EnvioSms:
    return SmsSimulado()


def obter_auth_servico(
    db: SessaoDb, armazenamento: Armazenamento, sms: Annotated[EnvioSms, Depends(obter_sms)]
) -> AuthServico:
    return AuthServico(db, armazenamento, sms)


def obter_categoria_servico(db: SessaoDb) -> CategoriaServico:
    return CategoriaServico(db)


def obter_ocorrencia_servico(db: SessaoDb, armazenamento: Armazenamento) -> OcorrenciaServico:
    return OcorrenciaServico(db, armazenamento)


def obter_reporte_servico(db: SessaoDb, armazenamento: Armazenamento) -> ReporteServico:
    return ReporteServico(db, armazenamento)


def obter_indicadores_servico(db: SessaoDb) -> IndicadoresServico:
    return IndicadoresServico(db)


def obter_auditoria_servico(db: SessaoDb) -> AuditoriaServico:
    return AuditoriaServico(db)


def obter_usuario_opcional(
    credenciais: Credenciais, servico: Annotated[AuthServico, Depends(obter_auth_servico)]
) -> Usuario | None:
    """Sem token devolve None; com token inválido levanta NaoAutenticado."""
    if credenciais is None:
        return None
    return servico.usuario_do_token(credenciais.credentials)


def obter_usuario_atual(
    usuario: Annotated[Usuario | None, Depends(obter_usuario_opcional)],
) -> Usuario:
    if usuario is None:
        raise NaoAutenticado("Autenticação necessária.")
    return usuario


UsuarioAtual = Annotated[Usuario, Depends(obter_usuario_atual)]
UsuarioOpcional = Annotated[Usuario | None, Depends(obter_usuario_opcional)]


# ---------- Limite de requisições ----------


@lru_cache
def obter_limitador() -> Limitador:
    return Limitador(ativo=obter_configuracoes().limites_ativos)


def ip_do_cliente(request: Request) -> str:
    # Na Vercel, o proxy dela sobrescreve X-Real-IP com o IP de quem chamou (o cliente
    # não consegue forjar). Fora dela, só o uvicorn (--proxy-headers) decide.
    if os.environ.get("VERCEL") and request.headers.get("x-real-ip"):
        return request.headers["x-real-ip"]
    # Atrás do proxy do Render, o uvicorn (--proxy-headers) já põe aqui o IP de quem chamou.
    return request.client.host if request.client else "desconhecido"


def limitar_por_ip(nome: str, maximo: int, janela_segundos: int):
    def dependencia(request: Request, limitador: Annotated[Limitador, Depends(obter_limitador)]):
        limitador.registrar(f"{nome}:ip:{ip_do_cliente(request)}", maximo, janela_segundos)

    return Depends(dependencia)


def limitar_por_usuario(nome: str, maximo: int, janela_segundos: int):
    def dependencia(usuario: UsuarioAtual, limitador: Annotated[Limitador, Depends(obter_limitador)]):
        limitador.registrar(f"{nome}:usuario:{usuario.id}", maximo, janela_segundos)

    return Depends(dependencia)
