"""Copia ui/ para build_ui/ui carimbando a versão no index.html (evita cache antigo da janela)."""
import os
import re
import shutil
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
versao = re.search(r'^VERSAO = "(.+)"', open(os.path.join(RAIZ, "app", "version.py"), encoding="utf-8").read(), re.M).group(1)
destino = os.path.join(RAIZ, "build_ui", "ui")
shutil.rmtree(destino, ignore_errors=True)
shutil.copytree(os.path.join(RAIZ, "ui"), destino)
idx = os.path.join(destino, "index.html")
texto = open(idx, encoding="utf-8").read()
if "__VERSAO__" not in texto:
    sys.exit("index.html sem o marcador __VERSAO__")
open(idx, "w", encoding="utf-8").write(texto.replace("__VERSAO__", versao))
print(f"Interface preparada para a versão {versao}: {destino}")
