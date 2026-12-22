import os
import sys
import tempfile
from datetime import date, datetime, timedelta

os.environ["CONSULTORIO_BASE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import backup, paths  # noqa: E402
from app.api import Api  # noqa: E402
from app.db import Banco, cpf_valido, idade  # noqa: E402


def nova_api(base=None):
    base = base or tempfile.mkdtemp()
    os.makedirs(base, exist_ok=True)
    return Api(os.path.join(base, "c.db"))


def ok(r):
    assert r["ok"], r
    return r["dados"]


def configurar(api, nuvem):
    d = ok(api.assistente_dados())
    assert len(d["chave"]) == 24 and d["taxas"][4]["percentual"] == 0.0563
    ok(api.assistente_concluir({"medica": "Ana Paula Souza", "consultorio": "Clínica X", "pin": "2468",
                                "pasta_nuvem": nuvem, "taxas": {"Débito": 1.5}, "iss": 2.01}))
    return d["chave"]


def test_validacoes():
    assert cpf_valido("529.982.247-25") and not cpf_valido("111.111.111-11")
    assert not cpf_valido("529.982.247-24")
    assert idade("2000-12-21", date(2026, 12, 20)) == 25
    assert idade("2000-12-20", date(2026, 12, 20)) == 26


def test_fluxo_completo():
    paths.garantir_pastas()
    nuvem = tempfile.mkdtemp()
    api = nova_api()
    assert not ok(api.estado())["configurado"]
    assert api.pacientes_buscar()["tipo"] == "bloqueado"
    chave = configurar(api, nuvem)
    assert ok(api.config_obter())["taxas"]["taxas"][2]["percentual"] == 0.015
    assert os.listdir(os.path.join(nuvem, backup.SUBPASTA_NUVEM))  # backup inicial
    assert not api.assistente_dados()["ok"]  # já configurado

    # pacientes
    pid = ok(api.paciente_salvar({"nome": "  maria   da silva ", "telefone": "(65) 99999-1234",
                                  "cpf": "529.982.247-25", "nascimento": "1980-05-10",
                                  "medicacao_continua": True, "intervalo_dias": 60}))
    p = ok(api.paciente_obter(pid))
    assert p["nome"] == "maria da silva" and p["telefone"] == "65999991234"
    assert p["intervalo_efetivo"] == 60 and p["linha_do_tempo"][0]["tipo"] == "cadastro"
    r = api.paciente_salvar({"nome": "Maria da Silva"})
    assert not r["ok"] and r["tipo"] == "duplicado"
    ok(api.paciente_salvar({"nome": "Maria da Silva", "confirmar_duplicado": True}))
    assert not api.paciente_salvar({"nome": "X", "cpf": "123"})["ok"]
    assert not api.paciente_salvar({"nome": "Fulano", "telefone": "123"})["ok"]
    ok(api.paciente_salvar({"nome": "João Pedro", "telefone": "65 3322-1100"}))
    assert [x["nome"] for x in ok(api.pacientes_buscar("jo"))["lista"]] == ["João Pedro"]
    assert len(ok(api.pacientes_buscar("9999"))["lista"]) == 1
    assert len(ok(api.pacientes_buscar("", "medicacao"))["lista"]) == 1
    ok(api.paciente_arquivar(pid, True))
    assert ok(api.pacientes_buscar())["contagem"] == {"ativos": 2, "medicacao": 0, "arquivados": 1}
    ok(api.paciente_excluir(pid))
    assert not api.paciente_obter(pid)["ok"]
    ok(api.paciente_desfazer_exclusao(pid))
    assert ok(api.paciente_obter(pid))["arquivado"] == 1

    # aniversariantes
    amanha = date.today() + timedelta(days=1)
    ok(api.paciente_salvar({"nome": "Aniversariante", "nascimento": amanha.replace(year=1990).isoformat()}))
    ani = ok(api.inicio())["aniversariantes"]
    assert ani and ani[0]["nome"] == "Aniversariante" and ani[0]["dias_para_aniversario"] == 1

    # pin e chave
    assert not api.chave_ver("0000")["ok"]
    assert ok(api.chave_ver("2468")) == chave
    ok(api.bloquear())
    assert not api.desbloquear("1111")["ok"]
    ok(api.desbloquear("2468"))

    # taxas novas com vigência
    ok(api.taxas_salvar("2030-01-01", {"Débito": 2}))
    hist = ok(api.config_obter())["historico_taxas"]
    assert hist[0]["vigencia"] == "2030-01-01" and len(hist) == 2

    # backup e restauração no mesmo computador (sem chave)
    ok(api.backup_agora())
    arq = backup.listar_backups(os.path.join(nuvem, backup.SUBPASTA_NUVEM))[0][1]
    assert not ok(api.precisa_chave(arq))
    ok(api.paciente_salvar({"nome": "Depois do backup"}))
    ok(api.backup_restaurar(arq))
    nomes = [x["nome"] for x in ok(api.pacientes_buscar())["lista"]]
    assert "Depois do backup" not in nomes and "João Pedro" in nomes

    # computador novo: precisa da chave de recuperação
    api2 = nova_api()
    assert ok(api2.precisa_chave(arq))
    assert not api2.assistente_restaurar(arq, "AAAA-BBBB-CCCC-DDDD-EEEE")["ok"]
    res = ok(api2.assistente_restaurar(arq, chave.lower().replace("-", " ")))
    assert res["pacientes"] >= 2 and ok(api2.estado())["configurado"]
    ok(api2.bloquear())
    ok(api2.desbloquear("2468"))  # PIN veio junto
    api2.ao_fechar()
    api.ao_fechar()


def test_atendimentos():
    paths.garantir_pastas()
    api = nova_api()
    configurar(api, tempfile.mkdtemp())
    pid = ok(api.paciente_salvar({"nome": "Paciente A"}))
    hoje_ = date.today().isoformat()
    sug = ok(api.atendimento_dados(pid))["sugestao"]
    assert sug["modalidade"] == "Presencial" and sug["nf"] is True and sug["valor"] is None
    # valor do Particular para o tipo de consulta
    dd = ok(api.atendimento_dados())
    mod_id = dd["modalidades"][0]["id"]
    part = next(c for c in dd["convenios"] if c["nome"] == "Particular")
    ok(api.convenio_salvar("Particular", {mod_id: 45000}, part["id"]))
    assert ok(api.atendimento_dados(pid))["sugestao"]["valor"] == 45000
    # prévia: R$ 500 no Crédito 2x com NF = taxa 28,15 + ISS 10,05
    c = ok(api.atendimento_calcular(hoje_, 50000, True, [{"forma": "Crédito 2x", "valor": 50000}]))
    assert c["taxas"] == 2815 and c["iss"] == 1005 and c["liquido"] == 46180 and c["falta"] == 0
    aid = ok(api.atendimento_salvar({"paciente_id": pid, "data": hoje_, "modalidade": "Presencial",
                                     "convenio": "Particular", "valor": 50000, "nf": True,
                                     "pagamentos": [{"forma": "Crédito 2x", "valor": 50000}]}))
    a = ok(api.atendimento_obter(aid))
    assert a["status"] == "pago" and a["liquido"] == 46180 and a["formas"] == ["Crédito 2x"]
    # a receber, pagamento depois, dividido
    assert "vencimento" in api.atendimento_salvar({"paciente_id": pid, "data": hoje_, "valor": 30000})["erro"]
    em30 = (date.today() + timedelta(days=30)).isoformat()
    aid2 = ok(api.atendimento_salvar({"paciente_id": pid, "data": hoje_, "modalidade": "Online",
                                      "convenio": "PAX", "valor": 30000, "nf": False, "pagamentos": [],
                                      "vencimento": em30}))
    assert ok(api.atendimento_obter(aid2))["status"] == "a_receber"
    ar = ok(api.inicio())["a_receber"]
    assert ar["qtd"] == 1 and ar["valor"] == 30000 and ar["vencidos_qtd"] == 0
    assert not api.pagamento_registrar(aid2, {"forma": "PIX", "valor": 40000})["ok"]
    ok(api.pagamento_registrar(aid2, {"forma": "PIX", "valor": 10000}))
    assert ok(api.atendimento_obter(aid2))["status"] == "parcial"
    pg = ok(api.pagamento_registrar(aid2, {"forma": "Débito", "valor": 20000}))
    a2 = ok(api.atendimento_obter(aid2))
    assert a2["status"] == "pago" and a2["taxas"] == 300 and a2["liquido"] == 30000 - 300
    assert not api.atendimento_salvar({"paciente_id": pid, "data": hoje_, "valor": 10000,
                                       "vencimento": em30}, aid2)["ok"]
    ok(api.pagamento_excluir(pg))
    assert ok(api.atendimento_obter(aid2))["falta"] == 20000
    # sem cobrança, excesso, validações
    aid3 = ok(api.atendimento_salvar({"paciente_id": pid, "data": hoje_, "valor": 0}))
    assert ok(api.atendimento_obter(aid3))["status"] == "sem_cobranca"
    assert not api.atendimento_salvar({"paciente_id": pid, "data": hoje_, "valor": 100,
                                       "pagamentos": [{"forma": "PIX", "valor": 200}]})["ok"]
    assert not api.atendimento_salvar({"paciente_id": 999, "data": hoje_, "valor": 100})["ok"]
    assert not api.atendimento_salvar({"paciente_id": pid, "data": "1999-01-01", "valor": 100})["ok"]
    # lista e resumo
    ini = date.today().replace(day=1).isoformat()
    r = ok(api.atendimentos_listar(ini, hoje_))
    assert r["resumo"]["qtd"] == 3 and r["resumo"]["valor"] == 80000 and r["resumo"]["recebido"] == 60000
    assert r["resumo"]["a_receber"] == 20000
    assert len(ok(api.atendimentos_listar(ini, hoje_, "a_receber"))["lista"]) == 1
    assert len(ok(api.atendimentos_listar(ini, hoje_, "todos", "PAX"))["lista"]) == 1
    # excluir / desfazer
    ok(api.atendimento_excluir(aid3))
    assert ok(api.atendimentos_listar(ini, hoje_))["resumo"]["qtd"] == 2
    ok(api.atendimento_desfazer_exclusao(aid3))
    # ficha
    f = ok(api.paciente_obter(pid))
    assert len(f["atendimentos"]) == 3 and f["resumo"]["a_receber"] == 20000
    # renomear tipo de consulta mantém histórico
    on_id = [m for m in ok(api.atendimento_dados())["modalidades"] if m["nome"] == "Online"][0]["id"]
    ok(api.lista_salvar("modalidade", "Teleconsulta", None, on_id))
    assert ok(api.atendimento_obter(aid2))["modalidade"] == "Teleconsulta"
    # ISS: histórico
    ok(api.iss_adicionar(3, "2030-01-01"))
    assert len(ok(api.config_obter())["historico_iss"]) == 2
    ok(api.iss_excluir("2030-01-01"))
    assert not api.iss_excluir("2000-01-01")["ok"]
    # subpasta do backup
    nuvem = tempfile.mkdtemp()
    st = ok(api.backup_pasta(nuvem, "Backups Dra Ana"))
    assert os.listdir(os.path.join(nuvem, "Backups Dra Ana")) and st["subpasta"] == "Backups Dra Ana"
    assert not api.backup_pasta(nuvem, "a/b")["ok"]
    api.ao_fechar()


def test_contas_a_receber():
    paths.garantir_pastas()
    api = nova_api()
    configurar(api, tempfile.mkdtemp())   # ISS 2,01%
    pid = ok(api.paciente_salvar({"nome": "Paciente R"}))
    d = date.today()
    ontem, hoje_ = (d - timedelta(days=10)).isoformat(), d.isoformat()
    # atendimento de 10 dias atrás, vencido ontem, NF só no recebimento
    aid = ok(api.atendimento_salvar({"paciente_id": pid, "data": ontem, "valor": 50000,
                                     "nf_no_recebimento": True,
                                     "vencimento": (d - timedelta(days=1)).isoformat()}))
    a = ok(api.atendimento_obter(aid))
    assert a["vencido"] and a["dias_vencimento"] == -1 and a["nf_pendente"] and a["valor_iss"] == 0
    tot = ok(api.contas_a_receber())["total"]
    assert tot["vencidos_qtd"] == 1 and tot["vencidos_valor"] == 50000
    # vencimento antes do atendimento: recusado
    assert not api.atendimento_salvar({"paciente_id": pid, "data": hoje_, "valor": 100,
                                       "vencimento": ontem})["ok"]
    # baixa parcial com novo vencimento
    em15 = (d + timedelta(days=15)).isoformat()
    ok(api.pagamento_registrar(aid, {"forma": "PIX", "valor": 20000, "data": hoje_, "novo_vencimento": em15}))
    a = ok(api.atendimento_obter(aid))
    assert a["status"] == "parcial" and a["falta"] == 30000 and a["vencimento"] == em15 and not a["vencido"]
    # baixa final emitindo a NF agora: ISS sobre o valor total, pela alíquota da data do recebimento
    ok(api.iss_adicionar(5, (d - timedelta(days=2)).isoformat()))
    ok(api.pagamento_registrar(aid, {"forma": "Dinheiro", "valor": 30000, "data": hoje_, "emitir_nf": True}))
    a = ok(api.atendimento_obter(aid))
    assert a["status"] == "pago" and a["nf"] == 1 and a["nf_data"] == hoje_
    assert a["aliq_iss"] == 0.05 and a["valor_iss"] == 2500 and not a["nf_pendente"]
    assert a["liquido"] == 50000 - 2500 and not a["vencido"]
    assert ok(api.contas_a_receber())["total"]["qtd"] == 0
    # NF emitida no atendimento usa a data do atendimento
    aid2 = ok(api.atendimento_salvar({"paciente_id": pid, "data": ontem, "valor": 10000, "nf": True,
                                      "vencimento": em15}))
    assert abs(ok(api.atendimento_obter(aid2))["aliq_iss"] - 0.0201) < 1e-9
    ok(api.vencimento_alterar(aid2, (d + timedelta(days=3)).isoformat()))
    assert ok(api.contas_a_receber())["total"]["semana_qtd"] == 1
    api.ao_fechar()


def test_migracao_v2_para_v3():
    """Banco da versão 0.2.x (schema 2) ganha as colunas novas sem perder dados."""
    import sqlite3
    caminho = os.path.join(tempfile.mkdtemp(), "v2.db")
    b = Banco(caminho)
    pid = b.salvar_paciente({"nome": "Antigo"})
    b.con.execute("INSERT INTO atendimentos(paciente_id,data,valor,nf,aliq_iss,valor_iss,criado_em)"
                  " VALUES(?,?,?,?,?,?,?)", (pid, "2026-12-01", 30000, 1, 0.0201, 603, "x"))
    b.con.commit()
    b.fechar()
    con = sqlite3.connect(caminho)   # simula o banco antigo: remove as colunas novas
    con.executescript("""
        CREATE TABLE at_old AS SELECT id,paciente_id,data,modalidade,convenio,valor,nf,aliq_iss,valor_iss,
            obs,criado_em,atualizado_em,excluido_em FROM atendimentos;
        DROP TABLE atendimentos; ALTER TABLE at_old RENAME TO atendimentos; PRAGMA user_version=2;""")
    con.close()
    b = Banco(caminho)
    a = b.atendimentos()[0]
    assert a["nf_data"] == "2026-12-01" and a["vencimento"] == "2026-12-01" and a["vencido"]
    assert b.con.execute("PRAGMA user_version").fetchone()[0] >= 3
    b.fechar()


def test_v029_tratamento_cadastro_convenio():
    paths.garantir_pastas()
    api = nova_api()
    configurar(api, tempfile.mkdtemp())
    ok(api.config_consultorio({"tratamento": "", "medica": "André", "bloqueio_minutos": 15}))
    assert ok(api.estado())["tratamento"] == "" and ok(api.inicio())["tratamento"] == ""
    ok(api.config_consultorio({"tratamento": "Dr.", "medica": "André", "bloqueio_minutos": 15}))
    assert ok(api.estado())["tratamento"] == "Dr."
    assert ok(api.convenios_lista()) == ["Particular", "PAX"]
    pid = ok(api.paciente_salvar({"nome": "Com Endereço", "cep": "78.040-000", "logradouro": "Av. Getúlio Vargas",
                                  "numero": "100", "bairro": "Centro", "cidade": "Cuiabá", "uf": "mt",
                                  "convenio": "PAX", "carteirinha": "PAX-123456"}))
    p = ok(api.paciente_obter(pid))
    assert p["cep"] == "78040000" and p["uf"] == "MT" and p["carteirinha"] == "PAX-123456"
    assert not api.paciente_salvar({"nome": "X Y", "cep": "123"})["ok"]
    assert not api.paciente_salvar({"nome": "X Y", "uf": "Mato"})["ok"]
    assert ok(api.pacientes_buscar("PAX-1234"))["lista"][0]["id"] == pid
    # atendimento novo já vem com o convênio do cadastro, mesmo havendo atendimento anterior em outro
    assert ok(api.atendimento_dados(pid))["sugestao"]["convenio"] == "PAX"
    ok(api.atendimento_salvar({"paciente_id": pid, "data": date.today().isoformat(), "valor": 100,
                               "convenio": "Particular", "pagamentos": [{"forma": "PIX", "valor": 100}]}))
    assert ok(api.atendimento_dados(pid))["sugestao"]["convenio"] == "PAX"
    api.ao_fechar()


def test_nuvem_regras():
    from app import nuvem
    assert nuvem._marca_nuvem(0x9000001A) and nuvem._marca_nuvem(0x9000601A)
    assert not nuvem._marca_nuvem(0) and not nuvem._marca_nuvem(0xA000000C)
    raiz = tempfile.mkdtemp()
    os.environ["OneDrive"] = raiz
    try:
        assert nuvem.dentro_do_onedrive(os.path.join(raiz, "Consultorio Backup", "x.cbk"))
        assert not nuvem.dentro_do_onedrive(raiz + "-outra/x.cbk")
    finally:
        del os.environ["OneDrive"]
    if os.name == "nt":  # roda na compilação do GitHub (Windows): chamadas reais da API
        arq = os.path.join(tempfile.mkdtemp(), "teste.cbk")
        open(arq, "wb").write(b"x")
        assert nuvem.estado_arquivo(arq) == "nao_verificavel"
        assert nuvem.propriedade_shell(arq) in (None, 0), nuvem.propriedade_shell(arq)
        d = nuvem.diagnostico(arq)
        assert "cf=" in d and "erro=" not in d.split("pasta")[0], d
        print("   diagnóstico Windows:", d)


def test_retencao():
    pasta = tempfile.mkdtemp()
    ini = datetime(2026, 12, 20, 18)
    for h in range(0, 24 * 400, 6):
        d = ini - timedelta(hours=h)
        open(os.path.join(pasta, f"consultorio_{d:%Y%m%d_%H%M%S}.cbk"), "w").close()
    backup.aplicar_retencao(pasta, agora_=ini)
    r = backup.listar_backups(pasta)
    recentes = [d for d, _ in r if d >= ini - timedelta(hours=24)]
    assert len(recentes) == 5  # tudo das últimas 24 h (a cada 6 h)
    assert 16 <= len(r) <= 28 and r[0][0] == ini and r[-1][0] < ini - timedelta(days=300)


def test_backup_apos_alteracao():
    from app import api as api_mod
    paths.garantir_pastas()
    api = nova_api()
    configurar(api, tempfile.mkdtemp())   # já faz o backup inicial
    b = api._db
    agora_ = datetime.now()
    assert not api.precisa_backup(agora_)                       # nada mudou
    ok(api.paciente_salvar({"nome": "Novo"}))
    assert not api.precisa_backup(agora_ + timedelta(seconds=30))   # espera agrupar
    assert not api.precisa_backup(agora_ + timedelta(seconds=120))  # < 5 min do último backup
    assert api.precisa_backup(agora_ + timedelta(minutes=6))
    api._fazer_backup()
    assert not b.alterado_desde_backup()
    assert not api.precisa_backup(agora_ + timedelta(minutes=7))
    assert api.precisa_backup(agora_ + timedelta(hours=25))        # pelo menos um por dia
    # alteração no mesmo segundo do backup não se perde
    ok(api.paciente_salvar({"nome": "Outro"}))
    b.set("ultimo_backup", b.get("ultima_alteracao"))
    assert b.alterado_desde_backup()
    # status da nuvem (simulado)
    orig = api_mod.nuvem.estado_arquivo
    try:
        api_mod.nuvem.estado_arquivo = lambda p: "pendente"
        st = ok(api.backup_status())
        assert st["nivel"] == "enviando" and st["nuvem"] == "pendente"
        api_mod.nuvem.estado_arquivo = lambda p: "na_nuvem"
        st = ok(api.backup_status())
        assert st["nivel"] == "ok" and st["confirmado_em"] and "confirmado" in st["mensagem"]
        api_mod.nuvem.estado_arquivo = lambda p: "nao_verificavel"
        assert ok(api.backup_status())["nivel"] == "ok"
    finally:
        api_mod.nuvem.estado_arquivo = orig
    api.ao_fechar()


def test_v0211_valores_por_convenio():
    paths.garantir_pastas()
    api = nova_api()
    configurar(api, tempfile.mkdtemp())
    dd = ok(api.atendimento_dados())
    mods = {m["nome"]: m["id"] for m in dd["modalidades"]}
    convs = ok(api.config_obter())["listas"]["convenio"]
    part = convs[0]
    assert part["nome"] == "Particular" and part["fixo"] == 1
    # Particular: não exclui, não oculta, não renomeia, não sai do topo
    assert not api.convenio_excluir(part["id"])["ok"]
    assert not api.lista_alternar(part["id"])["ok"]
    assert not api.lista_salvar("convenio", "Outro nome", None, part["id"])["ok"]
    ok(api.convenio_salvar("Qualquer", {mods["Presencial"]: 40000, mods["Online"]: 30000}, part["id"]))
    assert ok(api.config_obter())["listas"]["convenio"][0]["nome"] == "Particular"
    unimed = ok(api.convenio_salvar("Unimed", {mods["Presencial"]: 25000}))
    ok(api.lista_mover(unimed, -1))
    convs = ok(api.config_obter())["listas"]["convenio"]
    assert convs[0]["nome"] == "Particular"
    assert next(c for c in convs if c["nome"] == "Unimed")["precos"] == {"Presencial": 25000}
    # paciente sem convênio -> Particular com valor do Particular
    p1 = ok(api.paciente_salvar({"nome": "Sem Convenio"}))
    s1 = ok(api.atendimento_dados(p1))["sugestao"]
    assert s1["convenio"] == "Particular" and s1["valor"] == 40000
    # paciente Unimed -> valor da Unimed
    p2 = ok(api.paciente_salvar({"nome": "Com Unimed", "convenio": "Unimed"}))
    s2 = ok(api.atendimento_dados(p2))["sugestao"]
    assert s2["convenio"] == "Unimed" and s2["valor"] == 25000
    # remover valor e excluir convênio: paciente volta para Particular
    ok(api.convenio_salvar("Unimed", {mods["Presencial"]: None}, unimed))
    assert ok(api.atendimento_dados(p2))["sugestao"]["valor"] is None
    assert ok(api.convenio_pacientes("Unimed")) == 1
    ok(api.convenio_excluir(unimed))
    assert ok(api.paciente_obter(p2))["convenio"] == "Particular"
    api.ao_fechar()


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
