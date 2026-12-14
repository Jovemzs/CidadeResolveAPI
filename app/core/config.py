from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AMBIENTES = ("dev", "producao")


class Configuracoes(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str
    jwt_expira_minutos: int = 60
    upload_dir: str = "uploads"
    # Preenchido pela Vercel ao ligar um store do Blob ao projeto: as fotos vão para lá.
    blob_read_write_token: str | None = None
    gestor_email: str | None = None
    gestor_senha: str | None = None
    # Origens (sites) autorizadas a chamar a API pelo navegador, separadas por vírgula.
    cors_origens: str = "http://localhost:5173,http://localhost:3000"

    # "dev" mostra o código de verificação na resposta (para testar no Postman).
    # O padrão é "producao": se a variável faltar, o sistema fecha em vez de abrir.
    ambiente: str = "producao"

    # Segredos do CPF. Trocar qualquer um deles depois de ter dados torna os CPFs ilegíveis.
    cpf_pepper: str  # chave do HMAC que gera o cpf_hash (unicidade e busca)
    cpf_chave: str  # origem da chave Fernet que cifra o CPF

    raio_duplicidade_metros: float = 50
    # Limites do termômetro: VERDE < 1º ≤ AMARELO < 2º ≤ LARANJA < 3º ≤ VERMELHO.
    termometro_faixas: str = "50,100,200"

    # Limite de requisições por IP e por usuário (429 MUITAS_TENTATIVAS). Desligue só para
    # teste de carga, em que centenas de usuários simulados saem do mesmo IP.
    limites_ativos: bool = True

    # Mostra o código de verificação na tela mesmo em produção. Só para demonstração:
    # o SMS é simulado, então sem isto ninguém consegue concluir o cadastro no site publicado.
    sms_codigo_na_tela: bool = False

    @property
    def lista_cors_origens(self) -> list[str]:
        return [origem.strip() for origem in self.cors_origens.split(",") if origem.strip()]

    @property
    def eh_dev(self) -> bool:
        return self.ambiente == "dev"

    @property
    def faixas_termometro(self) -> tuple[int, int, int]:
        return tuple(int(parte) for parte in self.termometro_faixas.split(","))  # type: ignore[return-value]

    @field_validator("database_url")
    @classmethod
    def usar_driver_psycopg(cls, valor: str) -> str:
        # O Render entrega a URL como postgres:// ou postgresql://, sem o driver.
        for prefixo in ("postgres://", "postgresql://"):
            if valor.startswith(prefixo):
                return "postgresql+psycopg://" + valor[len(prefixo):]
        return valor

    @field_validator("ambiente")
    @classmethod
    def ambiente_conhecido(cls, valor: str) -> str:
        valor = valor.strip().lower()
        if valor not in AMBIENTES:
            raise ValueError(f"AMBIENTE deve ser um de: {', '.join(AMBIENTES)}.")
        return valor

    @field_validator("cpf_pepper", "cpf_chave")
    @classmethod
    def segredo_com_tamanho_minimo(cls, valor: str) -> str:
        if len(valor) < 16:
            raise ValueError("CPF_PEPPER e CPF_CHAVE precisam de pelo menos 16 caracteres.")
        return valor

    @field_validator("termometro_faixas")
    @classmethod
    def faixas_validas(cls, valor: str) -> str:
        try:
            faixas = [int(parte) for parte in valor.split(",")]
        except ValueError:
            raise ValueError("TERMOMETRO_FAIXAS deve ter três números inteiros, ex.: 50,100,200.")
        if len(faixas) != 3 or not 0 < faixas[0] < faixas[1] < faixas[2]:
            raise ValueError("TERMOMETRO_FAIXAS deve ter três números crescentes, ex.: 50,100,200.")
        return valor


@lru_cache
def obter_configuracoes() -> Configuracoes:
    return Configuracoes()
