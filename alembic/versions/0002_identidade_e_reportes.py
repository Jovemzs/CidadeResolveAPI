"""v2: identidade do cidadão e problema agregado com reportes

- usuario ganha CPF (hash + cifrado), celular, endereço, foto e aceite dos termos;
- codigo_verificacao guarda o código SMS (só o hash);
- ocorrencia, foto e historico_status são recriadas (os dados da v1 eram de demonstração):
  ocorrencia vira o problema agregado, com coordenadas obrigatórias; reporte é o relato de
  cada cidadão, único por (ocorrencia, usuario); foto passa a pertencer ao reporte.
  usuario e categoria são preservadas.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

COLUNAS_USUARIO = [
    sa.Column("cpf_hash", sa.String(64), nullable=True),
    sa.Column("cpf_cifrado", sa.Text(), nullable=True),
    sa.Column("telefone", sa.String(20), nullable=True),
    sa.Column("telefone_verificado_em", sa.DateTime(timezone=True), nullable=True),
    sa.Column("cep", sa.String(8), nullable=True),
    sa.Column("logradouro", sa.String(255), nullable=True),
    sa.Column("numero", sa.String(20), nullable=True),
    sa.Column("complemento", sa.String(120), nullable=True),
    sa.Column("bairro", sa.String(80), nullable=True),
    sa.Column("cidade", sa.String(120), nullable=True),
    sa.Column("uf", sa.String(2), nullable=True),
    sa.Column("foto_arquivo", sa.String(255), nullable=True),
    sa.Column("foto_tipo_conteudo", sa.String(50), nullable=True),
    sa.Column("aceite_termos_em", sa.DateTime(timezone=True), nullable=True),
]


status_ocorrencia = postgresql.ENUM(name="status_ocorrencia", create_type=False)


def criado_em() -> sa.Column:
    return sa.Column(
        "criado_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


def criar_tabelas_de_problema() -> None:
    op.create_table(
        "ocorrencia",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("titulo", sa.String(120), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=False),
        sa.Column(
            "categoria_id",
            sa.Integer(),
            sa.ForeignKey("categoria.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "criado_por_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", status_ocorrencia, nullable=False, server_default="ABERTA"),
        sa.Column("endereco", sa.String(255), nullable=False),
        sa.Column("bairro", sa.String(80), nullable=False),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=False),
        criado_em(),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("resolvido_em", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_ocorrencia_bairro", "ocorrencia", ["bairro"])
    op.create_index("ix_ocorrencia_latitude_longitude", "ocorrencia", ["latitude", "longitude"])

    op.create_table(
        "reporte",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "ocorrencia_id",
            sa.Integer(),
            sa.ForeignKey("ocorrencia.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("descricao", sa.Text(), nullable=False),
        criado_em(),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        # A garantia real de "um CPF, um reporte por problema".
        sa.UniqueConstraint("ocorrencia_id", "usuario_id", name="uq_reporte_ocorrencia_usuario"),
    )
    op.create_index("ix_reporte_ocorrencia_id", "reporte", ["ocorrencia_id"])
    op.create_index("ix_reporte_usuario_id", "reporte", ["usuario_id"])

    op.create_table(
        "foto",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "reporte_id",
            sa.Integer(),
            sa.ForeignKey("reporte.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("nome_arquivo", sa.String(255), nullable=False),
        sa.Column("tipo_conteudo", sa.String(50), nullable=False),
        sa.Column("tamanho_bytes", sa.Integer(), nullable=False),
        criado_em(),
    )
    op.create_index("ix_foto_reporte_id", "foto", ["reporte_id"])

    op.create_table(
        "historico_status",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "ocorrencia_id",
            sa.Integer(),
            sa.ForeignKey("ocorrencia.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status_anterior", status_ocorrencia, nullable=True),
        sa.Column("status_novo", status_ocorrencia, nullable=False),
        sa.Column(
            "alterado_por_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("comentario", sa.String(500), nullable=True),
        criado_em(),
    )
    op.create_index("ix_historico_status_ocorrencia_id", "historico_status", ["ocorrencia_id"])


def criar_tabelas_da_v1() -> None:
    op.create_table(
        "ocorrencia",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("titulo", sa.String(120), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=False),
        sa.Column("categoria_id", sa.Integer(), sa.ForeignKey("categoria.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("autor_id", sa.Integer(), sa.ForeignKey("usuario.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", status_ocorrencia, nullable=False, server_default="ABERTA"),
        sa.Column("endereco", sa.String(255), nullable=False),
        sa.Column("bairro", sa.String(80), nullable=False),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=True),
        criado_em(),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolvido_em", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_ocorrencia_bairro", "ocorrencia", ["bairro"])
    op.create_table(
        "foto",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ocorrencia_id", sa.Integer(), sa.ForeignKey("ocorrencia.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nome_arquivo", sa.String(255), nullable=False),
        sa.Column("tipo_conteudo", sa.String(50), nullable=False),
        sa.Column("tamanho_bytes", sa.Integer(), nullable=False),
        criado_em(),
    )
    op.create_index("ix_foto_ocorrencia_id", "foto", ["ocorrencia_id"])
    op.create_table(
        "historico_status",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ocorrencia_id", sa.Integer(), sa.ForeignKey("ocorrencia.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status_anterior", status_ocorrencia, nullable=True),
        sa.Column("status_novo", status_ocorrencia, nullable=False),
        sa.Column("alterado_por_id", sa.Integer(), sa.ForeignKey("usuario.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("comentario", sa.String(500), nullable=True),
        criado_em(),
    )
    op.create_index("ix_historico_status_ocorrencia_id", "historico_status", ["ocorrencia_id"])


def upgrade() -> None:
    for coluna in COLUNAS_USUARIO:
        op.add_column("usuario", coluna)
    op.create_unique_constraint("uq_usuario_cpf_hash", "usuario", ["cpf_hash"])
    op.create_unique_constraint("uq_usuario_telefone", "usuario", ["telefone"])

    op.create_table(
        "codigo_verificacao",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("codigo_hash", sa.String(64), nullable=False),
        sa.Column("tentativas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("encerrado_em", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_codigo_verificacao_usuario_id", "codigo_verificacao", ["usuario_id"])

    # Dados da v1 eram de demonstração: recria as tabelas do problema no formato novo.
    op.drop_table("historico_status")
    op.drop_table("foto")
    op.drop_table("ocorrencia")
    criar_tabelas_de_problema()


def downgrade() -> None:
    op.drop_table("historico_status")
    op.drop_table("foto")
    op.drop_table("reporte")
    op.drop_table("ocorrencia")
    criar_tabelas_da_v1()
    op.drop_table("codigo_verificacao")
    op.drop_constraint("uq_usuario_telefone", "usuario")
    op.drop_constraint("uq_usuario_cpf_hash", "usuario")
    for coluna in reversed(COLUNAS_USUARIO):
        op.drop_column("usuario", coluna.name)
