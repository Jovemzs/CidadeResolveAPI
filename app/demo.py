"""Dados de demonstração para apresentar o projeto. Uso: python -m app.demo

Cria duas cidadãs de exemplo (Maria e João, com celular verificado), problemas em situações
diferentes e um gerador de moradores fictícios que reportam os mesmos problemas, para o
termômetro aparecer em todos os níveis (VERDE, AMARELO, LARANJA e VERMELHO).

Os problemas são criados pelas mesmas regras de negócio da API. O volume (centenas de
reportes) entra direto no banco, sem bcrypt por morador, para a carga levar segundos.
Pode ser executado mais de uma vez: se a demonstração já existir, não faz nada.
"""

import io
import random
import uuid
from datetime import timedelta

from PIL import Image, ImageDraw

from app.core.config import obter_configuracoes
from app.core.documentos import cifrar_cpf, hash_cpf
from app.core.seguranca import gerar_hash_senha
from app.db.base import agora
from app.db.sessao import SessaoLocal
from app.models import Foto, Ocorrencia, Papel, Reporte, StatusOcorrencia, Usuario
from app.repositories.categoria import CategoriaRepositorio
from app.repositories.usuario import UsuarioRepositorio
from app.schemas.ocorrencia import OcorrenciaCriacao, StatusEntrada
from app.seed import executar_carga
from app.services.armazenamento import ArmazenamentoFotosDisco
from app.services.ocorrencia import OcorrenciaServico

SENHA_DEMO = "demo12345"
CIDADAS = [
    # (nome, e-mail, semente do CPF, celular, bairro)
    ("Maria Souza", "maria.demo@cidaderesolve.com", 52998224, "+5511990000001", "Mooca"),
    ("João Pereira", "joao.demo@cidaderesolve.com", 11144477, "+5511990000002", "Consolação"),
]
BAIRROS_MORADORES = ["Mooca", "Brás", "Belém", "Consolação", "República", "Vila Mariana", "Centro"]

# (título, descrição, categoria, endereço, bairro, latitude, longitude, etapas, dias atrás,
#  horas para concluir, reportes desejados, quem abriu: 0 = Maria, 1 = João)
PROBLEMAS = [
    ("Cratera na Avenida Paes de Barros", "Buraco enorme na faixa da direita, já derrubou motociclistas duas vezes nesta semana.",
     "Buraco na via", "Avenida Paes de Barros, 400", "Mooca", -23.5625, -46.5930,
     ["EM_ANALISE"], 21, None, 236, 0),
    ("Rua inteira às escuras perto do metrô", "Quatro postes seguidos apagados na saída do metrô; pedestres relatam assaltos à noite.",
     "Iluminação pública", "Rua Bresser, 33", "Brás", -23.5450, -46.6110,
     [], 15, None, 142, 1),
    ("Entulho bloqueando a calçada da escola", "Restos de obra ocupam a calçada inteira em frente à escola; crianças andam pela rua.",
     "Descarte irregular de lixo", "Rua da Mooca, 850", "Mooca", -23.5580, -46.6000,
     ["EM_ANALISE", "EM_ATENDIMENTO"], 10, None, 74, 0),
    ("Calçada afundada no ponto de ônibus", "A calçada afundou bem onde as pessoas esperam o ônibus; já houve tropeções.",
     "Buraco na via", "Rua Vergueiro, 2000", "Vila Mariana", -23.5800, -46.6380,
     [], 4, None, 18, 1),
    ("Lâmpada piscando sem parar", "A lâmpada do poste em frente ao número 33 pisca a noite inteira e incomoda os moradores.",
     "Iluminação pública", "Rua Augusta, 900", "Consolação", -23.5536, -46.6560,
     [], 2, None, 3, 1),
    ("Buraco na faixa da direita", "Buraco de uns 50 cm em frente ao número 120. Motos desviam para a contramão.",
     "Buraco na via", "Rua Augusta, 120", "Consolação", -23.5510, -46.6590,
     ["EM_ANALISE", "EM_ATENDIMENTO", "RESOLVIDA"], 30, 52, 41, 1),
    ("Sofá abandonado no canteiro", "Um sofá e um colchão foram deixados no canteiro central da avenida.",
     "Descarte irregular de lixo", "Avenida Celso Garcia, 1500", "Belém", -23.5400, -46.5960,
     ["REJEITADA"], 8, None, 6, 0),
    ("Poste apagado na esquina da praça", "O poste da esquina está apagado há uma semana e a praça fica escura à noite.",
     "Iluminação pública", "Praça da República, 1", "República", -23.5432, -46.6426,
     ["EM_ANALISE", "EM_ATENDIMENTO", "RESOLVIDA"], 25, 30, 9, 0),
]

