import math
from datetime import datetime

from sqlalchemy import Float, Select, and_, case, cast, func, select
from sqlalchemy.orm import Session, joinedload

from app.models import STATUS_FINAIS, Categoria, Ocorrencia, Reporte, StatusOcorrencia

RAIO_TERRA_METROS = 6_371_000
METROS_POR_GRAU_LATITUDE = 111_320

ORDENS = ("recentes", "mais_reportadas", "mais_antigas_abertas")


def subconsulta_contagem():
    """Número de reportes por ocorrência, numa única consulta agregada (sem N+1)."""
    return (
        select(Reporte.ocorrencia_id, func.count(Reporte.id).label("total"))
        .group_by(Reporte.ocorrencia_id)
        .subquery("contagem")
    )


def distancia_metros(latitude: float, longitude: float):
    """Expressão SQL da distância (Haversine) entre o ponto dado e a ocorrência."""
    lat1, lon1 = math.radians(latitude), math.radians(longitude)
    lat2 = func.radians(cast(Ocorrencia.latitude, Float))
    lon2 = func.radians(cast(Ocorrencia.longitude, Float))
    a = func.power(func.sin((lat2 - lat1) / 2), 2) + math.cos(lat1) * func.cos(lat2) * func.power(
        func.sin((lon2 - lon1) / 2), 2
    )
    return 2 * RAIO_TERRA_METROS * func.asin(func.least(1.0, func.sqrt(a)))


