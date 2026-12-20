"""Caminhos do aplicativo portátil.

Tudo fica ao lado do executável (ou do main.py, em desenvolvimento):
    dados/            banco SQLite
    backups_locais/   cópias criptografadas recentes
    logs/             registro de erros
"""
import os
import sys


def pasta_base() -> str:
    override = os.environ.get("CONSULTORIO_BASE")
    if override:
        return override
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


BASE = pasta_base()
PASTA_DADOS = os.path.join(BASE, "dados")
PASTA_BACKUPS = os.path.join(BASE, "backups_locais")
PASTA_LOGS = os.path.join(BASE, "logs")
ARQUIVO_DB = os.path.join(PASTA_DADOS, "consultorio.db")
ARQUIVO_LOCK = os.path.join(PASTA_DADOS, "consultorio.lock")


def garantir_pastas() -> None:
    for p in (PASTA_DADOS, PASTA_BACKUPS, PASTA_LOGS):
        os.makedirs(p, exist_ok=True)


def pasta_gravavel() -> bool:
    try:
        garantir_pastas()
        teste = os.path.join(PASTA_DADOS, ".teste_escrita")
        with open(teste, "w") as f:
            f.write("ok")
        os.remove(teste)
        return True
    except OSError:
        return False
