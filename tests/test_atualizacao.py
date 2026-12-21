"""Testa verificação e download da atualização contra um 'GitHub' falso local."""
import hashlib
import io
import json
import os
import sys
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ["CONSULTORIO_BASE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import atualizacao, paths  # noqa: E402

paths.garantir_pastas()


def montar_zip(extra=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Consultorio/Consultorio.exe", b"MZ fake")
        z.writestr("Consultorio/_internal/ui/index.html", "<html>")
        z.writestr("Consultorio/dados/consultorio.db", "NAO DEVE IR")
        if extra:
            z.writestr(extra, "x")
    return buf.getvalue()


ESTADO = {"tag": "v0.3.0", "zip": montar_zip(), "sha": None, "404": False}


class GH(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        base = f"http://127.0.0.1:{self.server.server_port}"
        if self.path.startswith("/repos/") and "?per_page" in self.path:  # lista (canal de teste)
            def rel(tag, pre, com_arquivos=True):
                return {"tag_name": tag, "prerelease": pre, "draft": False, "body": f"notas {tag}",
                        "published_at": "2026-12-21T10:00:00Z", "html_url": base,
                        "assets": [{"name": "Consultorio_x.zip", "size": len(ESTADO["zip"]), "browser_download_url": base + "/zip"},
                                   {"name": "Consultorio_x.zip.sha256", "size": 90, "browser_download_url": base + "/sha"}]
                        if com_arquivos else []}
            corpo = json.dumps([rel("v0.5.0", True, com_arquivos=False),  # ainda compilando
                                rel("v0.4.0", True), rel("v0.3.0", False),
                                dict(rel("v0.9.0", True), draft=True)]).encode()
        elif self.path.startswith("/repos/"):
            if ESTADO["404"]:
                return self.send_error(404)
            corpo = json.dumps({
                "tag_name": ESTADO["tag"], "body": "- Novidade A\n- Correção B",
                "published_at": "2026-12-21T10:00:00Z", "html_url": base + "/pagina",
                "assets": [
                    {"name": "Consultorio_v0.3.0.zip", "size": len(ESTADO["zip"]),
                     "browser_download_url": base + "/zip"},
                    {"name": "Consultorio_v0.3.0.zip.sha256", "size": 90,
                     "browser_download_url": base + "/sha"}]}).encode()
        elif self.path == "/zip":
            corpo = ESTADO["zip"]
        elif self.path == "/sha":
            h = ESTADO["sha"] or hashlib.sha256(ESTADO["zip"]).hexdigest()
            corpo = f"{h}  Consultorio_v0.3.0.zip\n".encode()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


srv = ThreadingHTTPServer(("127.0.0.1", 0), GH)
threading.Thread(target=srv.serve_forever, daemon=True).start()
API = f"http://127.0.0.1:{srv.server_port}"


def verificar(atual="0.2.0"):
    return atualizacao.verificar("eu/consultorio", atual, url_api=API)


def test_versoes():
    assert atualizacao.versao_tupla("v0.10.1") > atualizacao.versao_tupla("0.9.9")
    info = verificar()
    assert info["versao"] == "0.3.0" and "Novidade A" in info["notas"]
    assert verificar("0.3.0") is None and verificar("1.0.0") is None
    ESTADO["404"] = True
    assert verificar() is None
    ESTADO["404"] = False
    try:
        atualizacao.verificar("SEM-BARRA", "0.1.0", url_api=API)
        assert False
    except atualizacao.ErroAtualizacao:
        pass


def test_canal_de_teste():
    teste = atualizacao.verificar("eu/consultorio", "0.2.0", url_api=API, canal_teste=True)
    assert teste["versao"] == "0.4.0" and teste["teste"] is True  # ignora rascunho e a sem arquivos
    assert atualizacao.verificar("eu/consultorio", "0.4.0", url_api=API, canal_teste=True) is None
    normal = verificar()
    assert normal["versao"] == "0.3.0" and normal["teste"] is False  # canal normal: só definitivas


def test_download_ok():
    progresso = []
    raiz = atualizacao.baixar(verificar(), lambda f, t: progresso.append((f, t)))
    assert os.path.isfile(os.path.join(raiz, "Consultorio.exe"))
    assert os.path.isfile(os.path.join(raiz, "_internal", "ui", "index.html"))
    assert not os.path.exists(os.path.join(raiz, "dados"))  # nunca leva dados junto
    assert progresso and progresso[-1][0] == progresso[-1][1]


def test_hash_errado():
    ESTADO["sha"] = "0" * 64
    try:
        atualizacao.baixar(verificar())
        assert False
    except atualizacao.ErroAtualizacao as e:
        assert "SHA-256" in str(e)
    ESTADO["sha"] = None


def test_zip_malicioso():
    ESTADO["zip"] = montar_zip("../../fora.txt")
    try:
        atualizacao.baixar(verificar())
        assert False
    except atualizacao.ErroAtualizacao:
        pass
    ESTADO["zip"] = montar_zip()


def test_aplicar_fora_do_windows():
    try:
        atualizacao.aplicar("x")
        assert False
    except atualizacao.ErroAtualizacao:
        pass


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
    srv.shutdown()
