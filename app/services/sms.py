"""Envio de SMS. Os serviços só conhecem a interface EnvioSms.

Nesta entrega o envio é simulado: o código vai para o log do servidor. Trocar por um
provedor real (Twilio, Zenvia, AWS SNS) é escrever outra implementação desta interface.
"""

import logging
from abc import ABC, abstractmethod

from app.core.documentos import mascarar_telefone

logger = logging.getLogger("cidaderesolve.sms")


class EnvioSms(ABC):
    @abstractmethod
    def enviar(self, telefone: str, mensagem: str) -> None: ...


class SmsSimulado(EnvioSms):
    def enviar(self, telefone: str, mensagem: str) -> None:
        # Telefone mascarado no log: log com identificador também é dado pessoal.
        logger.warning("[SMS simulado] para %s: %s", mascarar_telefone(telefone), mensagem)
