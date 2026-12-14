import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import obter_configuracoes
from app.core.excecoes import Conflito, DadosInvalidos, NaoAutenticado, NaoEncontrado
from app.db.base import agora
from app.models import Categoria, Foto, HistoricoStatus, Ocorrencia, Reporte, StatusOcorrencia, Usuario
from app.repositories.auditoria import AuditoriaRepositorio
from app.repositories.categoria import CategoriaRepositorio
from app.repositories.historico_status import HistoricoStatusRepositorio
from app.repositories.ocorrencia import OcorrenciaRepositorio
from app.repositories.reporte import FotoRepositorio, ReporteRepositorio
from app.repositories.usuario import UsuarioRepositorio
from app.schemas.ocorrencia import (
    OcorrenciaAlteracao,
    OcorrenciaCriacao,
    OcorrenciaSaida,
    ProximaSaida,
    StatusEntrada,
)
from app.services.armazenamento import ArmazenamentoFotos
from app.services.imagem import ImagemValidada, validar_imagem
from app.services.permissoes import exigir_cidadao_verificado, exigir_gestor
from app.services.termometro import NivelTermometro, intervalo

MINIMO_FOTOS_POR_REPORTE = 1
MAXIMO_FOTOS_POR_REPORTE = 5

TRANSICOES: dict[StatusOcorrencia, set[StatusOcorrencia]] = {
    StatusOcorrencia.ABERTA: {StatusOcorrencia.EM_ANALISE, StatusOcorrencia.REJEITADA},
    StatusOcorrencia.EM_ANALISE: {StatusOcorrencia.EM_ATENDIMENTO, StatusOcorrencia.REJEITADA},
    StatusOcorrencia.EM_ATENDIMENTO: {StatusOcorrencia.RESOLVIDA},
    StatusOcorrencia.RESOLVIDA: set(),
    StatusOcorrencia.REJEITADA: set(),
}


def validar_fotos(arquivos: list[bytes]) -> list[ImagemValidada]:
    """Todas as fotos são conferidas antes de qualquer gravação: ou entram todas, ou nenhuma."""
    if len(arquivos) < MINIMO_FOTOS_POR_REPORTE:
        raise DadosInvalidos("Envie pelo menos uma foto do problema.", "FOTO_OBRIGATORIA")
    if len(arquivos) > MAXIMO_FOTOS_POR_REPORTE:
        raise DadosInvalidos(
            f"Envie no máximo {MAXIMO_FOTOS_POR_REPORTE} fotos por reporte.", "LIMITE_DE_FOTOS"
        )
    return [validar_imagem(conteudo) for conteudo in arquivos]


def _campos_editaveis(ocorrencia: Ocorrencia) -> dict:
    """Retrato dos campos que o gestor pode mudar, em tipos que cabem em JSON."""
    return {
        "titulo": ocorrencia.titulo,
        "descricao": ocorrencia.descricao,
        "categoria_id": ocorrencia.categoria_id,
        "endereco": ocorrencia.endereco,
        "bairro": ocorrencia.bairro,
        "latitude": float(ocorrencia.latitude),
        "longitude": float(ocorrencia.longitude),
    }


class GravadorDeFotos:
    """Salva os arquivos e lembra o que salvou, para desfazer se a transação falhar."""

    def __init__(self, armazenamento: ArmazenamentoFotos):
        self.armazenamento = armazenamento
        self.salvos: list[str] = []

    def gravar(self, reporte_id: int, imagens: list[ImagemValidada]) -> list[Foto]:
        fotos = []
        for imagem in imagens:
            nome = f"{uuid.uuid4().hex}{imagem.extensao}"
            self.armazenamento.salvar(nome, imagem.conteudo)
            self.salvos.append(nome)
            fotos.append(
                Foto(
                    reporte_id=reporte_id,
                    nome_arquivo=nome,
                    tipo_conteudo=imagem.tipo_conteudo,
                    tamanho_bytes=len(imagem.conteudo),
                )
            )
        return fotos

    def desfazer(self) -> None:
        for nome in self.salvos:
            self.armazenamento.excluir(nome)


