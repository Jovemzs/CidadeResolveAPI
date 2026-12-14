from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AuditoriaSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    acao: str
    usuario_id: int | None
    alvo_tipo: str | None
    alvo_id: int | None
    detalhes: dict | None
    ip: str | None
    criado_em: datetime


class PaginaAuditoria(BaseModel):
    itens: list[AuditoriaSaida]
    total: int
    pagina: int
    tamanho: int