class OcorrenciaRepositorio:
    def __init__(self, db: Session):
        self.db = db

    def obter(self, ocorrencia_id: int) -> Ocorrencia | None:
        consulta = (
            select(Ocorrencia)
            .where(Ocorrencia.id == ocorrencia_id)
            .options(joinedload(Ocorrencia.categoria))
        )
        return self.db.scalar(consulta)

    def travar(self, ocorrencia_id: int, compartilhado: bool = False) -> None:
        """Trava a linha até o fim da transação.

        Exclusivo (mudança de status, mesclagem): as mudanças simultâneas esperam a vez.
        Compartilhado (novo reporte): vários reportes podem entrar juntos, mas o status
        não muda no meio deles. Entre reportes iguais, quem decide é o UNIQUE do banco.
        """
        consulta = select(Ocorrencia.id).where(Ocorrencia.id == ocorrencia_id)
        self.db.execute(consulta.with_for_update(read=compartilhado))

    def total_reportes(self, ocorrencia_id: int) -> int:
        consulta = select(func.count(Reporte.id)).where(Reporte.ocorrencia_id == ocorrencia_id)
        return self.db.scalar(consulta) or 0

    def listar(
        self,
        *,
        bairro: str | None = None,
        categoria_id: int | None = None,
        status: StatusOcorrencia | None = None,
        reportadas_por: int | None = None,
        total_minimo: int | None = None,
        total_maximo: int | None = None,
        ordem: str = "recentes",
        pagina: int = 1,
        tamanho: int = 20,
    ) -> tuple[list[tuple[Ocorrencia, int]], int]:
        contagem = subconsulta_contagem()
        total = func.coalesce(contagem.c.total, 0)

        filtros = []
        if bairro:
            filtros.append(func.lower(Ocorrencia.bairro) == bairro.strip().lower())
        if categoria_id is not None:
            filtros.append(Ocorrencia.categoria_id == categoria_id)
        if status is not None:
            filtros.append(Ocorrencia.status == status)
        if reportadas_por is not None:
            filtros.append(
                select(Reporte.id)
                .where(Reporte.ocorrencia_id == Ocorrencia.id, Reporte.usuario_id == reportadas_por)
                .exists()
            )
        if total_minimo is not None:
            filtros.append(total >= total_minimo)
        if total_maximo is not None:
            filtros.append(total < total_maximo)
        if ordem == "mais_antigas_abertas":
            filtros.append(Ocorrencia.status.not_in(STATUS_FINAIS))

        base: Select = (
            select(Ocorrencia, total.label("total"))
            .outerjoin(contagem, contagem.c.ocorrencia_id == Ocorrencia.id)
            .where(*filtros)
        )
        quantidade = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0

        ordenacao = {
            "recentes": (Ocorrencia.criado_em.desc(), Ocorrencia.id.desc()),
            "mais_reportadas": (total.desc(), Ocorrencia.criado_em.desc(), Ocorrencia.id.desc()),
            "mais_antigas_abertas": (Ocorrencia.criado_em.asc(), Ocorrencia.id.asc()),
        }[ordem]
        consulta = (
            base.options(joinedload(Ocorrencia.categoria))
            .order_by(*ordenacao)
            .offset((pagina - 1) * tamanho)
            .limit(tamanho)
        )
        return [(ocorrencia, int(n)) for ocorrencia, n in self.db.execute(consulta)], quantidade

    def proximas(
        self, latitude: float, longitude: float, categoria_id: int, raio_metros: float
    ) -> list[tuple[Ocorrencia, float, int]]:
        """Problemas não finalizados da mesma categoria dentro do raio, do mais perto ao mais longe.

        Sem PostGIS: a caixa delimitadora (usa o índice em latitude/longitude) corta quase tudo,
        e a distância exata por Haversine decide no que sobrou.
        """
        delta_lat = raio_metros / METROS_POR_GRAU_LATITUDE
        delta_lon = raio_metros / (METROS_POR_GRAU_LATITUDE * max(math.cos(math.radians(latitude)), 0.01))
        distancia = distancia_metros(latitude, longitude)
        contagem = subconsulta_contagem()
        consulta = (
            select(Ocorrencia, distancia.label("distancia"), func.coalesce(contagem.c.total, 0))
            .outerjoin(contagem, contagem.c.ocorrencia_id == Ocorrencia.id)
            .where(
                Ocorrencia.categoria_id == categoria_id,
                Ocorrencia.status.not_in(STATUS_FINAIS),
                Ocorrencia.latitude.between(latitude - delta_lat, latitude + delta_lat),
                Ocorrencia.longitude.between(longitude - delta_lon, longitude + delta_lon),
                distancia <= raio_metros,
            )
            .options(joinedload(Ocorrencia.categoria))
            .order_by(distancia, Ocorrencia.id)
        )
        return [(o, float(d), int(n)) for o, d, n in self.db.execute(consulta)]

    def adicionar(self, ocorrencia: Ocorrencia) -> Ocorrencia:
        self.db.add(ocorrencia)
        self.db.flush()
        return ocorrencia

    def excluir(self, ocorrencia: Ocorrencia) -> None:
        self.db.delete(ocorrencia)
        self.db.flush()

    def contar_por_categoria(self, categoria_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count(Ocorrencia.id)).where(Ocorrencia.categoria_id == categoria_id)
            )
            or 0
        )

    # Consultas dos indicadores. O período filtra pela data de criação do problema.

    @staticmethod
    def _filtros_periodo(inicio: datetime | None, fim: datetime | None) -> list:
        filtros = []
        if inicio is not None:
            filtros.append(Ocorrencia.criado_em >= inicio)
        if fim is not None:
            filtros.append(Ocorrencia.criado_em < fim)
        return filtros

    def contar(self, inicio: datetime | None, fim: datetime | None) -> int:
        consulta = select(func.count(Ocorrencia.id)).where(*self._filtros_periodo(inicio, fim))
        return self.db.scalar(consulta) or 0

    def contar_por_status(
        self, inicio: datetime | None, fim: datetime | None
    ) -> dict[StatusOcorrencia, int]:
        consulta = (
            select(Ocorrencia.status, func.count(Ocorrencia.id))
            .where(*self._filtros_periodo(inicio, fim))
            .group_by(Ocorrencia.status)
        )
        return {status: quantidade for status, quantidade in self.db.execute(consulta)}

    def contar_agrupado_por_categoria(
        self, inicio: datetime | None, fim: datetime | None
    ) -> list[tuple[int, str, int]]:
        quantidade = func.count(Ocorrencia.id)
        consulta = (
            select(Categoria.id, Categoria.nome, quantidade)
            .join(Categoria, Categoria.id == Ocorrencia.categoria_id)
            .where(*self._filtros_periodo(inicio, fim))
            .group_by(Categoria.id, Categoria.nome)
            .order_by(quantidade.desc(), Categoria.nome)
        )
        return [tuple(linha) for linha in self.db.execute(consulta)]

    def contar_agrupado_por_bairro(
        self, inicio: datetime | None, fim: datetime | None
    ) -> list[tuple[str, int]]:
        quantidade = func.count(Ocorrencia.id)
        consulta = (
            select(Ocorrencia.bairro, quantidade)
            .where(*self._filtros_periodo(inicio, fim))
            .group_by(Ocorrencia.bairro)
            .order_by(quantidade.desc(), Ocorrencia.bairro)
        )
        return [tuple(linha) for linha in self.db.execute(consulta)]

    def tempo_medio_resolucao_segundos(
        self, inicio: datetime | None, fim: datetime | None
    ) -> float | None:
        duracao = func.extract("epoch", Ocorrencia.resolvido_em - Ocorrencia.criado_em)
        consulta = select(func.avg(duracao)).where(
            Ocorrencia.status == StatusOcorrencia.RESOLVIDA,
            Ocorrencia.resolvido_em.is_not(None),
            *self._filtros_periodo(inicio, fim),
        )
        media = self.db.scalar(consulta)
        return float(media) if media is not None else None

    def contar_reportes(self, inicio: datetime | None, fim: datetime | None) -> int:
        consulta = (
            select(func.count(Reporte.id))
            .join(Ocorrencia, Ocorrencia.id == Reporte.ocorrencia_id)
            .where(*self._filtros_periodo(inicio, fim))
        )
        return self.db.scalar(consulta) or 0

    def contar_por_faixa(
        self, limites: tuple[int, int, int], inicio: datetime | None, fim: datetime | None
    ) -> dict[int, int]:
        """Quantos problemas há em cada faixa do termômetro (0 = primeira faixa)."""
        contagem = subconsulta_contagem()
        total = func.coalesce(contagem.c.total, 0)
        faixa = case(
            (total >= limites[2], 3), (total >= limites[1], 2), (total >= limites[0], 1), else_=0
        )
        consulta = (
            select(faixa.label("faixa"), func.count(Ocorrencia.id))
            .outerjoin(contagem, contagem.c.ocorrencia_id == Ocorrencia.id)
            .where(*self._filtros_periodo(inicio, fim))
            .group_by(faixa)
        )
        return {int(indice): quantidade for indice, quantidade in self.db.execute(consulta)}

    def mais_reportadas_abertas(
        self, limite: int, inicio: datetime | None, fim: datetime | None
    ) -> list[tuple[Ocorrencia, int]]:
        contagem = subconsulta_contagem()
        total = func.coalesce(contagem.c.total, 0)
        consulta = (
            select(Ocorrencia, total)
            .outerjoin(contagem, contagem.c.ocorrencia_id == Ocorrencia.id)
            .where(Ocorrencia.status.not_in(STATUS_FINAIS), *self._filtros_periodo(inicio, fim))
            .order_by(total.desc(), Ocorrencia.criado_em.asc(), Ocorrencia.id.asc())
            .limit(limite)
        )
        return [(ocorrencia, int(n)) for ocorrencia, n in self.db.execute(consulta)]

    def bairros_por_reportes(
        self, limite: int, inicio: datetime | None, fim: datetime | None
    ) -> list[tuple[str, int]]:
        quantidade = func.count(Reporte.id)
        consulta = (
            select(Ocorrencia.bairro, quantidade)
            .join(Reporte, and_(Reporte.ocorrencia_id == Ocorrencia.id))
            .where(*self._filtros_periodo(inicio, fim))
            .group_by(Ocorrencia.bairro)
            .order_by(quantidade.desc(), Ocorrencia.bairro)
            .limit(limite)
        )
        return [tuple(linha) for linha in self.db.execute(consulta)]
