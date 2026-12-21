"""Atualização automática pelas Releases do GitHub.

Fluxo:
 1. verificar(): consulta a última Release do repositório (app/version.py → REPO_GITHUB).
    A Release precisa ter dois arquivos anexados (o workflow do GitHub Actions gera):
        Consultorio_vX.Y.Z.zip
        Consultorio_vX.Y.Z.zip.sha256
 2. baixar(): baixa o .zip para dados/atualizacao/, confere o SHA-256 e extrai.
 3. aplicar(): inicia o Consultorio.exe NOVO (já extraído) em modo instalador
    e o programa atual fecha. O instalador (app/instalador.py) espera o antigo
    fechar, troca Consultorio.exe e _internal/, reabre e registra tudo em
    logs/atualizacao.log. Se algo falhar, devolve a versão anterior.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
import zipfile

from . import paths
from .version import REPO_GITHUB, VERSAO

log = logging.getLogger(__name__)
PASTA = os.path.join(paths.PASTA_DADOS, "atualizacao")
NOME_EXE = "Consultorio.exe"
TIMEOUT = 15


class ErroAtualizacao(Exception):
    pass


def versao_tupla(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v or "")[:3]
    return tuple(int(x) for x in nums) if nums else (0,)


def _abrir(url: str, accept: str = "application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "Consultorio-App"})
    return urllib.request.urlopen(req, timeout=TIMEOUT)


def disponivel() -> bool:
    """Só atualiza o executável no Windows (em desenvolvimento, só avisa)."""
    return bool(getattr(sys, "frozen", False)) and os.name == "nt"


def _info_da_release(dados: dict) -> dict | None:
    """Extrai os dados úteis de uma Release; None se faltar o .zip ou o .sha256."""
    assets = {a["name"]: a for a in dados.get("assets", [])}
    zip_ = next((a for n, a in assets.items() if n.lower().endswith(".zip") and n.startswith("Consultorio")), None)
    if not zip_:
        return None
    sha = assets.get(zip_["name"] + ".sha256")
    if not sha:
        return None
    tag = dados.get("tag_name", "")
    return {"versao": tag.lstrip("vV"), "tag": tag, "notas": (dados.get("body") or "").strip(),
            "publicada": (dados.get("published_at") or "")[:10], "pagina": dados.get("html_url", ""),
            "url_zip": zip_["browser_download_url"], "nome_zip": zip_["name"],
            "tamanho": zip_.get("size", 0), "url_sha": sha["browser_download_url"],
            "teste": bool(dados.get("prerelease"))}


def verificar(repo: str = REPO_GITHUB, versao_atual: str = VERSAO,
              url_api: str = "https://api.github.com", canal_teste: bool = False) -> dict | None:
    """Retorna dados da versão nova, ou None se já está na mais recente.

    Canal normal: só versões definitivas (/releases/latest).
    Canal de teste (modo desenvolvedor): também pré-releases — pega a maior versão.
    """
    repo = (repo or "").strip().strip("/")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ErroAtualizacao("Repositório de atualização não configurado.")
    url = f"{url_api}/repos/{repo}/releases" + ("?per_page=15" if canal_teste else "/latest")
    try:
        with _abrir(url) as r:
            dados = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None  # nenhuma release publicada ainda
        raise ErroAtualizacao(f"GitHub respondeu com erro {e.code}.")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ErroAtualizacao("Sem conexão com a internet para verificar atualizações.")
    if canal_teste:
        candidatas = [r for r in dados if not r.get("draft")]
    else:
        candidatas = [dados]
    melhor = None
    for rel in candidatas:
        tag = rel.get("tag_name", "")
        if versao_tupla(tag) <= versao_tupla(versao_atual):
            continue
        info = _info_da_release(rel)
        if info is None:
            if not canal_teste:
                raise ErroAtualizacao(f"A versão {tag} ainda não tem os arquivos anexados.")
            continue  # pré-release ainda compilando
        if melhor is None or versao_tupla(tag) > versao_tupla(melhor["tag"]):
            melhor = info
    return melhor


def baixar(info: dict, progresso=lambda feito, total: None) -> str:
    """Baixa, confere o SHA-256 e extrai. Retorna a pasta com a versão nova."""
    if os.path.isdir(PASTA):
        for nome in ("baixado", "nova"):
            shutil.rmtree(os.path.join(PASTA, nome), ignore_errors=True)
    destino = os.path.join(PASTA, "baixado")
    os.makedirs(destino, exist_ok=True)
    try:
        with _abrir(info["url_sha"], "application/octet-stream") as r:
            esperado = r.read().decode("utf-8", "replace").split()[0].strip().lower()
    except Exception:
        raise ErroAtualizacao("Não foi possível baixar o arquivo de verificação.")
    if not re.fullmatch(r"[0-9a-f]{64}", esperado):
        raise ErroAtualizacao("Arquivo de verificação inválido.")

    arq = os.path.join(destino, os.path.basename(info["nome_zip"]))
    h = hashlib.sha256()
    try:
        with _abrir(info["url_zip"], "application/octet-stream") as r, open(arq, "wb") as f:
            total = int(r.headers.get("Content-Length") or info.get("tamanho") or 0)
            feito = 0
            while True:
                bloco = r.read(256 * 1024)
                if not bloco:
                    break
                f.write(bloco)
                h.update(bloco)
                feito += len(bloco)
                progresso(feito, total)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ErroAtualizacao(f"O download foi interrompido ({e}). Tente de novo.")
    if h.hexdigest() != esperado:
        os.remove(arq)
        raise ErroAtualizacao("O arquivo baixado está corrompido (verificação SHA-256 falhou).")

    nova = os.path.join(PASTA, "nova")
    try:
        with zipfile.ZipFile(arq) as z:
            for nome in z.namelist():  # proteção contra caminhos maliciosos no zip
                alvo = os.path.realpath(os.path.join(nova, nome))
                if not alvo.startswith(os.path.realpath(nova) + os.sep):
                    raise ErroAtualizacao("Pacote de atualização inválido.")
            z.extractall(nova)
    except zipfile.BadZipFile:
        raise ErroAtualizacao("Pacote de atualização inválido.")
    raiz = _achar_raiz(nova)
    if not raiz:
        raise ErroAtualizacao(f"O pacote não contém {NOME_EXE}.")
    for proibido in ("dados", "backups_locais", "logs"):
        shutil.rmtree(os.path.join(raiz, proibido), ignore_errors=True)
    return raiz


def _achar_raiz(pasta: str) -> str | None:
    for atual, dirs, arquivos in os.walk(pasta):
        if NOME_EXE in arquivos:
            return atual
        if atual.count(os.sep) - pasta.count(os.sep) >= 2:
            dirs[:] = []
    return None


def aplicar(pasta_nova: str) -> None:
    """Inicia o Consultorio.exe NOVO em modo instalador. Quem chama deve fechar o
    programa logo em seguida: o instalador espera este processo terminar."""
    from .instalador import Registro, iniciar_desanexado
    if not disponivel():
        raise ErroAtualizacao("A instalação automática só funciona no executável do Windows.")
    exe_novo = os.path.join(pasta_nova, NOME_EXE)
    if not os.path.isfile(exe_novo):
        raise ErroAtualizacao("Pacote da atualização incompleto.")
    reg = Registro(paths.BASE)
    reg(f"Iniciando o instalador da versão nova: {exe_novo}")
    try:
        iniciar_desanexado([exe_novo, "--aplicar-atualizacao", "--app", paths.BASE,
                            "--pid", str(os.getpid())], pasta_nova)
    except OSError as e:
        reg(f"ERRO ao iniciar o instalador: {e!r}")
        raise ErroAtualizacao(f"Não foi possível iniciar a atualização ({e}).")
    log.info("Atualização iniciada a partir de %s", pasta_nova)


def limpar_sobras() -> None:
    """Remove downloads antigos (mantém 'anterior' até a próxima atualização)."""
    for nome in ("baixado", "nova"):
        shutil.rmtree(os.path.join(PASTA, nome), ignore_errors=True)
