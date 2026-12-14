"""v2: identidade do cidadão (CPF, telefone, endereço, foto, termos) e código de verificação

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13
"""
from alembic import op
import sqlalchemy as sa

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


def downgrade() -> None:
    op.drop_table("codigo_verificacao")
    op.drop_constraint("uq_usuario_telefone", "usuario")
    op.drop_constraint("uq_usuario_cpf_hash", "usuario")
    for coluna in reversed(COLUNAS_USUARIO):
        op.drop_column("usuario", coluna.name)
