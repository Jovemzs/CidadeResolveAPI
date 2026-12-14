import uuid

from sqlalchemy.orm import Session

from app.core.excecoes import Conflito, NaoEncontrado
from app.models import Foto, Usuario
from app.repositories.foto import FotoRepositorio
from app.repositories.ocorrencia import OcorrenciaRepositorio
from app.services.armazenamento import ArmazenamentoFotos
from app.services.imagem import validar_imagem
from app.services.permissoes import exigir_pode_modificar

MAXIMO_FOTOS_POR_OCORRENCIA = 5


class FotoServico:
    def __init__(self, db: Session, armazenamento: ArmazenamentoFotos):
        self.db = db
        self.armazenamento = armazenamento
        self.fotos = FotoRepositorio(db)
        self.ocorrencias = OcorrenciaRepositorio(db)

    def adicionar(self, ocorrencia_id: int, conteudo: bytes, usuario: Usuario) -> Foto:
        ocorrencia = self.ocorrencias.obter(ocorrencia_id)
        if ocorrencia is None:
            raise NaoEncontrado("Ocorrência não encontrada.", "OCORRENCIA_NAO_ENCONTRADA")
        exigir_pode_modificar(usuario, ocorrencia)

        imagem = validar_imagem(conteudo)
        if self.fotos.contar_por_ocorrencia(ocorrencia.id) >= MAXIMO_FOTOS_POR_OCORRENCIA:
            raise Conflito(
                f"A ocorrência já tem o máximo de {MAXIMO_FOTOS_POR_OCORRENCIA} fotos.",
                "LIMITE_DE_FOTOS",
            )

        nome_arquivo = f"{uuid.uuid4().hex}{imagem.extensao}"
        self.armazenamento.salvar(nome_arquivo, imagem.conteudo)
        try:
            foto = self.fotos.adicionar(
                Foto(
                    ocorrencia_id=ocorrencia.id,
                    nome_arquivo=nome_arquivo,
                    tipo_conteudo=imagem.tipo_conteudo,
                    tamanho_bytes=len(imagem.conteudo),
                )
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            self.armazenamento.excluir(nome_arquivo)
            raise
        return foto

    def arquivo(self, foto_id: int, usuario: Usuario) -> tuple[bytes, str]:
        foto = self.fotos.obter(foto_id)
        # Para quem não pode ver, a foto simplesmente não existe (não revela o id).
        if foto is None or not (usuario.eh_gestor or foto.ocorrencia.autor_id == usuario.id):
            raise NaoEncontrado("Foto não encontrada.", "FOTO_NAO_ENCONTRADA")
        conteudo = self.armazenamento.ler(foto.nome_arquivo)
        if conteudo is None:
            raise NaoEncontrado("Arquivo da foto não encontrado.", "FOTO_NAO_ENCONTRADA")
        return conteudo, foto.tipo_conteudo

    def excluir(self, foto_id: int, usuario: Usuario) -> None:
        foto = self.fotos.obter(foto_id)
        if foto is None:
            raise NaoEncontrado("Foto não encontrada.", "FOTO_NAO_ENCONTRADA")
        exigir_pode_modificar(usuario, foto.ocorrencia)
        nome_arquivo = foto.nome_arquivo
        self.fotos.excluir(foto)
        self.db.commit()
        self.armazenamento.excluir(nome_arquivo)
