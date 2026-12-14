"""Preparação do banco no build da Vercel: migrações, carga inicial e demonstração.

As três etapas são idempotentes, então rodar a cada deploy não duplica nada.
"""

import os
import subprocess
import sys


def main() -> None:
    if not os.environ.get("DATABASE_URL"):
        sys.exit("DATABASE_URL não definida: ligue um banco Postgres ao projeto antes do deploy.")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    subprocess.run([sys.executable, "-m", "app.seed"], check=True)
    if os.environ.get("CARREGAR_DEMO", "").lower() in ("1", "true", "sim"):
        subprocess.run([sys.executable, "-m", "app.demo"], check=True)


if __name__ == "__main__":
    main()
