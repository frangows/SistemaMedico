"""Atualização automática pelas Releases do GitHub.

Fluxo:
 1. verificar(): consulta a última Release do repositório (app/version.py → REPO_GITHUB).
    A Release precisa ter dois arquivos anexados (o workflow do GitHub Actions gera):
        Consultorio_vX.Y.Z.zip
        Consultorio_vX.Y.Z.zip.sha256
 2. baixar(): baixa o .zip para dados/atualizacao/, confere o SHA-256 e extrai.
 3. aplicar(): grava um script PowerShell, inicia o script e o programa fecha.
    O script espera o programa fechar, move a versão atual (Consultorio.exe e
    _internal) para dados/atualizacao/anterior/, coloca a nova no lugar e reabre.
    Se algo falhar, devolve a versão anterior. As pastas dados/ e backups_locais/
    nunca são tocadas.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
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


def verificar(repo: str = REPO_GITHUB, versao_atual: str = VERSAO,
              url_api: str = "https://api.github.com") -> dict | None:
    """Retorna dados da versão nova, ou None se já está na mais recente."""
    repo = (repo or "").strip().strip("/")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ErroAtualizacao("Repositório de atualização não configurado.")
    try:
        with _abrir(f"{url_api}/repos/{repo}/releases/latest") as r:
            dados = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None  # nenhuma release publicada ainda
        raise ErroAtualizacao(f"GitHub respondeu com erro {e.code}.")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ErroAtualizacao("Sem conexão com a internet para verificar atualizações.")
    tag = dados.get("tag_name", "")
    if versao_tupla(tag) <= versao_tupla(versao_atual):
        return None
    assets = {a["name"]: a for a in dados.get("assets", [])}
    zip_ = next((a for n, a in assets.items() if n.lower().endswith(".zip") and n.startswith("Consultorio")), None)
    if not zip_:
        raise ErroAtualizacao(f"A versão {tag} não tem o arquivo .zip anexado.")
    sha = assets.get(zip_["name"] + ".sha256")
    if not sha:
        raise ErroAtualizacao(f"A versão {tag} não tem o arquivo .sha256 anexado.")
    return {"versao": tag.lstrip("vV"), "tag": tag, "notas": (dados.get("body") or "").strip(),
            "publicada": (dados.get("published_at") or "")[:10], "pagina": dados.get("html_url", ""),
            "url_zip": zip_["browser_download_url"], "nome_zip": zip_["name"],
            "tamanho": zip_.get("size", 0), "url_sha": sha["browser_download_url"]}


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


SCRIPT = r"""
param([int]$ProcId, [string]$App, [string]$Nova, [string]$Log)
$ErrorActionPreference = 'Stop'
function Registrar($m) { Add-Content -LiteralPath $Log -Encoding UTF8 -Value ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $m) }
function Mover($de, $para) {
  for ($t = 1; $t -le 10; $t++) {
    try { Move-Item -LiteralPath $de -Destination $para -Force; return }
    catch { if ($t -eq 10) { throw }; Start-Sleep -Milliseconds 700 }
  }
}
$ant = Join-Path $App 'dados\atualizacao\anterior'
try {
  Registrar "Aguardando o sistema fechar (processo $ProcId)"
  $p = Get-Process -Id $ProcId -ErrorAction SilentlyContinue
  if ($p -and -not $p.WaitForExit(90000)) { throw 'O sistema nao fechou a tempo.' }
  Start-Sleep -Milliseconds 1200
  if (Test-Path -LiteralPath $ant) { Remove-Item -LiteralPath $ant -Recurse -Force }
  New-Item -ItemType Directory -Path $ant -Force | Out-Null
  $itens = @(Get-ChildItem -LiteralPath $Nova -Force)
  $movidos = @()
  try {
    foreach ($i in $itens) {
      $atual = Join-Path $App $i.Name
      if (Test-Path -LiteralPath $atual) { Mover $atual $ant; $movidos += $i.Name }
    }
    foreach ($i in $itens) { Mover $i.FullName $App }
    Registrar 'Atualizacao aplicada com sucesso.'
  } catch {
    Registrar "Falha ao trocar arquivos: $_ . Restaurando a versao anterior."
    foreach ($i in $itens) {
      $novo = Join-Path $App $i.Name
      if (($movidos -contains $i.Name) -and (Test-Path -LiteralPath $novo)) { Remove-Item -LiteralPath $novo -Recurse -Force }
    }
    foreach ($n in $movidos) { Mover (Join-Path $ant $n) $App }
    throw
  }
} catch {
  Registrar "ERRO: $_"
}
Start-Process -FilePath (Join-Path $App 'Consultorio.exe') -WorkingDirectory $App
"""


def aplicar(pasta_nova: str) -> None:
    """Inicia o script de troca. Quem chama deve fechar o programa em seguida."""
    if not disponivel():
        raise ErroAtualizacao("A instalação automática só funciona no executável do Windows.")
    app = paths.BASE
    script = os.path.join(PASTA, "atualizar.ps1")
    with open(script, "w", encoding="utf-8-sig") as f:  # BOM: PowerShell lê acentos corretamente
        f.write(SCRIPT)
    log_arq = os.path.join(paths.PASTA_LOGS, "atualizacao.log")
    flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_PROCESS_GROUP | NO_WINDOW
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
         "-File", script, "-ProcId", str(os.getpid()), "-App", app, "-Nova", pasta_nova, "-Log", log_arq],
        creationflags=flags, close_fds=True, cwd=PASTA,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log.info("Atualização iniciada a partir de %s", pasta_nova)


def limpar_sobras() -> None:
    """Remove downloads antigos (mantém 'anterior' até a próxima atualização)."""
    for nome in ("baixado", "nova"):
        shutil.rmtree(os.path.join(PASTA, nome), ignore_errors=True)
