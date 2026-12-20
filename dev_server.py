"""Servidor de desenvolvimento: abre a interface no navegador comum.

    python dev_server.py      →  http://localhost:8765/index.html?dev=1

Útil para ajustar o visual sem gerar o executável. Os diálogos de escolher
pasta/arquivo não abrem neste modo (digite o caminho no campo).
"""
import json
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import paths  # noqa: E402
from app.api import Api  # noqa: E402

PASTA_UI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")


def criar_servidor(porta: int = 8765, caminho_db: str | None = None) -> ThreadingHTTPServer:
    paths.garantir_pastas()
    api = Api(caminho_db or paths.ARQUIVO_DB)

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=PASTA_UI, **k)

        def log_message(self, *a):
            pass

        def do_POST(self):
            if not self.path.startswith("/api/"):
                return self.send_error(404)
            metodo = self.path[5:]
            fn = getattr(api, metodo, None)
            if metodo.startswith("_") or not getattr(fn, "endpoint", False):
                return self.send_error(404)
            n = int(self.headers.get("Content-Length", 0))
            args = json.loads(self.rfile.read(n) or b"[]")
            corpo = json.dumps(fn(*args)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

    srv = ThreadingHTTPServer(("127.0.0.1", porta), Handler)
    srv.api = api
    return srv


if __name__ == "__main__":
    s = criar_servidor()
    print("Abra http://localhost:8765/index.html?dev=1")
    s.serve_forever()
