import uuid

from sqlalchemy.orm import Session

from app.core.excecoes import Conflito, NaoEncontrado
from app.models import Foto, Reporte, Usuario
from app.repositories.ocorrencia import OcorrenciaRepositorio
from app.repositories.reporte import FotoRepositorio, ReporteRepositorio
from app.services.armazenamento import ArmazenamentoFotos
from app.services.imagem import validar_imagem
from app.services.ocorrencia import MAXIMO_FOTOS_POR_REPORTE
from app.services.permissoes import exigir_problema_aberto


class ReporteServico:
    """O que o autor faz com o próprio reporte, e o acesso às fotos.

    Toda busca por reporte ou foto de cidadão leva o dono na consulta: o recurso de outra
    pessoa responde 404, como se não existisse.
    """

    def __init__(self, db: Session, armazenamento: ArmazenamentoFotos):
        self.db = db
        self.armazenamento = armazenamento
        self.reportes = ReporteRepositorio(db)
        self.fotos = FotoRepositorio(db)
        self.ocorrencias = OcorrenciaRepositorio(db)

    def _meu_reporte(self, reporte_id: int, usuario: Usuario) -> Reporte:
        reporte = self.reportes.obter_do_usuario(reporte_id, usuario.id)
        if reporte is None:
            raise NaoEncontrado("Reporte não encontrado.", "REPORTE_NAO_ENCONTRADO")
        return reporte

    def meus(self, usuario: Usuario) -> list[Reporte]:
        return self.reportes.listar_do_usuario(usuario.id)

    def obter(self, reporte_id: int, usuario: Usuario) -> Reporte:
        return self._meu_reporte(reporte_id, usuario)

    def alterar(self, reporte_id: int, descricao: str, usuario: Usuario) -> Reporte:
        reporte = self._meu_reporte(reporte_id, usuario)
        exigir_problema_aberto(reporte.ocorrencia)
        reporte.descricao = descricao
        self.db.commit()
        return self._meu_reporte(reporte.id, usuario)

    def excluir(self, reporte_id: int, usuario: Usuario) -> None:
        """Exclui o reporte. Se era o único do problema, o problema vai junto."""
        reporte = self._meu_reporte(reporte_id, usuario)
        self.ocorrencias.travar(reporte.ocorrencia_id)
        self.db.refresh(reporte.ocorrencia)
        exigir_problema_aberto(reporte.ocorrencia)
        arquivos = [foto.nome_arquivo for foto in reporte.fotos]
        if self.ocorrencias.total_reportes(reporte.ocorrencia_id) <= 1:
            self.ocorrencias.excluir(reporte.ocorrencia)
        else:
            self.reportes.excluir(reporte)
        self.db.commit()
        for nome in arquivos:
            self.armazenamento.excluir(nome)

    def adicionar_foto(self, reporte_id: int, conteudo: bytes, usuario: Usuario) -> Foto:
        reporte = self._meu_reporte(reporte_id, usuario)
        exigir_problema_aberto(reporte.ocorrencia)
        imagem = validar_imagem(conteudo)
        if self.fotos.contar_do_reporte(reporte.id) >= MAXIMO_FOTOS_POR_REPORTE:
            raise Conflito(
                f"O reporte já tem o máximo de {MAXIMO_FOTOS_POR_REPORTE} fotos.", "LIMITE_DE_FOTOS"
            )
        nome = f"{uuid.uuid4().hex}{imagem.extensao}"
        self.armazenamento.salvar(nome, imagem.conteudo)
        try:
            foto = self.fotos.adicionar(
                Foto(
                    reporte_id=reporte.id,
                    nome_arquivo=nome,
                    tipo_conteudo=imagem.tipo_conteudo,
                    tamanho_bytes=len(imagem.conteudo),
                )
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            self.armazenamento.excluir(nome)
            raise
        return foto

    def excluir_foto(self, foto_id: int, usuario: Usuario) -> None:
        foto = self.fotos.obter(foto_id)
        if foto is None or foto.reporte.usuario_id != usuario.id:
            raise NaoEncontrado("Foto não encontrada.", "FOTO_NAO_ENCONTRADA")
        exigir_problema_aberto(foto.reporte.ocorrencia)
        if self.fotos.contar_do_reporte(foto.reporte_id) <= 1:
            raise Conflito(
                "O reporte precisa de pelo menos uma foto. Envie outra antes de remover esta.",
                "FOTO_OBRIGATORIA",
            )
        nome = foto.nome_arquivo
        self.fotos.excluir(foto)
        self.db.commit()
        self.armazenamento.excluir(nome)

    def arquivo_foto(self, foto_id: int, usuario: Usuario) -> tuple[bytes, str]:
        """O arquivo da foto: só para o autor do reporte ou para o gestor."""
        foto = self.fotos.obter(foto_id)
        if foto is None or not (usuario.eh_gestor or foto.reporte.usuario_id == usuario.id):
            raise NaoEncontrado("Foto não encontrada.", "FOTO_NAO_ENCONTRADA")
        conteudo = self.armazenamento.ler(foto.nome_arquivo)
        if conteudo is None:
            raise NaoEncontrado("Arquivo da foto não encontrado.", "FOTO_NAO_ENCONTRADA")
        return conteudo, foto.tipo_conteudo
