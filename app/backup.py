"""Backup criptografado com CHAVE DE RECUPERAÇÃO.

Como funciona (sem senha extra para a médica decorar):
  • No primeiro uso é gerada uma chave de dados aleatória (fica neste computador)
    e uma chave de recuperação no formato XXXX-XXXX-XXXX-XXXX-XXXX, que ela
    imprime/guarda. A chave de recuperação também pode ser vista de novo em
    Configurações (pedindo o PIN).
  • Cada backup é criptografado com a chave de dados. Dentro do arquivo vai uma
    cópia da chave de dados "trancada" com a chave de recuperação.
  • Restaurar NESTE computador: automático. Em OUTRO computador: pede a chave
    de recuperação.

Frequência: um backup logo após cada alteração (agrupando as feitas em sequência,
no máximo um a cada 5 minutos) e pelo menos um por dia.

Formato do arquivo .cbk:
  b"CBK2" | id da chave (8) | sal (16) | tamanho (4) | chave trancada | dados (Fernet)
"""
from __future__ import annotations

import base64
import hashlib
import io
import os
import secrets
import shutil
import sqlite3
import struct
import tempfile
import zipfile
from datetime import datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from . import paths

MAGICO = b"CBK2"
EXT = ".cbk"
PREFIXO = "consultorio_"
SUBPASTA_NUVEM = "Consultorio Backup"
ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem 0/O e 1/I


class ErroBackup(Exception):
    pass


# --------------------------------------------------------------- chaves
def nova_chave_dados() -> str:
    return Fernet.generate_key().decode()


def nova_chave_recuperacao() -> str:
    s = "".join(secrets.choice(ALFABETO) for _ in range(20))
    return "-".join(s[i:i + 4] for i in range(0, 20, 4))


def normalizar_chave(texto: str) -> str:
    s = "".join(c for c in (texto or "").upper() if c in ALFABETO)
    return "-".join(s[i:i + 4] for i in range(0, len(s), 4))


def _id_chave(chave_dados: str) -> bytes:
    return hashlib.sha256(chave_dados.encode()).digest()[:8]


def _derivar(chave_recuperacao: str, sal: bytes) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=sal, iterations=300_000)
    return base64.urlsafe_b64encode(kdf.derive(normalizar_chave(chave_recuperacao).encode()))


def criptografar(dados: bytes, chave_dados: str, chave_recuperacao: str) -> bytes:
    sal = os.urandom(16)
    trancada = Fernet(_derivar(chave_recuperacao, sal)).encrypt(chave_dados.encode())
    return (MAGICO + _id_chave(chave_dados) + sal + struct.pack(">I", len(trancada)) + trancada
            + Fernet(chave_dados.encode()).encrypt(dados))


def _ler_cabecalho(conteudo: bytes) -> tuple[bytes, bytes, bytes, bytes]:
    if not conteudo.startswith(MAGICO):
        raise ErroBackup("Este arquivo não é um backup do sistema.")
    kid, sal = conteudo[4:12], conteudo[12:28]
    (n,) = struct.unpack(">I", conteudo[28:32])
    return kid, sal, conteudo[32:32 + n], conteudo[32 + n:]


def precisa_chave(caminho: str, chave_dados_local: str) -> bool:
    with open(caminho, "rb") as f:
        kid, *_ = _ler_cabecalho(f.read(64))
    return not chave_dados_local or kid != _id_chave(chave_dados_local)


def descriptografar(conteudo: bytes, chave_dados_local: str = "",
                    chave_recuperacao: str = "") -> tuple[bytes, str]:
    """Retorna (dados, chave_de_dados_usada)."""
    kid, sal, trancada, token = _ler_cabecalho(conteudo)
    if chave_dados_local and kid == _id_chave(chave_dados_local):
        chave = chave_dados_local
    else:
        if not chave_recuperacao:
            raise ErroBackup("Este backup foi feito em outro computador. "
                             "Informe a chave de recuperação.")
        try:
            chave = Fernet(_derivar(chave_recuperacao, sal)).decrypt(trancada).decode()
        except InvalidToken:
            raise ErroBackup("Chave de recuperação incorreta.")
    try:
        return Fernet(chave.encode()).decrypt(token), chave
    except InvalidToken:
        raise ErroBackup("O arquivo de backup está danificado.")


# --------------------------------------------------------------- backup
def _copia_sqlite(con: sqlite3.Connection) -> bytes:
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        destino = sqlite3.connect(tmp)
        con.backup(destino)
        destino.close()
        with open(tmp, "rb") as f:
            return f.read()
    finally:
        os.remove(tmp)


def _gravar_atomico(caminho: str, conteudo: bytes) -> None:
    tmp = caminho + ".tmp"
    with open(tmp, "wb") as f:
        f.write(conteudo)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, caminho)


def validar_subpasta(nome: str) -> str:
    nome = " ".join((nome or "").split()).strip(" .")
    if not nome:
        return SUBPASTA_NUVEM
    if len(nome) > 60 or any(c in nome for c in '\\/:*?"<>|'):
        raise ErroBackup('Nome de subpasta inválido (não use \\ / : * ? " < > |).')
    return nome