COMENTARIOS = {
    "EM_ANALISE": "Equipe de vistoria vai avaliar o local.",
    "EM_ATENDIMENTO": "Serviço agendado com a equipe de manutenção.",
    "RESOLVIDA": "Serviço concluído e conferido.",
    "REJEITADA": "Local é área particular; o responsável foi notificado.",
}

RELATOS = [
    "Passo por aqui todo dia e o problema só piora.",
    "Moro na rua e confirmo, está assim há dias.",
    "Quase caí por causa disso ontem à noite.",
    "Meus filhos passam aqui a caminho da escola, é perigoso.",
    "Já liguei para a prefeitura e ninguém veio ver.",
    "Vi agora de manhã, continua do mesmo jeito.",
]

CORES = {"Buraco na via": (90, 80, 70), "Iluminação pública": (30, 40, 80), "Descarte irregular de lixo": (70, 90, 50)}


def gerar_cpf(semente: int) -> str:
    base = [int(d) for d in f"{semente % 10**9:09d}"]
    for peso_inicial in (10, 11):
        soma = sum(d * p for d, p in zip(base, range(peso_inicial, 1, -1)))
        resto = soma * 10 % 11
        base.append(0 if resto == 10 else resto)
    return "".join(map(str, base))


def foto_ficticia(cor: tuple[int, int, int], legenda: str) -> bytes:
    """Imagem pequena gerada na hora, para a demonstração não depender de fotos reais."""
    imagem = Image.new("RGB", (320, 240), cor)
    desenho = ImageDraw.Draw(imagem)
    desenho.rectangle((12, 12, 308, 228), outline=(255, 255, 255), width=3)
    desenho.text((24, 24), legenda[:40], fill=(255, 255, 255))
    saida = io.BytesIO()
    imagem.save(saida, format="JPEG", quality=70)
    return saida.getvalue()


def criar_cidada(db, nome, email, semente, celular, bairro, armazenamento) -> Usuario:
    """Cria a cidadã de exemplo ou completa o cadastro dela vindo da v1 (sem CPF nem celular)."""
    usuario = UsuarioRepositorio(db).obter_por_email(email) or Usuario(
        email=email, senha_hash=gerar_hash_senha(SENHA_DEMO), papel=Papel.CIDADAO
    )
    if usuario.cpf_hash is None:
        cpf = gerar_cpf(semente)
        nome_foto = f"{uuid.uuid4().hex}.jpg"
        armazenamento.salvar(nome_foto, foto_ficticia((11, 78, 162), nome))
        usuario.nome, usuario.cpf_hash, usuario.cpf_cifrado = nome, hash_cpf(cpf), cifrar_cpf(cpf)
        usuario.telefone, usuario.telefone_verificado_em = celular, agora()
        usuario.cep, usuario.logradouro, usuario.numero = "03104000", "Rua da Mooca", "100"
        usuario.bairro, usuario.cidade, usuario.uf = bairro, "São Paulo", "SP"
        usuario.foto_arquivo, usuario.foto_tipo_conteudo = nome_foto, "image/jpeg"
        usuario.aceite_termos_em = agora()
    db.add(usuario)
    db.flush()
    return usuario


def gerar_moradores(db, quantidade: int) -> list[Usuario]:
    """Moradores fictícios com CPF válido e celular verificado. A senha é a mesma para todos."""
    senha_hash = gerar_hash_senha(SENHA_DEMO)
    moradores = []
    for i in range(1, quantidade + 1):
        cpf = gerar_cpf(700_000_000 + i * 37)
        moradores.append(
            Usuario(
                nome=f"Morador{i} Demonstração", email=f"morador{i}@demo.cidaderesolve.com",
                senha_hash=senha_hash, papel=Papel.CIDADAO, cpf_hash=hash_cpf(cpf),
                cpf_cifrado=cifrar_cpf(cpf), telefone=f"+55119{80000000 + i:08d}",
                telefone_verificado_em=agora(), cep="01001000", logradouro="Rua Demonstração",
                numero=str(i), bairro=BAIRROS_MORADORES[i % len(BAIRROS_MORADORES)],
                cidade="São Paulo", uf="SP", aceite_termos_em=agora(),
            )
        )
    db.add_all(moradores)
    db.flush()
    return moradores


