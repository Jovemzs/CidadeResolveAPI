"""Limite de requisições em memória (janela deslizante), por IP e por usuário.

Fica na memória do processo: serve para uma instância só (o caso do Render gratuito).
Com várias instâncias, cada uma conta separado; aí o certo é um Redis.
"""

import math
import threading
import time
from collections import deque

from app.core.excecoes import MuitasTentativas

# Acima disso, uma limpeza descarta as chaves sem acesso recente (evita crescer sem fim).
CHAVES_ANTES_DE_LIMPAR = 10_000


class Limitador:
    def __init__(self, ativo: bool = True):
        self.ativo = ativo
        self._acessos: dict[str, deque[float]] = {}
        self._janelas: dict[str, float] = {}
        self._trava = threading.Lock()

    def registrar(self, chave: str, maximo: int, janela_segundos: float) -> None:
        """Conta um acesso. Se a chave já tem `maximo` acessos na janela, levanta 429."""
        if not self.ativo:
            return
        agora = time.monotonic()
        with self._trava:
            if len(self._acessos) > CHAVES_ANTES_DE_LIMPAR:
                self._limpar_antigas(agora)
            fila = self._acessos.setdefault(chave, deque())
            self._janelas[chave] = janela_segundos
            while fila and fila[0] <= agora - janela_segundos:
                fila.popleft()
            if len(fila) >= maximo:
                espera = max(1, math.ceil(fila[0] + janela_segundos - agora))
                raise MuitasTentativas(
                    f"Muitas tentativas. Tente de novo em {espera} segundos.",
                    "MUITAS_TENTATIVAS",
                    tentar_novamente_em_segundos=espera,
                )
            fila.append(agora)

    def limpar(self) -> None:
        with self._trava:
            self._acessos.clear()
            self._janelas.clear()

    def _limpar_antigas(self, agora: float) -> None:
        for chave in list(self._acessos):
            fila = self._acessos[chave]
            if not fila or fila[-1] <= agora - self._janelas.get(chave, 0):
                del self._acessos[chave]
                self._janelas.pop(chave, None)