def gerar_backup(con: sqlite3.Connection, chave_dados: str, chave_recuperacao: str,
                 pasta_nuvem: str = "", subpasta: str = SUBPASTA_NUVEM) -> dict:
    if not chave_dados or not chave_recuperacao:
        raise ErroBackup("Backup ainda não configurado.")
    paths.garantir_pastas()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("consultorio.db", _copia_sqlite(con))
    conteudo = criptografar(buf.getvalue(), chave_dados, chave_recuperacao)
    nome = f"{PREFIXO}{datetime.now():%Y%m%d_%H%M%S}{EXT}"
    local = os.path.join(paths.PASTA_BACKUPS, nome)
    _gravar_atomico(local, conteudo)
    aplicar_retencao(paths.PASTA_BACKUPS)
    res = {"arquivo": nome, "local": local, "nuvem": None, "erro_nuvem": None}
    if pasta_nuvem:
        try:
            if not os.path.isdir(pasta_nuvem):
                raise OSError("pasta não encontrada")
            dest_dir = os.path.join(pasta_nuvem, validar_subpasta(subpasta))
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, nome)
            # copia o arquivo já pronto de uma vez (sem arquivo temporário renomeado
            # dentro da pasta sincronizada, que fazia o OneDrive processar 2 mudanças)
            shutil.copyfile(local, dest)
            aplicar_retencao(dest_dir)
            res["nuvem"] = dest
        except OSError as e:
            res["erro_nuvem"] = str(e)
    return res


def _data_do_arquivo(nome: str) -> datetime | None:
    try:
        return datetime.strptime(nome[len(PREFIXO):-len(EXT)], "%Y%m%d_%H%M%S")
    except ValueError:
        return None


def listar_backups(pasta: str) -> list[tuple[datetime, str]]:
    if not os.path.isdir(pasta):
        return []
    itens = [(d, os.path.join(pasta, n)) for n in os.listdir(pasta)
             if n.startswith(PREFIXO) and n.endswith(EXT) and (d := _data_do_arquivo(n))]
    return sorted(itens, reverse=True)


def aplicar_retencao(pasta: str, diarios: int = 7, semanais: int = 4, mensais: int = 12,
                     horas_recentes: int = 24, agora_: datetime | None = None) -> list[str]:
    """Mantém TODOS os backups das últimas 24 h e, antes disso, o mais recente de
    cada um dos últimos 7 dias, 4 semanas e 12 meses."""
    itens = listar_backups(pasta)
    limite = (agora_ or datetime.now()) - timedelta(hours=horas_recentes)
    manter: set[str] = {p for d, p in itens if d >= limite}
    for chave, limite in ((lambda d: d.date(), diarios),
                          (lambda d: d.isocalendar()[:2], semanais),
                          (lambda d: (d.year, d.month), mensais)):
        vistos: list = []
        for d, p in itens:
            k = chave(d)
            if k not in vistos:
                vistos.append(k)
                if len(vistos) > limite:
                    break
                manter.add(p)
    removidos = []
    for _, p in itens:
        if p not in manter:
            try:
                os.remove(p)
                removidos.append(p)
            except OSError:
                pass
    return removidos


def restaurar(arquivo: str, destino_db: str, chave_dados_local: str = "",
              chave_recuperacao: str = "") -> str:
    """Substitui o banco pelo do backup. Retorna a chave de dados do backup
    (para continuar fazendo backups compatíveis)."""
    with open(arquivo, "rb") as f:
        dados, chave = descriptografar(f.read(), chave_dados_local, chave_recuperacao)
    try:
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            banco = z.read("consultorio.db")
    except (zipfile.BadZipFile, KeyError):
        raise ErroBackup("O conteúdo do backup é inválido.")
    pasta = os.path.dirname(destino_db)
    fd, tmp = tempfile.mkstemp(suffix=".db", dir=pasta)
    os.close(fd)
    with open(tmp, "wb") as f:
        f.write(banco)
    try:
        c = sqlite3.connect(tmp)
        ok = c.execute("PRAGMA integrity_check").fetchone()[0]
        tem = c.execute("SELECT 1 FROM sqlite_master WHERE name='pacientes'").fetchone()
        c.close()
    except sqlite3.DatabaseError:
        ok, tem = "erro", None
    if ok != "ok" or not tem:
        os.remove(tmp)
        raise ErroBackup("O banco dentro do backup está danificado.")
    if os.path.exists(destino_db):
        raiz, ext = os.path.splitext(destino_db)
        shutil.copy2(destino_db, f"{raiz}_antes_restauracao_{datetime.now():%Y%m%d_%H%M%S}{ext}")
    for extra in ("-wal", "-shm"):
        if os.path.exists(destino_db + extra):
            os.remove(destino_db + extra)
    os.replace(tmp, destino_db)
    return chave


def detectar_pastas_nuvem() -> list[dict]:
    """Procura OneDrive e Google Drive instalados neste computador."""
    achadas: list[dict] = []
    vistos: set[str] = set()

    def add(nome, caminho):
        if caminho and os.path.isdir(caminho):
            real = os.path.normcase(os.path.realpath(caminho))
            if real not in vistos:
                vistos.add(real)
                achadas.append({"nome": nome, "caminho": caminho})

    for var, nome in (("OneDriveConsumer", "OneDrive"), ("OneDriveCommercial", "OneDrive (trabalho)"),
                      ("OneDrive", "OneDrive")):
        add(nome, os.environ.get(var))
    casa = os.path.expanduser("~")
    add("OneDrive", os.path.join(casa, "OneDrive"))
    for letra in "GHIJKLMN":
        for sub in ("Meu Drive", "My Drive"):
            add("Google Drive", f"{letra}:\\{sub}")
    add("Google Drive", os.path.join(casa, "Google Drive"))
    add("Dropbox", os.path.join(casa, "Dropbox"))
    return achadas
