import hashlib
import hmac
import secrets
import uuid
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import obter_configuracoes
from app.core.documentos import cifrar_cpf, hash_cpf
from app.core.excecoes import Conflito, DadosInvalidos, MuitasTentativas, NaoAutenticado, NaoEncontrado
from app.core.seguranca import HASH_FALSO, criar_token, gerar_hash_senha, ler_token, verificar_senha
from app.db.base import agora
from app.models import CodigoVerificacao, Papel, Usuario
from app.repositories.auditoria import AuditoriaRepositorio
from app.repositories.usuario import CodigoVerificacaoRepositorio, UsuarioRepositorio
from app.schemas.usuario import UsuarioRegistro
from app.services.armazenamento import ArmazenamentoFotos
from app.services.imagem import validar_imagem
from app.services.sms import EnvioSms

VALIDADE_CODIGO = timedelta(minutes=10)
INTERVALO_REENVIO = timedelta(minutes=1)
MAXIMO_TENTATIVAS_CODIGO = 5
MAXIMO_FALHAS_LOGIN = 5
DURACAO_BLOQUEIO = timedelta(minutes=15)

# Qual restrição de unicidade estourou → qual erro devolver.
CONFLITOS_UNICOS = {
    "uq_usuario_cpf_hash": ("CPF já cadastrado.", "CPF_JA_CADASTRADO"),
    "uq_usuario_telefone": ("Este celular já está em uso em outra conta.", "TELEFONE_JA_CADASTRADO"),
    "usuario_email_key": ("E-mail já cadastrado.", "EMAIL_JA_CADASTRADO"),
}


def hash_codigo(usuario_id: int, codigo: str) -> str:
    chave = obter_configuracoes().cpf_pepper.encode("utf-8")
    return hmac.new(chave, f"{usuario_id}:{codigo}".encode("utf-8"), hashlib.sha256).hexdigest()


