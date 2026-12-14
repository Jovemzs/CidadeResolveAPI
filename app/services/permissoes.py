from app.core.excecoes import Conflito, SemPermissao
from app.models import Ocorrencia, StatusOcorrencia, Usuario


def exigir_gestor(usuario: Usuario) -> None:
    if not usuario.eh_gestor:
        raise SemPermissao("Ação restrita a gestores.")


def exigir_cidadao_verificado(usuario: Usuario) -> None:
    """Só cidadão com celular verificado reporta. O gestor não é voz do cidadão."""
    if usuario.eh_gestor:
        raise SemPermissao("Gestores não registram reportes: eles atendem os problemas.")
    if not usuario.telefone_verificado:
        raise SemPermissao(
            "Confirme seu celular antes de reportar um problema.", "TELEFONE_NAO_VERIFICADO"
        )


def exigir_problema_aberto(ocorrencia: Ocorrencia) -> None:
    """O autor só mexe no próprio reporte enquanto o problema não entrou em análise."""
    if ocorrencia.status != StatusOcorrencia.ABERTA:
        raise Conflito(
            "O problema já está em atendimento: o reporte não pode mais ser alterado.",
            "PROBLEMA_NAO_ESTA_ABERTO",
        )
