"""Confere se um arquivo dentro da pasta do OneDrive já foi enviado para a nuvem.

O OneDrive (e outros serviços que usam a "Cloud Files API" do Windows 10/11)
marca cada arquivo com um estado de sincronização — é o mesmo estado que o
Explorer mostra com a nuvem azul / setas / check verde. Lemos esse estado com
CfGetPlaceholderStateFromFindData (cldapi.dll), sem abrir nem baixar o arquivo.

Resultados:
  "na_nuvem"         o serviço confirmou o envio (check verde)
  "pendente"         ainda não enviado (ou o serviço está parado)
  "nao_verificavel"  pasta comum, Google Drive, Windows antigo ou outro sistema
"""
from __future__ import annotations

import os

CF_PLACEHOLDER_STATE_PLACEHOLDER = 0x1
CF_PLACEHOLDER_STATE_SYNC_ROOT = 0x2
CF_PLACEHOLDER_STATE_IN_SYNC = 0x8
CF_PLACEHOLDER_STATE_INVALID = 0xFFFFFFFF

_api = None


def _carregar():
    global _api
    if _api is not None:
        return _api or None
    _api = False
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        cld = ctypes.WinDLL("cldapi.dll")
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        fn = cld.CfGetPlaceholderStateFromFindData
        fn.argtypes = [ctypes.POINTER(wintypes.WIN32_FIND_DATAW)]
        fn.restype = wintypes.DWORD
        k32.FindFirstFileW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.WIN32_FIND_DATAW)]
        k32.FindFirstFileW.restype = wintypes.HANDLE
        k32.FindClose.argtypes = [wintypes.HANDLE]
        _api = (ctypes, wintypes, fn, k32)
    except (OSError, AttributeError):
        _api = False
    return _api or None


def _estado(caminho: str) -> int | None:
    api = _carregar()
    if not api:
        return None
    ctypes, wintypes, fn, k32 = api
    dados = wintypes.WIN32_FIND_DATAW()
    h = k32.FindFirstFileW(caminho.rstrip("\\/"), ctypes.byref(dados))
    if h in (None, 0, wintypes.HANDLE(-1).value):
        return None
    try:
        return fn(ctypes.byref(dados))
    finally:
        k32.FindClose(h)


def pasta_verificavel(pasta: str) -> bool:
    """A pasta é gerenciada por um serviço de nuvem que informa o estado?"""
    st = _estado(pasta)
    return st is not None and st != CF_PLACEHOLDER_STATE_INVALID and bool(
        st & (CF_PLACEHOLDER_STATE_PLACEHOLDER | CF_PLACEHOLDER_STATE_SYNC_ROOT))


def estado_arquivo(caminho: str) -> str:
    if not caminho or not os.path.isfile(caminho):
        return "nao_verificavel"
    if not pasta_verificavel(os.path.dirname(caminho)):
        return "nao_verificavel"
    st = _estado(caminho)
    if st is None or st == CF_PLACEHOLDER_STATE_INVALID:
        return "nao_verificavel"
    if st & CF_PLACEHOLDER_STATE_PLACEHOLDER and st & CF_PLACEHOLDER_STATE_IN_SYNC:
        return "na_nuvem"
    return "pendente"
