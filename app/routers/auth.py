from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, UploadFile, status
from pydantic import Field

from app.core.config import obter_configuracoes
from app.core.dependencias import (
    UsuarioAtual,
    ip_do_cliente,
    limitar_por_ip,
    limitar_por_usuario,
    obter_auth_servico,
    obter_reporte_servico,
)
from app.routers.arquivos import ler_upload, resposta_arquivo_privado
from app.schemas.usuario import (
    CodigoEntrada,
    EnvioCodigoSaida,
    LoginEntrada,
    TokenSaida,
    UsuarioRegistro,
    UsuarioSaida,
)
from app.schemas.ocorrencia import MeuReporteSaida
from app.services.auth import VALIDADE_CODIGO, AuthServico
from app.services.reporte import ReporteServico

router = APIRouter(prefix="/auth", tags=["Autenticação"])

Servico = Annotated[AuthServico, Depends(obter_auth_servico)]


class RegistroFormulario(UsuarioRegistro):
    """Os campos do cadastro mais a foto, todos no mesmo formulário multipart."""

    foto: UploadFile = Field(description="Foto de perfil: JPEG, PNG ou WebP de até 5 MB")


@router.post(
    "/registro",
    response_model=UsuarioSaida,
    status_code=status.HTTP_201_CREATED,
    summary="Cria usuário cidadão (multipart, com foto de perfil)",
    dependencies=[limitar_por_ip("registro", 10, 600)],
)
def registrar(dados: Annotated[RegistroFormulario, Form()], servico: Servico):
    return UsuarioSaida.de(servico.registrar(dados, ler_upload(dados.foto)))


@router.post(
    "/login",
    response_model=TokenSaida,
    summary="Devolve token JWT",
    dependencies=[limitar_por_ip("login", 10, 60)],
)
def login(dados: LoginEntrada, request: Request, servico: Servico):
    return TokenSaida(access_token=servico.autenticar(dados.email, dados.senha, ip_do_cliente(request)))


@router.get("/eu", response_model=UsuarioSaida, summary="Dados do usuário logado")
def eu(usuario: UsuarioAtual):
    return UsuarioSaida.de(usuario)


@router.get("/eu/foto", summary="Foto de perfil do usuário logado (privada)")
def minha_foto(usuario: UsuarioAtual, servico: Servico):
    return resposta_arquivo_privado(*servico.foto_perfil(usuario))


@router.get(
    "/eu/reportes", response_model=list[MeuReporteSaida], summary="Meus reportes, com fotos"
)
def meus_reportes(
    usuario: UsuarioAtual, servico: Annotated[ReporteServico, Depends(obter_reporte_servico)]
):
    return [MeuReporteSaida.de(reporte) for reporte in servico.meus(usuario)]


@router.post(
    "/telefone/enviar-codigo",
    response_model=EnvioCodigoSaida,
    response_model_exclude_none=True,
    summary="Envia o código de verificação por SMS (simulado)",
    dependencies=[limitar_por_ip("enviar-codigo", 20, 600), limitar_por_usuario("enviar-codigo", 5, 3600)],
)
def enviar_codigo(usuario: UsuarioAtual, servico: Servico):
    codigo = servico.enviar_codigo(usuario)
    return EnvioCodigoSaida(
        mensagem="Enviamos um código de 6 números por SMS para o seu celular.",
        expira_em_segundos=int(VALIDADE_CODIGO.total_seconds()),
        codigo_dev=codigo if (obter_configuracoes().eh_dev or obter_configuracoes().sms_codigo_na_tela) else None,
    )


@router.post(
    "/telefone/confirmar",
    response_model=UsuarioSaida,
    summary="Confirma o código recebido por SMS",
    dependencies=[limitar_por_ip("confirmar-codigo", 30, 600)],
)
def confirmar_codigo(dados: CodigoEntrada, usuario: UsuarioAtual, servico: Servico):
    return UsuarioSaida.de(servico.confirmar_codigo(usuario, dados.codigo))