def executar_demo() -> None:
    config = obter_configuracoes()
    armazenamento = ArmazenamentoFotosDisco(config.upload_dir)
    sorteio = random.Random(42)
    with SessaoLocal() as db:
        executar_carga(db)
        usuarios = UsuarioRepositorio(db)
        gestor = usuarios.obter_por_email(config.gestor_email or "")
        if gestor is None or gestor.papel != Papel.GESTOR:
            raise SystemExit("Defina GESTOR_EMAIL e GESTOR_SENHA para criar a demonstração.")
        maria = usuarios.obter_por_email(CIDADAS[0][1])
        if maria is not None and db.query(Reporte).filter(Reporte.usuario_id == maria.id).count():
            print("Demonstração já criada.")
            return

        cidadas = [criar_cidada(db, *dados, armazenamento) for dados in CIDADAS]
        moradores = gerar_moradores(db, max(p[10] for p in PROBLEMAS))
        db.commit()
        print(f"Cidadãs de exemplo e {len(moradores)} moradores fictícios criados.")

        categorias = {c.nome: c.id for c in CategoriaRepositorio(db).listar(incluir_inativas=True)}
        servico = OcorrenciaServico(db, armazenamento)

        for indice, (titulo, descricao, categoria, endereco, bairro, lat, lng, etapas, dias, horas,
                     reportes, quem) in enumerate(PROBLEMAS):
            autora = cidadas[quem]
            ocorrencia = servico.criar(
                OcorrenciaCriacao(
                    titulo=titulo, descricao=descricao, categoria_id=categorias[categoria],
                    endereco=endereco, bairro=bairro, latitude=lat, longitude=lng, forcar_nova=True,
                ),
                [foto_ficticia(CORES[categoria], titulo)],
                autora,
            )

            # Os outros reportes: a outra cidadã (nos dois primeiros) e moradores fictícios.
            outras = [cidadas[1 - quem]] if indice < 2 else []
            vizinhos = (outras + moradores)[: reportes - 1]
            inicio = agora() - timedelta(days=dias)
            for n, vizinho in enumerate(vizinhos):
                reporte = Reporte(
                    ocorrencia_id=ocorrencia.id, usuario_id=vizinho.id,
                    descricao=sorteio.choice(RELATOS),
                    criado_em=inicio + timedelta(minutes=(n + 1) * max(dias * 1440 // reportes, 1)),
                )
                db.add(reporte)
                db.flush()
                nome_foto = f"{uuid.uuid4().hex}.jpg"
                conteudo = foto_ficticia(CORES[categoria], f"Reporte {n + 2}")
                armazenamento.salvar(nome_foto, conteudo)
                db.add(Foto(reporte_id=reporte.id, nome_arquivo=nome_foto,
                            tipo_conteudo="image/jpeg", tamanho_bytes=len(conteudo)))
            db.commit()

            for etapa in etapas:
                servico.mudar_status(
                    ocorrencia.id,
                    StatusEntrada(status=StatusOcorrencia(etapa), comentario=COMENTARIOS[etapa]),
                    gestor,
                )
            # Recua as datas para a demonstração ter um histórico realista.
            ocorrencia = db.get(Ocorrencia, ocorrencia.id)
            ocorrencia.criado_em = inicio
            ocorrencia.reportes[0].criado_em = inicio
            for i, registro in enumerate(ocorrencia.historico):
                registro.criado_em = inicio + timedelta(days=i * dias / max(len(etapas) + 1, 1))
            if horas is not None:
                ocorrencia.resolvido_em = inicio + timedelta(hours=horas)
                ocorrencia.historico[-1].criado_em = ocorrencia.resolvido_em
            ocorrencia.atualizado_em = ocorrencia.historico[-1].criado_em
            db.commit()
            print(f"Problema criado: {titulo} ({reportes} reporte(s))")

        for nome, email, *_ in CIDADAS:
            print(f"Cidadã de exemplo: {email} / {SENHA_DEMO}")
        print(f"Moradores fictícios: morador1@demo.cidaderesolve.com ... / {SENHA_DEMO}")


if __name__ == "__main__":
    executar_demo()