class AuthServico:
    def __init__(self, db: Session, armazenamento: ArmazenamentoFotos, sms: EnvioSms):
        self.db = db
        self.armazenamento = armazenamento
        self.sms = sms
        self.usuarios = UsuarioRepositorio(db)
        self.codigos = CodigoVerificacaoRepositorio(db)
        self.auditoria = AuditoriaRepositorio(db)

    # ---------- Cadastro ----------

    def registrar(self, dados: UsuarioRegistro, foto: bytes) -> Usuario:
        imagem = validar_imagem(foto)
        email = dados.email.lower()
        cpf_hash = hash_cpf(dados.cpf)
        if self.usuarios.obter_por_email(email):
            raise Conflito("E-mail já cadastrado.", "EMAIL_JA_CADASTRADO")
        if self.usuarios.obter_por_cpf_hash(cpf_hash):
            raise Conflito("CPF já cadastrado.", "CPF_JA_CADASTRADO")
        if self.usuarios.obter_por_telefone(dados.telefone):
            raise Conflito("Este celular já está em uso em outra conta.", "TELEFONE_JA_CADASTRADO")

        nome_arquivo = f"{uuid.uuid4().hex}{imagem.extensao}"
        usuario = Usuario(
            nome=dados.nome,
            email=email,
            senha_hash=gerar_hash_senha(dados.senha),
            papel=Papel.CIDADAO,
            cpf_hash=cpf_hash,
            cpf_cifrado=cifrar_cpf(dados.cpf),
            telefone=dados.telefone,
            cep=dados.cep,
            logradouro=dados.logradouro,
            numero=dados.numero,
            complemento=dados.complemento,
            bairro=dados.bairro,
            cidade=dados.cidade,
            uf=dados.uf,
            foto_arquivo=nome_arquivo,
            foto_tipo_conteudo=imagem.tipo_conteudo,
            aceite_termos_em=agora(),
        )
        self.armazenamento.salvar(nome_arquivo, imagem.conteudo)
        try:
            self.usuarios.adicionar(usuario)
            self.db.commit()
        except IntegrityError as erro:
            # Dois cadastros iguais ao mesmo tempo: a restrição do banco decide.
            self.db.rollback()
            self.armazenamento.excluir(nome_arquivo)
            restricao = getattr(getattr(erro.orig, "diag", None), "constraint_name", None)
            mensagem, codigo = CONFLITOS_UNICOS.get(restricao, ("Cadastro já existente.", "CADASTRO_DUPLICADO"))
            raise Conflito(mensagem, codigo)
        except Exception:
            self.db.rollback()
            self.armazenamento.excluir(nome_arquivo)
            raise
        return usuario

    def foto_perfil(self, usuario: Usuario) -> tuple[bytes, str]:
        conteudo = self.armazenamento.ler(usuario.foto_arquivo) if usuario.foto_arquivo else None
        if conteudo is None:
            raise NaoEncontrado("Foto de perfil não encontrada.", "FOTO_NAO_ENCONTRADA")
        return conteudo, usuario.foto_tipo_conteudo or "application/octet-stream"

    # ---------- Login ----------

    def autenticar(self, email: str, senha: str, ip: str | None = None) -> str:
        """Confere e-mail e senha. Depois de 5 falhas seguidas, a conta fica 15 minutos bloqueada."""
        usuario = self.usuarios.obter_por_email(email.strip().lower())
        if usuario is None:
            verificar_senha(senha, HASH_FALSO)  # mesmo custo de tempo de uma senha errada
            self.auditoria.registrar("LOGIN_FALHOU", ip=ip, detalhes={"motivo": "conta inexistente"})
            self.db.commit()
            raise NaoAutenticado("E-mail ou senha inválidos.", "CREDENCIAIS_INVALIDAS")

        # Trava a linha e relê: duas tentativas simultâneas não perdem a contagem de falhas.
        self.usuarios.travar(usuario.id)
        self.db.refresh(usuario)
        momento = agora()
        if usuario.bloqueado_ate and usuario.bloqueado_ate > momento:
            self.db.rollback()
            espera = int((usuario.bloqueado_ate - momento).total_seconds()) + 1
            raise MuitasTentativas(
                "Conta bloqueada por excesso de tentativas. Tente de novo mais tarde.",
                "CONTA_BLOQUEADA",
                tentar_novamente_em_segundos=espera,
            )

        if not verificar_senha(senha, usuario.senha_hash):
            usuario.falhas_login += 1
            self.auditoria.registrar("LOGIN_FALHOU", usuario.id, ip=ip, detalhes={"falhas": usuario.falhas_login})
            if usuario.falhas_login >= MAXIMO_FALHAS_LOGIN:
                usuario.falhas_login = 0
                usuario.bloqueado_ate = momento + DURACAO_BLOQUEIO
                self.auditoria.registrar("CONTA_BLOQUEADA", usuario.id, ip=ip)
            self.db.commit()
            raise NaoAutenticado("E-mail ou senha inválidos.", "CREDENCIAIS_INVALIDAS")

        usuario.falhas_login = 0
        usuario.bloqueado_ate = None
        self.auditoria.registrar("LOGIN", usuario.id, ip=ip)
        self.db.commit()
        return criar_token(usuario.id, usuario.papel.value)

    def usuario_do_token(self, token: str) -> Usuario:
        usuario = self.usuarios.obter(ler_token(token))
        if usuario is None:
            raise NaoAutenticado("Token inválido ou expirado.", "TOKEN_INVALIDO")
        return usuario

    # ---------- Verificação do celular ----------

    def _exigir_telefone_pendente(self, usuario: Usuario) -> None:
        if usuario.telefone is None:
            raise Conflito("Esta conta não tem celular cadastrado.", "TELEFONE_AUSENTE")
        if usuario.telefone_verificado:
            raise Conflito("O celular desta conta já foi verificado.", "TELEFONE_JA_VERIFICADO")

    def enviar_codigo(self, usuario: Usuario) -> str:
        self._exigir_telefone_pendente(usuario)
        self.usuarios.travar(usuario.id)
        momento = agora()
        ultimo = self.codigos.ultimo(usuario.id)
        if ultimo is not None and momento - ultimo.criado_em < INTERVALO_REENVIO:
            espera = int((INTERVALO_REENVIO - (momento - ultimo.criado_em)).total_seconds()) + 1
            self.db.rollback()
            raise MuitasTentativas(
                f"Aguarde {espera} segundo(s) para pedir outro código.", "AGUARDE_REENVIO"
            )

        codigo = f"{secrets.randbelow(10**6):06d}"
        self.codigos.encerrar_abertos(usuario.id, momento)
        self.codigos.adicionar(
            CodigoVerificacao(
                usuario_id=usuario.id,
                codigo_hash=hash_codigo(usuario.id, codigo),
                criado_em=momento,
                expira_em=momento + VALIDADE_CODIGO,
            )
        )
        self.db.commit()
        self.sms.enviar(
            usuario.telefone, f"CidadeResolve: seu código é {codigo}. Ele vale por 10 minutos."
        )
        return codigo

    def confirmar_codigo(self, usuario: Usuario, codigo: str) -> Usuario:
        self._exigir_telefone_pendente(usuario)
        self.usuarios.travar(usuario.id)
        registro = self.codigos.ultimo(usuario.id)
        momento = agora()
        if registro is None or registro.encerrado_em is not None:
            self.db.rollback()
            raise DadosInvalidos("Nenhum código ativo. Peça um novo código.", "CODIGO_INEXISTENTE")
        if registro.expira_em <= momento:
            registro.encerrado_em = momento
            self.db.commit()
            raise DadosInvalidos("O código expirou. Peça um novo código.", "CODIGO_EXPIRADO")

        if not hmac.compare_digest(registro.codigo_hash, hash_codigo(usuario.id, codigo)):
            registro.tentativas += 1
            restantes = MAXIMO_TENTATIVAS_CODIGO - registro.tentativas
            if restantes <= 0:
                registro.encerrado_em = momento
                self.db.commit()
                raise MuitasTentativas(
                    "Tentativas esgotadas. Peça um novo código.", "TENTATIVAS_ESGOTADAS"
                )
            self.db.commit()
            raise DadosInvalidos(
                f"Código incorreto. Restam {restantes} tentativa(s).", "CODIGO_INVALIDO"
            )

        registro.encerrado_em = momento
        usuario.telefone_verificado_em = momento
        self.db.commit()
        return usuario
