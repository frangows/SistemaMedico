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

  0. (principal) a mesma propriedade que o Explorer usa na coluna "Status":
     System.StorageProviderState, informada pelo próprio OneDrive
     (1 = só online, 2 = sincronizado, 3 = sempre neste dispositivo).
     Isso funciona mesmo quando o OneDrive não transforma o arquivo em
     "placeholder" (caso observado: atributos 0x20, cf=0, mas estado=2).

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


_shell = None
PROVEDOR_SINCRONIZADO = {1, 2, 3}  # só online, sincronizado, sempre neste dispositivo


def _carregar_shell():
    global _shell
    if _shell is not None:
        return _shell or None
    _shell = False
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                        ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

        class PROPERTYKEY(ctypes.Structure):
            _fields_ = [("fmtid", GUID), ("pid", ctypes.c_ulong)]

        class PROPVARIANT(ctypes.Structure):  # 24 bytes no Windows 64 bits
            _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort),
                        ("r3", ctypes.c_ushort), ("valor", ctypes.c_ulonglong), ("extra", ctypes.c_ulonglong)]

        ole32 = ctypes.WinDLL("ole32")
        shell32 = ctypes.WinDLL("shell32")
        propsys = ctypes.WinDLL("propsys")
        ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        ole32.CoInitializeEx.restype = ctypes.c_long
        ole32.CoUninitialize.restype = None
        ole32.CLSIDFromString.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(GUID)]
        ole32.CLSIDFromString.restype = ctypes.c_long
        ole32.PropVariantClear.argtypes = [ctypes.POINTER(PROPVARIANT)]
        ole32.PropVariantClear.restype = ctypes.c_long
        propsys.PSGetPropertyKeyFromName.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(PROPERTYKEY)]
        propsys.PSGetPropertyKeyFromName.restype = ctypes.c_long
        shell32.SHGetPropertyStoreFromParsingName.argtypes = [
            wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
        shell32.SHGetPropertyStoreFromParsingName.restype = ctypes.c_long
        iid = GUID()
        if ole32.CLSIDFromString("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}", ctypes.byref(iid)) < 0:  # IPropertyStore
            return None
        _shell = (ctypes, ole32, shell32, propsys, PROPERTYKEY, PROPVARIANT, iid)
    except (OSError, AttributeError):
        _shell = False
    return _shell or None


def propriedade_shell(caminho: str, nome: str = "System.StorageProviderState") -> int | None:
    """Lê uma propriedade numérica do arquivo como o Explorer lê. None se não houver."""
    sh = _carregar_shell()
    if not sh:
        return None
    ctypes, ole32, shell32, propsys, PROPERTYKEY, PROPVARIANT, iid = sh
    hr_init = ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
    try:
        chave = PROPERTYKEY()
        if propsys.PSGetPropertyKeyFromName(nome, ctypes.byref(chave)) < 0:
            return None
        loja = ctypes.c_void_p()
        if shell32.SHGetPropertyStoreFromParsingName(caminho, None, 0, ctypes.byref(iid), ctypes.byref(loja)) < 0 \
                or not loja.value:
            return None
        try:
            vtbl = ctypes.cast(loja, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
            get_value = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(PROPERTYKEY),
                                           ctypes.POINTER(PROPVARIANT))(vtbl[5])
            pv = PROPVARIANT()
            if get_value(loja, ctypes.byref(chave), ctypes.byref(pv)) < 0:
                return None
            try:
                if pv.vt in (2, 18):        # VT_I2, VT_UI2
                    return pv.valor & 0xFFFF
                if pv.vt in (3, 19, 22, 23):  # VT_I4, VT_UI4, VT_INT, VT_UINT
                    return pv.valor & 0xFFFFFFFF
                return None                  # vazio ou outro tipo
            finally:
                ole32.PropVariantClear(ctypes.byref(pv))
        finally:
            release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
            release(loja)
    except OSError:
        return None
    finally:
        if hr_init in (0, 1):  # S_OK / S_FALSE: equilibra a inicialização
            ole32.CoUninitialize()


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
    provedor = propriedade_shell(caminho)  # o que o Explorer mostra
    if provedor in PROVEDOR_SINCRONIZADO:
        return "na_nuvem"
    info = _ler(caminho)
    if not info or "erro" in info:
        return "pendente" if provedor else "nao_verificavel"
    est = info["estado_cf"]
    placeholder = est is not None and est != CF_PLACEHOLDER_STATE_INVALID and est & CF_PLACEHOLDER_STATE_PLACEHOLDER
    marcado = _marca_nuvem(info["marca"])
    if not (provedor or dentro_do_onedrive(caminho) or placeholder or marcado):
        return "nao_verificavel"
    if placeholder and est & CF_PLACEHOLDER_STATE_IN_SYNC:
        return "na_nuvem"
    if marcado and not placeholder:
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
    return (f"provedor={propriedade_shell(caminho)} placeholder_status="
            f"{propriedade_shell(caminho, 'System.FilePlaceholderStatus')} "
            f"arquivo[{fmt(info)}] pasta[{fmt(pasta)}] onedrive={dentro_do_onedrive(caminho)} "
            f"raizes={pastas_onedrive()} cldapi={'ok' if (_carregar() or (0, 0, 0, None))[3] else 'ausente'}")
