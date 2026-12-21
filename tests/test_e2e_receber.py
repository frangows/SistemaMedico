"""E2E: modo desenvolvedor e contas a receber (vencimento, NF no recebimento, baixa)."""
import os
import sys
import tempfile
import threading
from datetime import date, timedelta

BASE = tempfile.mkdtemp()
os.environ["CONSULTORIO_BASE"] = BASE
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAIDA = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
os.makedirs(SAIDA, exist_ok=True)

from playwright.sync_api import sync_playwright  # noqa: E402

from app import paths  # noqa: E402
from dev_server import criar_servidor  # noqa: E402

paths.garantir_pastas()
open(os.path.join(paths.PASTA_DADOS, "modo_dev.txt"), "w").close()
srv = criar_servidor(8797)
threading.Thread(target=srv.serve_forever, daemon=True).start()
api = srv.api
api.assistente_dados()
assert api.assistente_concluir({"medica": "Ana Souza", "pin": "2468", "iss": 2.01})["ok"]
hoje = date.today()
p1 = api.paciente_salvar({"nome": "Marcos Vencido"})["dados"]
p2 = api.paciente_salvar({"nome": "Paula Convênio"})["dados"]
r = api.atendimento_salvar({"paciente_id": p1, "data": (hoje - timedelta(days=20)).isoformat(), "valor": 40000,
                            "convenio": "PAX", "vencimento": (hoje - timedelta(days=5)).isoformat(),
                            "nf_no_recebimento": True})
assert r["ok"], r
erros = []

with sync_playwright() as pw:
    nav = pw.chromium.launch(channel="chrome")
    pg = nav.new_page(viewport={"width": 1366, "height": 820}, locale="pt-BR")
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.goto("http://127.0.0.1:8797/index.html?dev=1")
    pg.wait_for_selector("#faixa-dev")
    assert pg.is_visible("#faixa-dev") and pg.is_visible(".selo-dev")
    pg.wait_for_selector("text=1 recebimento(s) vencido(s)")
    pg.screenshot(path=os.path.join(SAIDA, "01_inicio_dev_vencido.png"))

    # novo atendimento a receber, NF no recebimento, vencimento em 15 dias
    pg.click("#i-atend")
    pg.fill("#sp-busca", "paula")
    pg.wait_for_selector("#sp-res .item")
    pg.keyboard.press("Enter")
    pg.click("#at-valor")
    pg.keyboard.type("35000")
    pg.click("#at-pago button[data-p='0']")
    pg.wait_for_selector("#at-receber-bloco:not([hidden])")
    pg.click("#at-venc-atalhos .chip[data-dias='15']")
    pg.click("#at-nf-seg button[data-nf='receb']")
    pg.wait_for_selector("#at-conta >> text=calculado quando a NF for emitida")
    venc = (hoje + timedelta(days=15)).strftime("%d/%m/%Y")
    pg.wait_for_selector(f"#at-conta >> text=vence {venc}")
    pg.screenshot(path=os.path.join(SAIDA, "02_atendimento_a_receber.png"))
    pg.click("text=Registrar atendimento >> nth=-1")
    pg.wait_for_selector("text=Atendimento registrado")

    # contas a receber
    pg.click("a[data-rota=atendimentos]")
    pg.click("#at-abas button[data-f=a_receber]")
    pg.wait_for_selector("text=Vencidos")
    txt = pg.inner_text("#at-lista")
    assert "Marcos Vencido" in txt and "Paula Convênio" in txt and "NF a emitir" in txt, txt
    pg.screenshot(path=os.path.join(SAIDA, "03_contas_a_receber.png"))

    # baixa parcial do vencido, com novo vencimento, emitindo a NF
    pg.click("[data-baixa] >> nth=0")
    pg.wait_for_selector("#d-formas")
    assert pg.is_checked("#d-nf")  # NF pendente vem marcada
    pg.click("#d-formas .chip[data-forma='PIX']")
    pg.click("#d-valor")
    pg.keyboard.type("10000")
    pg.wait_for_selector("#d-novo-venc-campo:not([hidden])")
    pg.screenshot(path=os.path.join(SAIDA, "04_dar_baixa.png"))
    pg.click("#d-registrar")
    pg.wait_for_selector("text=Recebimento parcial registrado")
    pg.wait_for_selector(".modal >> text=Falta receber")
    a = api.atendimentos_listar(None, None)["dados"]["lista"]
    marcos = [x for x in a if x["paciente"] == "Marcos Vencido"][0]
    assert marcos["nf"] == 1 and marcos["falta"] == 30000 and not marcos["vencido"], marcos
    pg.keyboard.press("Escape")

    # configurações: modo dev com registros
    pg.click("a[data-rota=config]")
    pg.wait_for_selector("text=Modo desenvolvedor ativo")
    pg.click("[data-log=sistema]")
    pg.wait_for_selector("#log-txt")
    pg.keyboard.press("Escape")
    nav.close()

srv.shutdown()
assert not erros, erros
print("E2E receber OK ->", SAIDA)
