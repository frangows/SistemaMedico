"""Instalador da atualização — roda dentro do Consultorio.exe da versão NOVA.

O programa antigo baixa e extrai a versão nova em dados/atualizacao/nova/ e
inicia o executável novo assim:

    Consultorio.exe --aplicar-atualizacao --app "<pasta do programa>" --pid <processo antigo>

Este módulo então:
  1. espera o programa antigo fechar;
  2. move Consultorio.exe e _internal/ atuais para dados/atualizacao/anterior/;
  3. copia a versão nova para a pasta do programa;
  4. se algo falhar, devolve a versão anterior;
  5. abre o programa (novo, ou o antigo se a troca falhou).

dados/, backups_locais/ e logs/ nunca são tocados. Tudo é registrado em
logs/atualizacao.log desde a primeira linha.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime

NOME_EXE = "Consultorio.exe"
PROTEGIDOS = {"dados", "backups_locais", "logs"}

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000


class Registro:
    def __init__(self, app: str):
        pasta = os.path.join(app, "logs")
        os.makedirs(pasta, exist_ok=True)
        self.caminho = os.path.join(pasta, "atualizacao.log")

    def __call__(self, msg: str) -> None:
        try:
            with open(self.caminho, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
        except OSError:
            pass


def iniciar_desanexado(args: list[str], cwd: str) -> None:
    """Inicia um processo que continua vivo depois que este fechar."""
    if os.name != "nt":
        subprocess.Popen(args, cwd=cwd, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
        return
    base = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    for flags in (base | CREATE_BREAKAWAY_FROM_JOB, base):  # sem "breakaway" se o Windows não permitir
        try:
            subprocess.Popen(args, cwd=cwd, creationflags=flags, close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            if flags == base:
                raise


def processo_vivo(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x00100000 | 0x1000, False, pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            return k32.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT = ainda rodando
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def esperar_fechar(pid: int, limite_s: float = 90) -> bool:
    fim = time.time() + limite_s
    while time.time() < fim:
        if not processo_vivo(pid):
            return True
        time.sleep(0.3)
    return False


def _com_tentativas(fn, *args, tentativas: int = 15, espera: float = 0.7):
    for t in range(tentativas):
        try:
            return fn(*args)
        except OSError:
            if t == tentativas - 1:
                raise
            time.sleep(espera)  # antivírus ou Windows ainda segurando o arquivo


def _remover(caminho: str) -> None:
    if os.path.isdir(caminho) and not os.path.islink(caminho):
        shutil.rmtree(caminho)
    elif os.path.exists(caminho):
        os.remove(caminho)


def _copiar(origem: str, destino: str) -> None:
    if os.path.isdir(origem):
        shutil.copytree(origem, destino)
    else:
        shutil.copy2(origem, destino)


def trocar_arquivos(app: str, origem: str, log) -> bool:
    """Troca os arquivos do programa. Retorna True se a versão nova ficou no lugar."""
    anterior = os.path.join(app, "dados", "atualizacao", "anterior")
    if os.path.exists(anterior):
        _com_tentativas(shutil.rmtree, anterior)
    os.makedirs(anterior)
    itens = [n for n in os.listdir(origem) if n not in PROTEGIDOS]
    if NOME_EXE not in itens:
        log(f"ERRO: {NOME_EXE} não encontrado em {origem}")
        return False
    movidos: list[str] = []
    copiados: list[str] = []
    try:
        for n in itens:
            atual = os.path.join(app, n)
            if os.path.lexists(atual):
                _com_tentativas(shutil.move, atual, os.path.join(anterior, n))
                movidos.append(n)
        log(f"Versão atual guardada em {anterior} ({len(movidos)} itens)")
        for n in itens:
            _com_tentativas(_copiar, os.path.join(origem, n), os.path.join(app, n))
            copiados.append(n)
        log(f"Versão nova copiada ({len(copiados)} itens)")
        return True
    except Exception as e:
        log(f"FALHA ao trocar arquivos: {e!r}. Devolvendo a versão anterior.")
        for n in itens:  # remove o que foi copiado (inteiro ou pela metade)
            alvo = os.path.join(app, n)
            if os.path.lexists(alvo) and (n in copiados or n in movidos):
                try:
                    _com_tentativas(_remover, alvo, tentativas=5)
                except OSError as e2:
                    log(f"  não consegui remover {alvo}: {e2!r}")
        for n in movidos:
            try:
                _com_tentativas(shutil.move, os.path.join(anterior, n), os.path.join(app, n))
            except OSError as e2:
                log(f"  não consegui devolver {n}: {e2!r}")
        log("Versão anterior devolvida.")
        return False


def executar(argv: list[str]) -> int:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--aplicar-atualizacao", action="store_true")
    p.add_argument("--app", required=True)
    p.add_argument("--pid", type=int, default=0)
    p.add_argument("--origem", default="")
    p.add_argument("--nao-abrir", action="store_true")  # usado nos testes
    a, _ = p.parse_known_args(argv[1:])
    app = os.path.abspath(a.app)
    origem = os.path.abspath(a.origem or os.path.dirname(os.path.abspath(sys.executable)))
    log = Registro(app)
    log(f"Atualizador iniciado. Origem: {origem} | Programa: {app} | Aguardando processo {a.pid}")
    try:
        if not esperar_fechar(a.pid):
            log("ERRO: o programa antigo não fechou em 90 s. Atualização cancelada.")
        else:
            time.sleep(1.0)
            if trocar_arquivos(app, origem, log):
                log("Atualização concluída com sucesso.")
    except Exception:
        log("ERRO inesperado:\n" + traceback.format_exc())
    exe = os.path.join(app, NOME_EXE)
    if not a.nao_abrir:
        try:
            iniciar_desanexado([exe], app)
            log(f"Programa aberto: {exe}")
        except Exception as e:
            log(f"ERRO ao abrir o programa: {e!r}. Abra manualmente: {exe}")
    return 0
