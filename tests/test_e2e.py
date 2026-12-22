"""Teste de ponta a ponta da interface no Chrome (Playwright).

    python tests/test_e2e.py [pasta_capturas]
"""
import os
import sys
import tempfile
import threading
from datetime import date, timedelta

BASE = tempfile.mkdtemp()
NUVEM = os.path.join(tempfile.mkdtemp(), "OneDrive")
os.makedirs(NUVEM)
os.environ["CONSULTORIO_BASE"] = BASE
os.environ["OneDrive"] = NUVEM
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAIDA = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
os.makedirs(SAIDA, exist_ok=True)

from playwright.sync_api import sync_playwright  # noqa: E402

from dev_server import criar_servidor  # noqa: E402

srv = criar_servidor(8799)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8799/index.html?dev=1"
erros = []


def foto(pg, nome, inteira=False):
    pg.wait_for_timeout(250)
    pg.screenshot(path=os.path.join(SAIDA, nome + ".png"), full_page=inteira)


with sync_playwright() as pw:
    nav = pw.chromium.launch(channel="chrome")
    pg = nav.new_page(viewport={"width": 1366, "height": 820}, locale="pt-BR")
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and erros.append(m.text))
    pg.goto(URL)

    # ---------------- assistente
    pg.wait_for_selector("text=Bem-vinda ao seu consultório")
    foto(pg, "01_assistente_boasvindas")
    pg.click("#a-seguir")
    assert pg.inner_text("#a-erro") == "Informe seu nome."
    pg.fill("#a-medica", "Ana Paula Souza")
    pg.fill("#a-cons", "Consultório Dra. Ana")
    pg.click("#a-seguir")
    pg.fill("#a-pin", "2468")
    pg.fill("#a-pin2", "2468")
    foto(pg, "02_assistente_pin")
    pg.click("#a-seguir")
    pg.wait_for_selector("text=Onde guardar o backup?")
    pg.fill("#a-sub", "Backup Consultorio Ana")
    foto(pg, "03_assistente_backup")
    pg.click("#a-seguir")
    chave = pg.inner_text(".chave-caixa")
    assert len(chave) == 24
    pg.click("#a-seguir")
    assert "Confirme" in pg.inner_text("#a-erro")
    pg.check("#a-guardou")
    foto(pg, "04_assistente_chave")
    pg.click("#a-seguir")
    pg.wait_for_selector("text=Taxas da maquininha")
    foto(pg, "05_assistente_taxas")
    pg.click("#a-seguir")
    foto(pg, "06_assistente_nf")
    pg.click("#a-seguir")
    pg.wait_for_selector("text=Tudo pronto!")
    foto(pg, "07_assistente_resumo")
    pg.click("#a-seguir")

    # ---------------- início vazio
    pg.wait_for_selector("text=Nenhum atendimento registrado hoje")
    assert os.path.isdir(os.path.join(NUVEM, "Backup Consultorio Ana"))
    foto(pg, "08_inicio_vazio")

    # cadastra pacientes pela API (dados de exemplo) + um pela interface
    api = srv.api
    hoje = date.today()
    exemplos = [("Maria Aparecida dos Santos", "65999871234", "1958-03-14", True, 90),
                ("João Pedro Almeida", "65981234567", None, False, None),
                ("Carla Beatriz Moreira", "6533224455", (hoje + timedelta(days=2)).replace(year=1987).isoformat(), True, 60),
                ("Roberto Nunes", "", "1971-08-02", False, None),
                ("Fernanda Lima Costa", "65992223344", hoje.replace(year=1995).isoformat(), False, None),
                ("Antônio Carlos Ribeiro", "65996665544", "1949-11-30", True, 90)]
    for nome, tel, nasc, med, inter in exemplos:
        r = api.paciente_salvar({"nome": nome, "telefone": tel, "nascimento": nasc,
                                 "medicacao_continua": med, "intervalo_dias": inter})
        assert r["ok"], r

    pg.click("text=Novo paciente")
    pg.fill("#fp-nome", "Luciana Ferreira Gomes")
    pg.fill("#fp-tel", "65991112233")
    assert pg.input_value("#fp-tel") == "(65) 99111-2233", pg.input_value("#fp-tel")
    pg.fill("#fp-nasc", "1983-06-21")
    pg.fill("#fp-cpf", "52998224725")
    assert pg.input_value("#fp-cpf") == "529.982.247-25"
    pg.fill("#fp-obs", "Alergia a dipirona.\nPrefere atendimento pela manhã.")
    pg.click("#fp-med + .trilho")
    foto(pg, "09_form_paciente")
    pg.click("text=Cadastrar paciente")
    pg.wait_for_selector("h1:has-text('Luciana Ferreira Gomes')")
    foto(pg, "10_ficha")

    # ---------------- atendimento pela ficha: R$ 500 no Crédito 2x com NF
    pg.click("#f-atend")
    pg.wait_for_selector("#at-valor")
    pg.click("#at-valor")
    pg.keyboard.press("Delete")
    pg.keyboard.type("50000")
    pg.click("#at-formas .chip[data-forma='Crédito 2x']")
    pg.check("#at-nf", force=True) if not pg.is_checked("#at-nf") else None
    pg.wait_for_selector("#at-conta >> text=R$ 461,80")
    foto(pg, "09b_atendimento_novo")
    pg.click("text=Registrar atendimento >> nth=-1")
    pg.wait_for_selector("text=Atendimento registrado")
    pg.wait_for_selector(".status.pago")
    # segundo: online, PAX, a receber
    pg.click("#f-atend")
    pg.wait_for_selector("#at-valor")
    pg.click("#at-mod .chip[data-mod='Online']")
    pg.click("#at-conv .chip[data-conv='PAX']")
    pg.click("#at-valor")
    pg.keyboard.press("Delete")
    pg.keyboard.type("30000")
    pg.click("#at-pago button[data-p='0']")
    pg.wait_for_selector("#at-conta >> text=Fica a receber")
    pg.click("text=Registrar atendimento >> nth=-1")
    pg.wait_for_selector(".faixa.alerta >> text=a receber deste paciente")
    foto(pg, "10b_ficha_atendimentos")
    # receber depois, dividido entre PIX e Débito
    pg.click(".status.a_receber")
    pg.wait_for_selector("#d-formas")
    pg.click("#d-formas .chip[data-forma='PIX']")
    pg.click("#d-valor")
    pg.keyboard.press("Delete")
    pg.keyboard.type("10000")
    foto(pg, "10c_receber_pagamento")
    pg.click("#d-registrar")
    pg.wait_for_selector("text=Pagamento registrado")
    pg.wait_for_selector(".modal >> text=Falta receber")
    pg.click("#d-formas .chip[data-forma='Débito']")
    pg.click("#d-registrar")
    pg.wait_for_selector(".modal >> text=Quitado")
    pg.keyboard.press("Escape")
    pg.wait_for_selector(".faixa.alerta", state="detached")

    # duplicado
    pg.click("#f-editar")
    pg.fill("#fp-nome", "Roberto Nunes")
    pg.click("text=Salvar alterações")
    pg.wait_for_selector("text=Paciente parecido já cadastrado")
    pg.click("text=Cancelar >> nth=-1")
    pg.keyboard.press("Escape")

    # arquivar e desfazer
    pg.click("#f-arquivar")
    pg.wait_for_selector("text=Paciente arquivado")
    foto(pg, "11_ficha_arquivada")
    pg.click(".aviso:has-text('Paciente arquivado') button")
    pg.wait_for_selector(".faixa.info", state="detached")

    # início com dados + busca
    pg.click("a[data-rota=inicio]")
    pg.wait_for_selector("text=Aniversariantes da semana")
    foto(pg, "12_inicio")
    pg.fill("#busca-inicio", "ma")
    pg.wait_for_selector("#resultados .item")
    foto(pg, "13_inicio_busca")
    pg.keyboard.press("Enter")
    pg.wait_for_selector(".ficha-topo")

    # novo atendimento pelo início (escolhe paciente e divide pagamento)
    pg.click("a[data-rota=inicio]")
    pg.click("#i-atend")
    pg.fill("#sp-busca", "joão")
    pg.wait_for_selector("#sp-res .item")
    pg.keyboard.press("Enter")
    pg.wait_for_selector(".paciente-escolhido >> text=João Pedro Almeida")
    pg.click("#at-valor")
    pg.keyboard.type("99")
    pg.click("#at-data")
    pg.click("#at-valor")
    pg.keyboard.type("40000")
    assert pg.input_value("#at-valor") == "R$ 400,00", pg.input_value("#at-valor")
    pg.click("#at-formas .chip[data-forma='Dinheiro']")
    pg.click("#at-dividir")
    pg.select_option("#at-forma2", "Crédito 1x")
    pg.click("#at-valor2")
    pg.keyboard.type("15000")
    pg.wait_for_timeout(300)
    foto(pg, "12b_atendimento_dividido")
    pg.click("text=Registrar atendimento >> nth=-1")
    pg.wait_for_selector("text=Atendimento registrado")
    pg.click("a[data-rota=atendimentos]")
    pg.wait_for_selector(".dia")
    foto(pg, "12c_atendimentos")
    txt = pg.inner_text("#at-lista")
    assert "Dinheiro + Crédito 1x" in txt and "R$ 400,00" in txt and "Presencial · Particular" in txt, txt
    pg.click("a[data-rota=receber]")
    pg.wait_for_selector("text=Nada a receber")
    # Configurações agora fica no rodapé do menu, acima de Bloquear
    pg.click(".lateral-rodape a[data-rota=config]")
    pg.wait_for_selector("h1:has-text('Configurações')")

    # lista de pacientes
    pg.click("a[data-rota=pacientes]")
    pg.wait_for_selector("#p-lista .item")
    foto(pg, "14_pacientes")
    pg.click("#p-abas button[data-f=medicacao]")
    pg.wait_for_timeout(200)
    assert len(pg.query_selector_all("#p-lista .item")) == 4

    # excluir e desfazer
    pg.click("#p-abas button[data-f=ativos]")
    pg.click("#p-lista >> text=Roberto Nunes")
    pg.click("#f-excluir")
    pg.click(".modal .btn-perigo")
    pg.wait_for_selector("text=Paciente excluído")
    pg.click(".aviso:has-text('Paciente excluído') button")
    pg.wait_for_selector("h1:has-text('Roberto Nunes')")

    # configurações
    pg.click("a[data-rota=config]")
    pg.wait_for_selector("#c-abas")
    assert pg.locator("#conteudo .secao:not([hidden])").count() == 1
    foto(pg, "15_config", inteira=True)
    pg.click("#c-abas [data-aba=seguranca]")
    foto(pg, "15c_config_seguranca")
    pg.click("#c-chave")
    pg.fill("#m-pin", "2468")
    pg.click(".modal .btn")
    pg.wait_for_selector(".modal .chave-caixa")
    assert pg.inner_text(".modal .chave-caixa") == chave
    foto(pg, "16_config_chave")
    pg.keyboard.press("Escape")
    pg.click("#c-abas [data-aba=maquininha]")
    foto(pg, "15d_config_maquininha")
    pg.click("#c-tx-mudar")
    pg.fill("[data-forma='Débito']", "1,49")
    pg.click("text=Salvar novas taxas")
    pg.wait_for_selector("text=1,49%")
    pg.click("#c-abas [data-aba=consultas]")
    pg.click("[data-add=modalidade]")
    pg.fill("#l-nome", "Retorno")
    pg.click(".modal >> text=Salvar")
    pg.wait_for_selector("#c-lista-modalidade >> text=Retorno")
    # valores do Particular (fixo, primeira linha, sem excluir)
    linha = pg.locator("#c-convenios tr[data-conv]").first
    assert "Particular" in linha.inner_text() and linha.locator("[data-excluir-conv]").count() == 0
    linha.locator("[data-editar-conv]").click()
    pg.locator(".modal input[data-mod]").last.click()
    pg.keyboard.type("20000")
    pg.click(".modal >> text=Salvar")
    pg.wait_for_selector("#c-convenios >> text=R$ 200,00")
    # novo convênio com valor
    pg.click("[data-add-conv]")
    pg.fill("#cv-nome", "Unimed")
    pg.locator(".modal input[data-mod]").first.click()
    pg.keyboard.type("18000")
    pg.click(".modal >> text=Salvar")
    pg.wait_for_selector("#c-convenios >> text=Unimed")
    assert "R$ 180,00" in pg.inner_text("#c-convenios")
    pg.click("#c-abas [data-aba=nf]")
    pg.click("#c-iss-nova")
    pg.fill("#i-aliq", "3")
    pg.fill("#i-data", "2031-01-01")
    pg.click(".modal >> text=Salvar")
    pg.wait_for_selector("text=3,00%")
    pg.click("#c-abas [data-aba=maquininha]")
    pg.click("#c-tx-hist")
    pg.wait_for_selector(".modal >> text=Histórico de taxas")
    foto(pg, "16b_historico_taxas")
    pg.keyboard.press("Escape")
    pg.click("#c-abas [data-aba=consultas]")
    foto(pg, "15b_config_consultas")
    pg.click("#c-abas [data-aba=backup]")
    foto(pg, "15e_config_backup")
    pg.click("#c-bk-agora")
    pg.wait_for_selector("text=Backup feito e enviado para a nuvem")

    # atualização disponível (simulada)
    import time
    srv.api._atu_info = {"versao": "0.3.0", "tag": "v0.3.0", "publicada": "2026-12-28",
                         "notas": "- Entregas de medicação contínua\n- Relatórios do mês\n- Correções",
                         "pagina": "", "url_zip": "", "nome_zip": "", "tamanho": 1, "url_sha": ""}
    srv.api._atu_verificado = time.time()
    pg.evaluate("verificarAtualizacao(false)")
    pg.wait_for_selector("#btn-atualizacao:not([hidden])")
    pg.click("a[data-rota=inicio]")
    pg.wait_for_selector("text=Nova versão 0.3.0 do sistema disponível")
    pg.click("#i-atualizar")
    pg.wait_for_selector(".novidades >> text=Relatórios do mês")
    foto(pg, "18_atualizacao")
    pg.click("text=Atualizar agora")
    pg.wait_for_selector(".modal >> text=só funciona no programa instalado")
    pg.keyboard.press("Escape")

    # bloqueio e PIN
    pg.click("#btn-bloquear")
    pg.wait_for_selector(".teclado")
    for n in "1111":
        pg.click(f".teclado [data-n='{n}']")
    pg.wait_for_selector("text=PIN incorreto.")
    foto(pg, "17_pin")
    for n in "2468":
        pg.keyboard.press(n)
    pg.wait_for_selector("#app:not([hidden])")

    # esqueci o PIN
    pg.click("#btn-bloquear")
    pg.click("#esqueci")
    pg.fill("#r-chave", chave.lower())
    pg.fill("#r-pin", "1357")
    pg.click("text=Criar novo PIN")
    pg.wait_for_selector("#app:not([hidden])")
    assert srv.api.desbloquear("1357")["ok"]
    nav.close()

srv.shutdown()
erros = [e for e in erros if "favicon" not in e]
assert not erros, erros
print("E2E OK ->", SAIDA)