class OcorrenciaServico:
    def __init__(self, db: Session, armazenamento: ArmazenamentoFotos):
        self.db = db
        self.armazenamento = armazenamento
        self.ocorrencias = OcorrenciaRepositorio(db)
        self.reportes = ReporteRepositorio(db)
        self.fotos = FotoRepositorio(db)
        self.categorias = CategoriaRepositorio(db)
        self.historicos = HistoricoStatusRepositorio(db)
        self.usuarios = UsuarioRepositorio(db)
        self.auditoria = AuditoriaRepositorio(db)

    # ---------- Consultas públicas ----------

    def listar(
        self,
        *,
        bairro: str | None,
        categoria_id: int | None,
        status: StatusOcorrencia | None,
        nivel_termometro: NivelTermometro | None,
        ordem: str,
        minhas: bool,
        usuario: Usuario | None,
        pagina: int,
        tamanho: int,
    ) -> tuple[list[tuple[Ocorrencia, int]], int]:
        reportadas_por = None
        if minhas:
            if usuario is None:
                raise NaoAutenticado("O filtro 'minhas' exige login.")
            reportadas_por = usuario.id
        minimo, maximo = intervalo(nivel_termometro) if nivel_termometro else (None, None)
        return self.ocorrencias.listar(
            bairro=bairro,
            categoria_id=categoria_id,
            status=status,
            reportadas_por=reportadas_por,
            total_minimo=minimo,
            total_maximo=maximo,
            ordem=ordem,
            pagina=pagina,
            tamanho=tamanho,
        )

    def reportadas_por(self, usuario: Usuario | None, ocorrencia_ids: list[int]) -> set[int] | None:
        """Quais destas o cidadão já reportou. None quando não se aplica (visitante ou gestor)."""
        if usuario is None or usuario.eh_gestor:
            return None
        return self.reportes.ocorrencias_reportadas(usuario.id, ocorrencia_ids)

    def obter(self, ocorrencia_id: int) -> Ocorrencia:
        ocorrencia = self.ocorrencias.obter(ocorrencia_id)
        if ocorrencia is None:
            raise NaoEncontrado("Problema não encontrado.", "OCORRENCIA_NAO_ENCONTRADA")
        return ocorrencia

    def obter_com_total(self, ocorrencia_id: int) -> tuple[Ocorrencia, int]:
        ocorrencia = self.obter(ocorrencia_id)
        return ocorrencia, self.ocorrencias.total_reportes(ocorrencia.id)

    def proximas(
        self, latitude: float, longitude: float, categoria_id: int
    ) -> list[tuple[Ocorrencia, float, int]]:
        raio = obter_configuracoes().raio_duplicidade_metros
        return self.ocorrencias.proximas(latitude, longitude, categoria_id, raio)

    def historico(self, ocorrencia_id: int) -> list[HistoricoStatus]:
        self.obter(ocorrencia_id)
        return self.historicos.listar_por_ocorrencia(ocorrencia_id)

    # ---------- Reportar ----------

    def criar(self, dados: OcorrenciaCriacao, arquivos: list[bytes], usuario: Usuario) -> Ocorrencia:
        """Cria o problema e o primeiro reporte, com as fotos, numa única transação."""
        exigir_cidadao_verificado(usuario)
        categoria = self._obter_categoria_ativa(dados.categoria_id)
        imagens = validar_fotos(arquivos)

        # Serializa as criações do mesmo cidadão: dois envios simultâneos não driblam a checagem.
        self.usuarios.travar(usuario.id)
        candidatos = self.proximas(dados.latitude, dados.longitude, categoria.id)
        ja_reportadas = self.reportes.ocorrencias_reportadas(usuario.id, [o.id for o, _, _ in candidatos])
        if ja_reportadas:
            self.db.rollback()
            # Anti-trapaça: não dá para abrir "outro" problema colado ao que você já reportou.
            raise Conflito(
                "Você já reportou este problema. Cada pessoa pode reportar um problema uma única vez.",
                "REPORTE_DUPLICADO",
                ocorrencia_id=min(ja_reportadas),
            )
        if candidatos and not dados.forcar_nova:
            self.db.rollback()
            raise Conflito(
                "Já existe um problema parecido aqui perto. Confira se é o mesmo antes de criar outro.",
                "PROBLEMA_PROXIMO_EXISTENTE",
                candidatos=[
                    ProximaSaida(
                        **OcorrenciaSaida.de(o, total, eu_reportei=False).model_dump(),
                        distancia_metros=round(distancia, 1),
                    ).model_dump(mode="json")
                    for o, distancia, total in candidatos
                ],
            )

        gravador = GravadorDeFotos(self.armazenamento)
        try:
            ocorrencia = self.ocorrencias.adicionar(
                Ocorrencia(
                    titulo=dados.titulo,
                    descricao=dados.descricao,
                    categoria=categoria,
                    criado_por_id=usuario.id,
                    status=StatusOcorrencia.ABERTA,
                    endereco=dados.endereco,
                    bairro=dados.bairro,
                    latitude=dados.latitude,
                    longitude=dados.longitude,
                )
            )
            reporte = self.reportes.adicionar(
                Reporte(ocorrencia_id=ocorrencia.id, usuario_id=usuario.id, descricao=dados.descricao)
            )
            self.db.add_all(gravador.gravar(reporte.id, imagens))
            self.historicos.adicionar(
                HistoricoStatus(
                    ocorrencia_id=ocorrencia.id,
                    status_anterior=None,
                    status_novo=StatusOcorrencia.ABERTA,
                    alterado_por_id=usuario.id,
                )
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            gravador.desfazer()
            raise
        return self.obter(ocorrencia.id)

    def reportar(
        self, ocorrencia_id: int, descricao: str, arquivos: list[bytes], usuario: Usuario
    ) -> Reporte:
        """Junta o reporte do cidadão a um problema que já existe."""
        exigir_cidadao_verificado(usuario)
        imagens = validar_fotos(arquivos)
        self.ocorrencias.travar(ocorrencia_id, compartilhado=True)
        ocorrencia = self.obter(ocorrencia_id)
        if ocorrencia.finalizada:
            self.db.rollback()
            raise Conflito(
                "Este problema já foi encerrado e não recebe novos reportes. "
                "Se ele voltou, registre um problema novo.",
                "PROBLEMA_ENCERRADO",
            )
        if self.reportes.existe(ocorrencia.id, usuario.id):
            self.db.rollback()
            raise Conflito("Você já reportou este problema.", "REPORTE_DUPLICADO")

        gravador = GravadorDeFotos(self.armazenamento)
        try:
            reporte = self.reportes.adicionar(
                Reporte(ocorrencia_id=ocorrencia.id, usuario_id=usuario.id, descricao=descricao)
            )
            self.db.add_all(gravador.gravar(reporte.id, imagens))
            self.db.commit()
        except IntegrityError:
            # Dois envios simultâneos da mesma pessoa: o UNIQUE do banco barra o segundo.
            self.db.rollback()
            gravador.desfazer()
            raise Conflito("Você já reportou este problema.", "REPORTE_DUPLICADO")
        except Exception:
            self.db.rollback()
            gravador.desfazer()
            raise
        return reporte

    # ---------- Gestor ----------

    def alterar(self, ocorrencia_id: int, dados: OcorrenciaAlteracao, usuario: Usuario) -> Ocorrencia:
        exigir_gestor(usuario)
        ocorrencia = self.obter(ocorrencia_id)
        antes = _campos_editaveis(ocorrencia)
        if dados.categoria_id != ocorrencia.categoria_id:
            ocorrencia.categoria = self._obter_categoria_ativa(dados.categoria_id)
        ocorrencia.titulo = dados.titulo
        ocorrencia.descricao = dados.descricao
        ocorrencia.endereco = dados.endereco
        ocorrencia.bairro = dados.bairro
        ocorrencia.latitude = dados.latitude
        ocorrencia.longitude = dados.longitude
        self.db.flush()
        depois = _campos_editaveis(ocorrencia)
        mudou = {campo: {"antes": antes[campo], "depois": depois[campo]} for campo in antes if antes[campo] != depois[campo]}
        self.auditoria.registrar("PROBLEMA_ALTERADO", usuario.id, "ocorrencia", ocorrencia.id, mudou)
        self.db.commit()
        return self.obter(ocorrencia.id)

    def excluir(self, ocorrencia_id: int, usuario: Usuario) -> None:
        exigir_gestor(usuario)
        ocorrencia = self.obter(ocorrencia_id)
        arquivos = self.fotos.arquivos_da_ocorrencia(ocorrencia.id)
        self.auditoria.registrar(
            "PROBLEMA_EXCLUIDO",
            usuario.id,
            "ocorrencia",
            ocorrencia.id,
            {"titulo": ocorrencia.titulo, "reportes": self.ocorrencias.total_reportes(ocorrencia.id)},
        )
        self.ocorrencias.excluir(ocorrencia)
        self.db.commit()
        for nome_arquivo in arquivos:
            self.armazenamento.excluir(nome_arquivo)

    def reportes_para_gestor(self, ocorrencia_id: int, usuario: Usuario) -> list[Reporte]:
        exigir_gestor(usuario)
        self.obter(ocorrencia_id)
        return self.reportes.listar_da_ocorrencia(ocorrencia_id)

    def mudar_status(self, ocorrencia_id: int, dados: StatusEntrada, usuario: Usuario) -> Ocorrencia:
        exigir_gestor(usuario)
        self.ocorrencias.travar(ocorrencia_id)
        ocorrencia = self.obter(ocorrencia_id)
        self.db.refresh(ocorrencia)
        atual, novo = ocorrencia.status, dados.status
        if novo not in TRANSICOES[atual]:
            self.db.rollback()
            raise Conflito(
                f"Não é possível ir de {atual.value} para {novo.value}.", "TRANSICAO_INVALIDA"
            )
        if novo == StatusOcorrencia.REJEITADA and not dados.comentario:
            self.db.rollback()
            raise DadosInvalidos(
                "É obrigatório informar um comentário ao rejeitar.", "COMENTARIO_OBRIGATORIO"
            )
        ocorrencia.status = novo
        if novo == StatusOcorrencia.RESOLVIDA:
            ocorrencia.resolvido_em = agora()
        self.historicos.adicionar(
            HistoricoStatus(
                ocorrencia_id=ocorrencia.id,
                status_anterior=atual,
                status_novo=novo,
                alterado_por_id=usuario.id,
                comentario=dados.comentario or None,
            )
        )
        self.auditoria.registrar(
            "STATUS_ALTERADO", usuario.id, "ocorrencia", ocorrencia.id, {"de": atual.value, "para": novo.value}
        )
        self.db.commit()
        return self.obter(ocorrencia.id)

    def mesclar(self, destino_id: int, origem_id: int, usuario: Usuario) -> Ocorrencia:
        """Junta dois registros do mesmo problema: os reportes da origem passam para o destino.

        Quem reportou os dois fica só com o reporte do destino (o da origem é descartado,
        com as fotos), para continuar contando uma vez só. A origem é excluída.
        """
        exigir_gestor(usuario)
        if destino_id == origem_id:
            raise DadosInvalidos("Escolha dois problemas diferentes para mesclar.", "MESCLAGEM_INVALIDA")
        # Trava os dois sempre na mesma ordem (menor id primeiro): duas mesclagens cruzadas
        # simultâneas esperam uma pela outra em vez de travarem para sempre (deadlock).
        for ocorrencia_id in sorted((destino_id, origem_id)):
            self.ocorrencias.travar(ocorrencia_id)
        destino, origem = self.obter(destino_id), self.obter(origem_id)
        self.db.refresh(destino)
        self.db.refresh(origem)
        if destino.finalizada or origem.finalizada:
            self.db.rollback()
            raise Conflito("Só é possível mesclar problemas que ainda não foram encerrados.", "PROBLEMA_ENCERRADO")

        quem_ja_reportou = {reporte.usuario_id for reporte in destino.reportes}
        movidos, descartados, arquivos_descartados = 0, 0, []
        for reporte in list(origem.reportes):
            if reporte.usuario_id in quem_ja_reportou:
                arquivos_descartados += [foto.nome_arquivo for foto in reporte.fotos]
                self.db.delete(reporte)
                descartados += 1
            else:
                reporte.ocorrencia = destino
                movidos += 1
        self.db.flush()
        self.auditoria.registrar(
            "PROBLEMA_MESCLADO",
            usuario.id,
            "ocorrencia",
            destino.id,
            {
                "origem_id": origem.id,
                "origem_titulo": origem.titulo,
                "reportes_movidos": movidos,
                "reportes_descartados": descartados,
            },
        )
        self.ocorrencias.excluir(origem)
        self.db.commit()
        for nome_arquivo in arquivos_descartados:
            self.armazenamento.excluir(nome_arquivo)
        return self.obter(destino.id)

    def _obter_categoria_ativa(self, categoria_id: int) -> Categoria:
        categoria = self.categorias.obter(categoria_id)
        if categoria is None or not categoria.ativa:
            raise DadosInvalidos("Categoria inexistente ou inativa.", "CATEGORIA_INVALIDA")
        return categoria
