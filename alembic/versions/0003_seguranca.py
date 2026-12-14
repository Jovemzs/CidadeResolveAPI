"""v2, fase 5: bloqueio de login e trilha de auditoria

- usuario ganha falhas_login e bloqueado_ate (bloqueio após 5 falhas seguidas);
- auditoria registra logins, bloqueios e as ações do gestor.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-13
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuario", sa.Column("falhas_login", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("usuario", sa.Column("bloqueado_ate", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "auditoria",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id", ondelete="SET NULL"), nullable=True),
        sa.Column("acao", sa.String(40), nullable=False),
        sa.Column("alvo_tipo", sa.String(30), nullable=True),
        sa.Column("alvo_id", sa.Integer(), nullable=True),
        sa.Column("detalhes", postgresql.JSONB(), nullable=True),
        sa.Column("ip", sa.String(45), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_auditoria_usuario_id", "auditoria", ["usuario_id"])
    op.create_index("ix_auditoria_acao", "auditoria", ["acao"])
    op.create_index("ix_auditoria_criado_em", "auditoria", ["criado_em"])


def downgrade() -> None:
    op.drop_table("auditoria")
    op.drop_column("usuario", "bloqueado_ate")
    op.drop_column("usuario", "falhas_login")
