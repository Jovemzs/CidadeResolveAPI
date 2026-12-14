from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Foto, Reporte


class ReporteRepositorio:
    def __init__(self, db: Session):
        self.db = db

    def obter_do_usuario(self, reporte_id: int, usuario_id: int) -> Reporte | None:
        """O dono entra na consulta: o reporte de outra pessoa simplesmente não é encontrado."""
        consulta = (
            select(Reporte)
            .where(Reporte.id == reporte_id, Reporte.usuario_id == usuario_id)
            .options(joinedload(Reporte.ocorrencia), selectinload(Reporte.fotos))
        )
        return self.db.scalar(consulta)

    def existe(self, ocorrencia_id: int, usuario_id: int) -> bool:
        consulta = select(Reporte.id).where(
            Reporte.ocorrencia_id == ocorrencia_id, Reporte.usuario_id == usuario_id
        )
        return self.db.scalar(consulta) is not None

    def ocorrencias_reportadas(self, usuario_id: int, ocorrencia_ids: list[int]) -> set[int]:
        if not ocorrencia_ids:
            return set()
        consulta = select(Reporte.ocorrencia_id).where(
            Reporte.usuario_id == usuario_id, Reporte.ocorrencia_id.in_(ocorrencia_ids)
        )
        return set(self.db.scalars(consulta))

    def listar_do_usuario(self, usuario_id: int) -> list[Reporte]:
        consulta = (
            select(Reporte)
            .where(Reporte.usuario_id == usuario_id)
            .options(joinedload(Reporte.ocorrencia), selectinload(Reporte.fotos))
            .order_by(Reporte.criado_em.desc(), Reporte.id.desc())
        )
        return list(self.db.scalars(consulta))

    def listar_da_ocorrencia(self, ocorrencia_id: int) -> list[Reporte]:
        consulta = (
            select(Reporte)
            .where(Reporte.ocorrencia_id == ocorrencia_id)
            .options(joinedload(Reporte.usuario), selectinload(Reporte.fotos))
            .order_by(Reporte.criado_em, Reporte.id)
        )
        return list(self.db.scalars(consulta))

    def adicionar(self, reporte: Reporte) -> Reporte:
        self.db.add(reporte)
        self.db.flush()
        return reporte

    def excluir(self, reporte: Reporte) -> None:
        self.db.delete(reporte)
        self.db.flush()


class FotoRepositorio:
    def __init__(self, db: Session):
        self.db = db

    def obter(self, foto_id: int) -> Foto | None:
        consulta = (
            select(Foto)
            .where(Foto.id == foto_id)
            .options(joinedload(Foto.reporte).joinedload(Reporte.ocorrencia))
        )
        return self.db.scalar(consulta)

    def contar_do_reporte(self, reporte_id: int) -> int:
        return self.db.scalar(select(func.count(Foto.id)).where(Foto.reporte_id == reporte_id)) or 0

    def arquivos_da_ocorrencia(self, ocorrencia_id: int) -> list[str]:
        consulta = (
            select(Foto.nome_arquivo)
            .join(Reporte, Reporte.id == Foto.reporte_id)
            .where(Reporte.ocorrencia_id == ocorrencia_id)
        )
        return list(self.db.scalars(consulta))

    def adicionar(self, foto: Foto) -> Foto:
        self.db.add(foto)
        self.db.flush()
        return foto

    def excluir(self, foto: Foto) -> None:
        self.db.delete(foto)
        self.db.flush()
