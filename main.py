"""Consultório — ponto de entrada.

Desenvolvimento:  python main.py
"""
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler

import webview

from app import paths
from app.api import Api
from app.version import NOME_APP, VERSAO


def pasta_recursos() -> str:
    # No executável, os arquivos da interface ficam em sys._MEIPASS
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def configurar_log() -> None:
    h = RotatingFileHandler(os.path.join(paths.PASTA_LOGS, "sistema.log"),
                            maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[h])


class InstanciaUnica:
    """Impede abrir o sistema duas vezes ao mesmo tempo."""

    def __init__(self, caminho: str):
        self.f = open(caminho, "a+")
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.ok = True
        except OSError:
            self.ok = False


def limpar_cache_janela() -> None:
    """Apaga o cache do WebView2 (arquivos da interface), mantendo o resto."""
    import shutil
    base = os.path.join(paths.PASTA_DADOS, "webview", "EBWebView", "Default")
    for nome in ("Cache", "Code Cache", "GPUCache", "Service Worker"):
        shutil.rmtree(os.path.join(base, nome), ignore_errors=True)
    logging.info("Cache da janela limpo após atualização")


def mensagem_erro(texto: str) -> None:
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, texto, NOME_APP, 0x10)
    else:
        print(texto, file=sys.stderr)


def main() -> int:
    if "--aplicar-atualizacao" in sys.argv:  # este é o executável NOVO instalando a si mesmo
        from app.instalador import executar
        return executar(sys.argv)
    if not paths.pasta_gravavel():
        mensagem_erro(f"Sem permissão para gravar em:\n{paths.BASE}\n\n"
                      "Coloque a pasta do sistema em Documentos ou na Área de Trabalho.")
        return 1
    configurar_log()
    trava = InstanciaUnica(os.path.join(paths.PASTA_DADOS, "aberto.lock"))
    if not trava.ok:
        mensagem_erro("O sistema já está aberto.")
        return 0

    api = Api(paths.ARQUIVO_DB)
    if api._atualizado_de:
        limpar_cache_janela()  # versão nova: não reaproveitar a interface antiga guardada em cache
    janela = webview.create_window(
        NOME_APP, url=os.path.join(pasta_recursos(), "ui", "index.html"), js_api=api,
        width=1280, height=820, min_size=(1000, 680), maximized=True,
        background_color="#f4f6f8", text_select=True)
    api._definir_janela(janela)

    parar = threading.Event()

    def backup_periodico():
        # confere a cada 20 s: backup ~90 s depois da última alteração
        # (no máximo um a cada 5 min) e pelo menos um por dia
        while not parar.wait(20):
            api.backup_automatico()

    def ao_iniciar():
        threading.Thread(target=backup_periodico, daemon=True).start()
        api.backup_automatico()

    def ao_fechar():
        parar.set()
        api.ao_fechar()

    janela.events.closed += ao_fechar
    logging.info("Sistema aberto (versão %s)", VERSAO)
    webview.start(ao_iniciar, http_server=True, private_mode=False,
                  storage_path=os.path.join(paths.PASTA_DADOS, "webview"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
