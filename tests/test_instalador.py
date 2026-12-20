"""Testa a troca de arquivos feita pelo instalador da atualização."""
import os
import subprocess
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from app import instalador  # noqa: E402


def escrever(caminho, texto):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(texto)


def ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def montar():
    base = tempfile.mkdtemp(prefix="Usuário Ã ")  # acentos e espaço no caminho
    app = os.path.join(base, "Consultorio")
    escrever(os.path.join(app, "Consultorio.exe"), "ANTIGO")
    escrever(os.path.join(app, "_internal", "velho.txt"), "v")
    escrever(os.path.join(app, "dados", "consultorio.db"), "DADOS")
    escrever(os.path.join(app, "backups_locais", "b.cbk"), "BK")
    origem = os.path.join(app, "dados", "atualizacao", "nova", "Consultorio")
    escrever(os.path.join(origem, "Consultorio.exe"), "NOVO")
    escrever(os.path.join(origem, "_internal", "novo.txt"), "n")
    escrever(os.path.join(origem, "_internal", "ui", "index.html"), "<html>")
    return app, origem


def pid_encerrado():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def test_troca_ok():
    app, origem = montar()
    instalador.executar(["x", "--aplicar-atualizacao", "--app", app, "--origem", origem,
                         "--pid", str(pid_encerrado()), "--nao-abrir"])
    assert ler(os.path.join(app, "Consultorio.exe")) == "NOVO"
    assert os.path.isfile(os.path.join(app, "_internal", "ui", "index.html"))
    assert not os.path.exists(os.path.join(app, "_internal", "velho.txt"))
    assert ler(os.path.join(app, "dados", "consultorio.db")) == "DADOS"
    assert ler(os.path.join(app, "backups_locais", "b.cbk")) == "BK"
    ant = os.path.join(app, "dados", "atualizacao", "anterior")
    assert ler(os.path.join(ant, "Consultorio.exe")) == "ANTIGO"
    log = ler(os.path.join(app, "logs", "atualizacao.log"))
    assert "Atualizador iniciado" in log and "concluída com sucesso" in log, log


def test_espera_processo_antigo():
    app, origem = montar()
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1.5)"])
    import threading
    threading.Thread(target=proc.wait, daemon=True).start()  # no Linux, evita processo "zumbi"
    t0 = time.time()
    instalador.executar(["x", "--app", app, "--origem", origem, "--pid", str(proc.pid), "--nao-abrir"])
    proc.wait()
    assert time.time() - t0 >= 1.4
    assert ler(os.path.join(app, "Consultorio.exe")) == "NOVO"


def test_falha_devolve_versao_anterior():
    """Se a cópia da versão nova falhar no meio, a versão antiga volta inteira."""
    orig_copiar = instalador._copiar
    orig_kw = dict(instalador._com_tentativas.__kwdefaults__)

    def quebra(o, d):
        if o.endswith("_internal"):
            os.makedirs(d)  # deixa uma cópia pela metade
            raise OSError("disco cheio (simulado)")
        return orig_copiar(o, d)

    instalador._copiar = quebra
    instalador._com_tentativas.__kwdefaults__.update(tentativas=2, espera=0)
    app, origem = montar()
    try:
        ok = instalador.trocar_arquivos(app, origem, instalador.Registro(app))
    finally:
        instalador._copiar = orig_copiar
        instalador._com_tentativas.__kwdefaults__.update(orig_kw)
    assert not ok
    assert ler(os.path.join(app, "Consultorio.exe")) == "ANTIGO"
    assert os.path.isfile(os.path.join(app, "_internal", "velho.txt"))
    assert not os.path.exists(os.path.join(app, "_internal", "novo.txt"))
    assert ler(os.path.join(app, "dados", "consultorio.db")) == "DADOS"
    assert "Devolvendo a versão anterior" in ler(os.path.join(app, "logs", "atualizacao.log"))


def test_pelo_main():
    """O executável novo entra no modo instalador pelo main.py, sem abrir janela."""
    app, origem = montar()
    r = subprocess.run([sys.executable, os.path.join(RAIZ, "main.py"), "--aplicar-atualizacao",
                        "--app", app, "--origem", origem, "--pid", str(pid_encerrado()), "--nao-abrir"],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert ler(os.path.join(app, "Consultorio.exe")) == "NOVO"


def test_processo_desanexado_roda():
    """No Windows (compilação do GitHub) testa os mesmos parâmetros usados para abrir o instalador."""
    pasta = tempfile.mkdtemp()
    alvo = os.path.join(pasta, "ok.txt")
    instalador.iniciar_desanexado([sys.executable, "-c",
                                   f"import time; time.sleep(0.5); open({alvo!r}, 'w').write('ok')"], pasta)
    for _ in range(100):
        if os.path.exists(alvo):
            break
        time.sleep(0.1)
    assert os.path.exists(alvo), "o processo desanexado não executou"


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
