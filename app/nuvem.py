"""Confere se um backup dentro da pasta do OneDrive já foi enviado para a nuvem.

Como decide:
  1. A pasta é do OneDrive? → o caminho está dentro de uma das pastas que o
     próprio OneDrive informa ao Windows (variáveis OneDrive, OneDriveConsumer,
     OneDriveCommercial), ou o arquivo já carrega a marca de nuvem.
  2. O arquivo foi enviado? → lido sem abrir/baixar o arquivo:
       • estado da Cloud Files API (CfGetPlaceholderStateFromFindData):
         "placeholder" + "em sincronia" = enviado (o check verde do Explorer);
       • ou a marca de nuvem (reparse point IO_REPARSE_TAG_CLOUD_*) que o
         OneDrive só coloca no arquivo depois de enviá-lo.

Resultados: "na_nuvem", "pendente", "nao_verificavel".
diagnostico() devolve os valores brutos para o registro (logs/sistema.log).
"""
from __future__ import annotations

import os

CF_PLACEHOLDER_STATE_PLACEHOLDER = 0x1
CF_PLACEHOLDER_STATE_IN_SYNC = 0x8
CF_PLACEHOLDER_STATE_INVALID = 0xFFFFFFFF
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
IO_REPARSE_TAG_CLOUD = 0x9000001A        # família de marcas da nuvem (0x9000_X01A)
IO_REPARSE_TAG_CLOUD_MASK = 0x0000F000

_api = None


def _carregar():
    """Carrega as funções do Windows. Retorna None fora do Windows."""
    global _api
    if _api is not None:
        return _api or None
    _api = False
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.FindFirstFileW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.WIN32_FIND_DATAW)]
    k32.FindFirstFileW.restype = wintypes.HANDLE
    k32.FindClose.argtypes = [wintypes.HANDLE]
    cf = None
    try:
        cld = ctypes.WinDLL("cldapi.dll")
        cf = cld.CfGetPlaceholderStateFromFindData
        cf.argtypes = [ctypes.POINTER(wintypes.WIN32_FIND_DATAW)]
        cf.restype = wintypes.DWORD
    except (OSError, AttributeError):
        cf = None
    _api = (ctypes, wintypes, k32, cf)
    return _api


def _ler(caminho: str) -> dict | None:
    api = _carregar()
    if not api:
        return None
    ctypes, wintypes, k32, cf = api
    dados = wintypes.WIN32_FIND_DATAW()
    h = k32.FindFirstFileW(caminho.rstrip("\\/"), ctypes.byref(dados))
    if h is None or h == 0 or h == ctypes.c_void_p(-1).value:
        return {"erro": ctypes.get_last_error()}
    try:
        estado = cf(ctypes.byref(dados)) if cf else None
    finally:
        k32.FindClose(h)
    atrib = dados.dwFileAttributes
    marca = dados.dwReserved0 if atrib & FILE_ATTRIBUTE_REPARSE_POINT else 0
    return {"atributos": atrib, "marca": marca, "estado_cf": estado}


def _marca_nuvem(marca: int) -> bool:
    return bool(marca) and (marca & ~IO_REPARSE_TAG_CLOUD_MASK) == IO_REPARSE_TAG_CLOUD


def pastas_onedrive() -> list[str]:
    vistas = []
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        p = os.environ.get(var)
        if p and os.path.isdir(p):
            r = os.path.normcase(os.path.realpath(p))
            if r not in vistas:
                vistas.append(r)
    return vistas


def dentro_do_onedrive(caminho: str) -> bool:
    alvo = os.path.normcase(os.path.realpath(caminho))
    return any(alvo == r or alvo.startswith(r.rstrip("\\/") + os.sep) for r in pastas_onedrive())


def estado_arquivo(caminho: str) -> str:
    if os.name != "nt" or not caminho or not os.path.isfile(caminho):
        return "nao_verificavel"
    info = _ler(caminho)
    if not info or "erro" in info:
        return "nao_verificavel"
    est = info["estado_cf"]
    placeholder = est is not None and est != CF_PLACEHOLDER_STATE_INVALID and est & CF_PLACEHOLDER_STATE_PLACEHOLDER
    marcado = _marca_nuvem(info["marca"])
    if not (dentro_do_onedrive(caminho) or placeholder or marcado):
        return "nao_verificavel"
    if placeholder:
        return "na_nuvem" if est & CF_PLACEHOLDER_STATE_IN_SYNC else "pendente"
    if marcado:
        return "na_nuvem"
    return "pendente"


def diagnostico(caminho: str) -> str:
    """Texto com os valores brutos, para o registro."""
    if os.name != "nt":
        return "fora do Windows"
    info = _ler(caminho) or {}
    pasta = _ler(os.path.dirname(caminho)) or {}

    def fmt(d):
        if "erro" in d:
            return f"erro={d['erro']}"
        e = d.get("estado_cf")
        return (f"atrib=0x{d.get('atributos', 0):X} marca=0x{d.get('marca', 0):X} "
                f"cf={'n/d' if e is None else hex(e)}")
    return (f"arquivo[{fmt(info)}] pasta[{fmt(pasta)}] onedrive={dentro_do_onedrive(caminho)} "
            f"raizes={pastas_onedrive()} cldapi={'ok' if (_carregar() or (0, 0, 0, None))[3] else 'ausente'}")
