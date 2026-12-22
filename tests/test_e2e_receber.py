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
# valores: PAX Presencial R$ 150, Particular Presencial R$ 300
_l = api.config_obter()["dados"]["listas"]
_pres = next(m["id"] for m in _l["modalidade"] if m["nome"] == "Presencial")
_pax = next(c["id"] for c in _l["convenio"] if c["nome"] == "PAX")
_part = next(c["id"] for c in _l["convenio"] if c["nome"] == "Particular")
assert api.convenio_salvar("PAX", {_pres: 15000}, _pax)["ok"]
assert api.convenio_salvar("Particular", {_pres: 30000}, _part)["ok"]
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

    # contas a receber (menu próprio), com selo de vencidos
    assert pg.inner_text("#selo-receber") == "1"
    pg.click("a[data-rota=receber]")
    pg.wait_for_selector("#cr-lista tr[data-at]")
    txt = pg.inner_text("#cr-lista")
    assert "Marcos Vencido" in txt and "Paula Convênio" in txt and "NF a emitir" in txt, txt
    pg.screenshot(path=os.path.join(SAIDA, "03_contas_a_receber.png"))
    pg.click("#cr-sit button[data-s=vencidos]")
    assert pg.locator("#cr-lista tr[data-at]").count() == 1
    pg.click("#cr-sit button[data-s=todos]")
    pg.select_option("#cr-ordem", "valor_asc")
    assert pg.locator("#cr-lista tr[data-at] .item-nome").first.inner_text() == "Paula Convênio"
    pg.select_option("#cr-ordem", "venc_asc")
    pg.select_option("#cr-conv", "PAX")
    assert pg.locator("#cr-lista tr[data-at]").count() == 1
    pg.click("#cr-limpar")
    pg.wait_for_selector("#cr-lista tr[data-at] >> nth=1")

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

    # cadastro com convênio, carteirinha e endereço; atendimento já vem com o convênio
    pg.click("a[data-rota=pacientes]")
    pg.click("#p-novo")
    pg.fill("#fp-nome", "Joana Carteirinha")
    pg.select_option("#fp-conv", "PAX")
    pg.fill("#fp-cart", "PAX 0099-12")
    pg.fill("#fp-log", "Rua das Flores")
    pg.fill("#fp-num", "45")
    pg.fill("#fp-bairro", "Centro")
    pg.fill("#fp-cidade", "Cuiabá")
    pg.fill("#fp-uf", "mt")
    pg.screenshot(path=os.path.join(SAIDA, "05_cadastro_endereco.png"), full_page=True)
    pg.click("text=Cadastrar paciente")
    pg.wait_for_selector("h1:has-text('Joana Carteirinha')")
    txt = pg.inner_text(".dados")
    assert "PAX 0099-12" in txt and "Rua das Flores, 45" in txt and "Cuiabá/MT" in txt, txt
    pg.screenshot(path=os.path.join(SAIDA, "06_ficha_endereco.png"))
    pg.click("#f-atend")
    pg.wait_for_selector("#at-conv .chip.ativo")
    assert pg.inner_text("#at-conv .chip.ativo") == "PAX"
    assert pg.input_value("#at-valor") == "R$ 150,00", pg.input_value("#at-valor")
    pg.click("#at-conv .chip[data-conv=Particular]")
    assert pg.input_value("#at-valor") == "R$ 300,00", pg.input_value("#at-valor")
    pg.screenshot(path=os.path.join(SAIDA, "07_atendimento_valor_convenio.png"))
    pg.keyboard.press("Escape")

    # tratamento "nenhum" fica salvo
    pg.click("a[data-rota=config]")
    pg.click("#c-abas [data-aba=consultorio]")
    pg.select_option("#c-trat", "")
    pg.click("#c-salvar-cons")
    pg.wait_for_selector("text=Dados do consultório salvos")
    pg.click("a[data-rota=inicio]")
    pg.wait_for_selector("h1:has-text(', Ana')")
    assert "Dra." not in pg.inner_text("h1") and "Dra." not in pg.inner_text("#marca-sub")

    # configurações: modo dev com registros
    pg.click("a[data-rota=config]")
    pg.click("#c-abas [data-aba=sistema]")
    pg.wait_for_selector("text=Modo desenvolvedor ativo")
    pg.click("[data-log=sistema]")
    pg.wait_for_selector("#log-txt")
    pg.keyboard.press("Escape")
    nav.close()

srv.shutdown()
assert not erros, erros
print("E2E receber OK ->", SAIDA)
