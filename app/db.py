"""Banco de dados SQLite (um arquivo só, ao lado do programa).

Etapa 1: configurações, pacientes, taxas da maquininha e ISS.
Próximas etapas acrescentam tabelas pela função _migrar() — o banco da
médica é atualizado sozinho ao abrir uma versão nova.

Dinheiro será guardado em centavos (inteiros); percentuais como fração
(0.0315 = 3,15%).
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date, datetime, timedelta

SCHEMA_VERSAO = 5
PARTICULAR = "Particular"

FORMAS_PAGAMENTO = ["Dinheiro", "PIX", "Débito", "Crédito 1x", "Crédito 2x",
                    "Link Débito", "Link Crédito 1x", "Link Crédito 2x"]
# Taxas iniciais vindas da planilha (tabela mais recente, de 01/08/2025)
TAXAS_INICIAIS = [0, 0, 0.0138, 0.0315, 0.0563, 0.0089, 0.0314, 0.0562]
VIGENCIA_INICIAL = "2000-01-01"
ISS_INICIAL = 0.0201
INTERVALO_PADRAO = 90


def agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hoje() -> date:
    return date.today()


def so_digitos(s: str | None) -> str:
    return re.sub(r"\D", "", s or "")


def cpf_valido(cpf: str) -> bool:
    d = so_digitos(cpf)
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        dv = (soma * 10) % 11 % 10
        if dv != int(d[n]):
            return False
    return True


def idade(nascimento: str | None, ref: date | None = None) -> int | None:
    if not nascimento:
        return None
    n = date.fromisoformat(nascimento)
    r = ref or hoje()
    return r.year - n.year - ((r.month, r.day) < (n.month, n.day))


def _proximo_aniversario(nascimento: str, ref: date) -> date:
    n = date.fromisoformat(nascimento)
    for ano in (ref.year, ref.year + 1):
        try:
            d = date(ano, n.month, n.day)
        except ValueError:  # 29/02 em ano não bissexto
            d = date(ano, 3, 1)
        if d >= ref:
            return d
    return d


class Banco:
    def __init__(self, caminho: str):
        self.caminho = caminho
        self.con = sqlite3.connect(caminho, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.execute("PRAGMA journal_mode = WAL")
        self._migrar()

    def fechar(self) -> None:
        try:
            self.con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            self.con.close()

    # ------------------------------------------------------------ estrutura
    def _migrar(self) -> None:
        v = self.con.execute("PRAGMA user_version").fetchone()[0]
        if v > SCHEMA_VERSAO:
            raise RuntimeError("Os dados foram criados por uma versão mais nova do programa. "
                               "Use a versão mais recente.")
        if v < 1:
            self._criar_v1()
        if v < 2:
            self._migrar_v2()
        if v < 3:
            self._migrar_v3()
        if v < 4:
            self._migrar_v4()
        if v < 5:
            self._migrar_v5()
        # if v < 5: self._migrar_v5()   ← próximas etapas
        self.con.execute(f"PRAGMA user_version = {SCHEMA_VERSAO}")
        self.con.commit()

    def _criar_v1(self) -> None:
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS config (chave TEXT PRIMARY KEY, valor TEXT);
        CREATE TABLE IF NOT EXISTS formas_pagamento (
            id INTEGER PRIMARY KEY, nome TEXT NOT NULL UNIQUE,
            ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS taxas (
            id INTEGER PRIMARY KEY, vigencia TEXT NOT NULL, forma TEXT NOT NULL,
            percentual REAL NOT NULL, UNIQUE(vigencia, forma));
        CREATE TABLE IF NOT EXISTS aliquotas_iss (
            id INTEGER PRIMARY KEY, vigencia TEXT NOT NULL UNIQUE, aliquota REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS pacientes (
            id INTEGER PRIMARY KEY,
            nome TEXT NOT NULL,
            telefone TEXT, nascimento TEXT, cpf TEXT, email TEXT, obs TEXT,
            medicacao_continua INTEGER NOT NULL DEFAULT 0,
            intervalo_dias INTEGER,
            arquivado INTEGER NOT NULL DEFAULT 0,
            excluido_em TEXT,
            criado_em TEXT NOT NULL, atualizado_em TEXT);
        CREATE INDEX IF NOT EXISTS ix_pac_nome ON pacientes(nome);
        """)
        for i, f in enumerate(FORMAS_PAGAMENTO):
            self.con.execute("INSERT OR IGNORE INTO formas_pagamento(nome,ordem) VALUES(?,?)", (f, i))
        for f, p in zip(FORMAS_PAGAMENTO, TAXAS_INICIAIS):
            self.con.execute("INSERT OR IGNORE INTO taxas(vigencia,forma,percentual) VALUES(?,?,?)",
                             (VIGENCIA_INICIAL, f, p))
        self.con.execute("INSERT OR IGNORE INTO aliquotas_iss(vigencia,aliquota) VALUES(?,?)",
                         (VIGENCIA_INICIAL, ISS_INICIAL))

    def _migrar_v2(self) -> None:
        """Etapa 2: tipos de consulta, convênios, atendimentos e pagamentos."""
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS listas (
            id INTEGER PRIMARY KEY, tipo TEXT NOT NULL, nome TEXT NOT NULL,
            valor_padrao INTEGER, ordem INTEGER NOT NULL DEFAULT 0,
            ativo INTEGER NOT NULL DEFAULT 1, UNIQUE(tipo, nome));
        CREATE TABLE IF NOT EXISTS atendimentos (
            id INTEGER PRIMARY KEY,
            paciente_id INTEGER NOT NULL REFERENCES pacientes(id),
            data TEXT NOT NULL, modalidade TEXT, convenio TEXT,
            valor INTEGER NOT NULL DEFAULT 0,
            nf INTEGER NOT NULL DEFAULT 0, aliq_iss REAL NOT NULL DEFAULT 0,
            valor_iss INTEGER NOT NULL DEFAULT 0,
            obs TEXT, criado_em TEXT NOT NULL, atualizado_em TEXT, excluido_em TEXT);
        CREATE INDEX IF NOT EXISTS ix_at_data ON atendimentos(data);
        CREATE INDEX IF NOT EXISTS ix_at_pac ON atendimentos(paciente_id);
        CREATE TABLE IF NOT EXISTS pagamentos (
            id INTEGER PRIMARY KEY,
            atendimento_id INTEGER NOT NULL REFERENCES atendimentos(id) ON DELETE CASCADE,
            data TEXT NOT NULL, forma TEXT NOT NULL, valor INTEGER NOT NULL,
            pct_taxa REAL NOT NULL, valor_taxa INTEGER NOT NULL, criado_em TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_pg_at ON pagamentos(atendimento_id);
        """)
        for i, n in enumerate(["Presencial", "Online"]):
            self.con.execute("INSERT OR IGNORE INTO listas(tipo,nome,ordem) VALUES('modalidade',?,?)", (n, i))
        for i, n in enumerate(["Particular", "PAX"]):
            self.con.execute("INSERT OR IGNORE INTO listas(tipo,nome,ordem) VALUES('convenio',?,?)", (n, i))

    def _migrar_v5(self) -> None:
        """Particular fixo + tabela de valores por convênio e tipo de consulta."""
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(listas)")}
        if "fixo" not in cols:
            self.con.execute("ALTER TABLE listas ADD COLUMN fixo INTEGER NOT NULL DEFAULT 0")
        self.con.execute("""CREATE TABLE IF NOT EXISTS precos (
            convenio_id INTEGER NOT NULL, modalidade_id INTEGER NOT NULL, valor INTEGER NOT NULL,
            PRIMARY KEY (convenio_id, modalidade_id))""")
        self.con.execute("INSERT OR IGNORE INTO listas(tipo,nome,ordem) VALUES('convenio',?,-1)", (PARTICULAR,))
        self.con.execute("UPDATE listas SET fixo=1, ativo=1 WHERE tipo='convenio' AND nome=?", (PARTICULAR,))
        pid = self.con.execute("SELECT id FROM listas WHERE tipo='convenio' AND nome=?", (PARTICULAR,)).fetchone()[0]
        # o valor sugerido que existia por tipo de consulta passa a ser o valor do Particular
        self.con.execute("""INSERT OR IGNORE INTO precos(convenio_id, modalidade_id, valor)
            SELECT ?, id, valor_padrao FROM listas WHERE tipo='modalidade' AND valor_padrao IS NOT NULL""", (pid,))
        ids = [r[0] for r in self.con.execute(
            "SELECT id FROM listas WHERE tipo='convenio' ORDER BY fixo DESC, ordem, nome")]
        for ordem, iid in enumerate(ids):
            self.con.execute("UPDATE listas SET ordem=? WHERE id=?", (ordem, iid))

    def _migrar_v3(self) -> None:
        """Vencimento dos valores a receber e NF emitida só no recebimento."""
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(atendimentos)")}
        if "vencimento" not in cols:
            self.con.execute("ALTER TABLE atendimentos ADD COLUMN vencimento TEXT")
        if "nf_no_recebimento" not in cols:
            self.con.execute("ALTER TABLE atendimentos ADD COLUMN nf_no_recebimento INTEGER NOT NULL DEFAULT 0")
        if "nf_data" not in cols:
            self.con.execute("ALTER TABLE atendimentos ADD COLUMN nf_data TEXT")
        # atendimentos antigos: NF considerada emitida na data do atendimento;
        # o que estava em aberto ganha vencimento = data do atendimento
        self.con.execute("UPDATE atendimentos SET nf_data=data WHERE nf=1 AND nf_data IS NULL")
        self.con.execute("UPDATE atendimentos SET vencimento=data WHERE vencimento IS NULL")
        self.con.execute("CREATE INDEX IF NOT EXISTS ix_at_venc ON atendimentos(vencimento)")

    def _migrar_v4(self) -> None:
        """Endereço, convênio e número da carteirinha no cadastro do paciente."""
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(pacientes)")}
        for c in self.CAMPOS_ENDERECO + ("convenio", "carteirinha"):
            if c not in cols:
                self.con.execute(f"ALTER TABLE pacientes ADD COLUMN {c} TEXT")

    # --------------------------------------------------------------- config
    def get(self, chave: str, padrao: str = "") -> str:
        r = self.con.execute("SELECT valor FROM config WHERE chave=?", (chave,)).fetchone()
        return r[0] if r and r[0] is not None else padrao

    def set(self, chave: str, valor) -> None:
        self.con.execute("INSERT INTO config(chave,valor) VALUES(?,?) ON CONFLICT(chave) "
                         "DO UPDATE SET valor=excluded.valor", (chave, None if valor is None else str(valor)))
        self.con.commit()

    def marcar_alteracao(self) -> None:
        """Registra que os dados mudaram (o backup automático usa isso)."""
        self.con.execute("INSERT INTO config(chave,valor) VALUES('seq_alteracao','1') ON CONFLICT(chave) "
                         "DO UPDATE SET valor=CAST(valor AS INTEGER)+1")
        self.set("ultima_alteracao", agora())

    def alterado_desde_backup(self) -> bool:
        return int(self.get("seq_alteracao", "0") or 0) > int(self.get("seq_backup", "0") or 0)

    # ---------------------------------------------------- taxas maquininha
    def formas(self) -> list[str]:
        return [r[0] for r in self.con.execute(
            "SELECT nome FROM formas_pagamento WHERE ativo=1 ORDER BY ordem")]

    def taxa_vigente(self, forma: str, data: str) -> float:
        r = self.con.execute("SELECT percentual FROM taxas WHERE forma=? AND vigencia<=? "
                             "ORDER BY vigencia DESC LIMIT 1", (forma, data)).fetchone()
        return r[0] if r else 0.0

    def taxas_atuais(self) -> dict:
        d = hoje().isoformat()
        vig = self.con.execute("SELECT MAX(vigencia) FROM taxas WHERE vigencia<=?", (d,)).fetchone()[0]
        return {"vigencia": vig, "taxas": [{"forma": f, "percentual": self.taxa_vigente(f, d)}
                                           for f in self.formas()]}

    def historico_taxas(self) -> list[dict]:
        vigs = [r[0] for r in self.con.execute(
            "SELECT DISTINCT vigencia FROM taxas ORDER BY vigencia DESC")]
        hist = []
        for v in vigs:
            tx = {r["forma"]: r["percentual"] for r in self.con.execute(
                "SELECT forma, percentual FROM taxas WHERE vigencia=?", (v,))}
            hist.append({"vigencia": v, "taxas": [{"forma": f, "percentual": tx.get(f, 0)}
                                                  for f in self.formas()]})
        return hist

    def salvar_taxas(self, vigencia: str, taxas: dict[str, float]) -> None:
        for forma, p in taxas.items():
            if not 0 <= p < 1:
                raise ValueError(f"Taxa inválida para {forma}.")
            self.con.execute("INSERT INTO taxas(vigencia,forma,percentual) VALUES(?,?,?) "
                             "ON CONFLICT(vigencia,forma) DO UPDATE SET percentual=excluded.percentual",
                             (vigencia, forma, p))
        self.con.commit()
        self.marcar_alteracao()

    def excluir_taxas(self, vigencia: str) -> None:
        n = self.con.execute("SELECT COUNT(DISTINCT vigencia) FROM taxas").fetchone()[0]
        if n <= 1:
            raise ValueError("É preciso manter pelo menos uma tabela de taxas.")
        self.con.execute("DELETE FROM taxas WHERE vigencia=?", (vigencia,))
        self.con.commit()

    # ------------------------------------------------------------------ ISS
    def iss_vigente(self, data: str | None = None) -> float:
        r = self.con.execute("SELECT aliquota FROM aliquotas_iss WHERE vigencia<=? "
                             "ORDER BY vigencia DESC LIMIT 1", (data or hoje().isoformat(),)).fetchone()
        return r[0] if r else 0.0

    def historico_iss(self) -> list[dict]:
        return [dict(r) for r in self.con.execute(
            "SELECT vigencia, aliquota FROM aliquotas_iss ORDER BY vigencia DESC")]

    def excluir_iss(self, vigencia: str) -> None:
        if self.con.execute("SELECT COUNT(*) FROM aliquotas_iss").fetchone()[0] <= 1:
            raise ValueError("É preciso manter pelo menos uma alíquota.")
        self.con.execute("DELETE FROM aliquotas_iss WHERE vigencia=?", (vigencia,))
        self.con.commit()

    def salvar_iss(self, aliquota: float, vigencia: str) -> None:
        if not 0 <= aliquota < 0.2:
            raise ValueError("Alíquota de ISS inválida.")
        self.con.execute("INSERT INTO aliquotas_iss(vigencia,aliquota) VALUES(?,?) "
                         "ON CONFLICT(vigencia) DO UPDATE SET aliquota=excluded.aliquota",
                         (vigencia, aliquota))
        self.con.commit()
        self.marcar_alteracao()

    # ------------------------------------------------------------ pacientes
    CAMPOS_ENDERECO = ("cep", "logradouro", "numero", "complemento", "bairro", "cidade", "uf")
    CAMPOS_PAC = ("nome", "telefone", "nascimento", "cpf", "email", "obs",
                  "medicacao_continua", "intervalo_dias", "convenio", "carteirinha") + CAMPOS_ENDERECO

    def _paciente_dict(self, r: sqlite3.Row) -> dict:
        p = dict(r)
        p["idade"] = idade(p["nascimento"])
        p["intervalo_efetivo"] = p["intervalo_dias"] or INTERVALO_PADRAO
        return p

    def validar_paciente(self, d: dict) -> dict:
        nome = " ".join((d.get("nome") or "").split())
        if len(nome) < 2:
            raise ValueError("Informe o nome do paciente.")
        tel = so_digitos(d.get("telefone"))
        if tel and len(tel) not in (10, 11):
            raise ValueError("Telefone deve ter DDD + número (10 ou 11 dígitos).")
        cpf = so_digitos(d.get("cpf"))
        if cpf and not cpf_valido(cpf):
            raise ValueError("CPF inválido. Confira os números.")
        nasc = d.get("nascimento") or None
        if nasc:
            try:
                n = date.fromisoformat(nasc)
            except ValueError:
                raise ValueError("Data de nascimento inválida.")
            if n > hoje() or n.year < 1900:
                raise ValueError("Data de nascimento inválida.")
        email = (d.get("email") or "").strip()
        if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            raise ValueError("E-mail inválido.")
        med = bool(d.get("medicacao_continua"))
        intervalo = d.get("intervalo_dias")
        intervalo = int(intervalo) if med and intervalo not in (None, "") else None
        if intervalo is not None and not 1 <= intervalo <= 730:
            raise ValueError("Intervalo de entrega deve ficar entre 1 e 730 dias.")
        if intervalo == INTERVALO_PADRAO:
            intervalo = None
        cep = so_digitos(d.get("cep"))
        if cep and len(cep) != 8:
            raise ValueError("CEP deve ter 8 números.")
        uf = (d.get("uf") or "").strip().upper()
        if uf and not re.fullmatch(r"[A-Z]{2}", uf):
            raise ValueError("UF deve ter 2 letras (ex.: MT).")
        txt = lambda k, n=120: " ".join((d.get(k) or "").split())[:n] or None  # noqa: E731
        return {"nome": nome, "telefone": tel, "nascimento": nasc, "cpf": cpf, "email": email,
                "obs": (d.get("obs") or "").strip(), "medicacao_continua": int(med),
                "intervalo_dias": intervalo, "convenio": txt("convenio", 60),
                "carteirinha": txt("carteirinha", 40), "cep": cep or None,
                "logradouro": txt("logradouro"), "numero": txt("numero", 20),
                "complemento": txt("complemento", 60), "bairro": txt("bairro", 60),
                "cidade": txt("cidade", 60), "uf": uf or None}

    def duplicados(self, nome: str, cpf: str, ignorar_id: int | None) -> list[dict]:
        sql ="SELECT id, nome FROM pacientes WHERE excluido_em IS NULL AND id<>? AND (nome=? COLLATE NOCASE"
        args = [ignorar_id or 0, nome]
        if cpf:
            sql += " OR cpf=?"
            args.append(cpf)
        return [dict(r) for r in self.con.execute(sql + ")", args)]

    def salvar_paciente(self, dados: dict, pid: int | None = None) -> int:
        d = self.validar_paciente(dados)
        dup = self.duplicados(d["nome"], d["cpf"], pid)
        if dup and not dados.get("confirmar_duplicado"):
            raise DuplicadoErro(dup)
        if pid:
            sets = ", ".join(f"{c}=?" for c in self.CAMPOS_PAC)
            self.con.execute(f"UPDATE pacientes SET {sets}, atualizado_em=? WHERE id=?",
                             [d[c] for c in self.CAMPOS_PAC] + [agora(), pid])
        else:
            cols = ", ".join(self.CAMPOS_PAC)
            cur = self.con.execute(
                f"INSERT INTO pacientes({cols}, criado_em) VALUES({','.join('?' * len(self.CAMPOS_PAC))},?)",
                [d[c] for c in self.CAMPOS_PAC] + [agora()])
            pid = cur.lastrowid
        self.con.commit()
        self.marcar_alteracao()
        return pid

    def paciente(self, pid: int) -> dict | None:
        r = self.con.execute("SELECT * FROM pacientes WHERE id=? AND excluido_em IS NULL",
                             (pid,)).fetchone()
        return self._paciente_dict(r) if r else None

    def buscar_pacientes(self, texto: str = "", filtro: str = "ativos", limite: int = 500) -> list[dict]:
        sql = "SELECT * FROM pacientes WHERE excluido_em IS NULL"
        args: list = []
        if filtro == "arquivados":
            sql += " AND arquivado=1"
        else:
            sql += " AND arquivado=0"
            if filtro == "medicacao":
                sql += " AND medicacao_continua=1"
        texto = (texto or "").strip()
        if texto:
            dig = so_digitos(texto)
            partes = ["nome LIKE ?"]
            args.append(f"%{texto}%")
            if len(dig) >= 3:
                partes += ["telefone LIKE ?", "cpf LIKE ?"]
                args += [f"%{dig}%", f"%{dig}%"]
            partes.append("carteirinha LIKE ?")
            args.append(f"%{texto}%")
            sql += " AND (" + " OR ".join(partes) + ")"
        sql += " ORDER BY nome COLLATE NOCASE LIMIT ?"
        args.append(limite)
        linhas = [self._paciente_dict(r) for r in self.con.execute(sql, args)]
        if texto:  # quem começa com o texto vem primeiro
            t = texto.casefold()
            linhas.sort(key=lambda p: (not p["nome"].casefold().startswith(t), p["nome"].casefold()))
        return linhas

    def contar_pacientes(self) -> dict:
        r = self.con.execute(
            "SELECT SUM(arquivado=0), SUM(arquivado=0 AND medicacao_continua=1), SUM(arquivado=1) "
            "FROM pacientes WHERE excluido_em IS NULL").fetchone()
        return {"ativos": r[0] or 0, "medicacao": r[1] or 0, "arquivados": r[2] or 0}

    def arquivar_paciente(self, pid: int, arquivar: bool = True) -> None:
        self.con.execute("UPDATE pacientes SET arquivado=?, atualizado_em=? WHERE id=?",
                         (int(arquivar), agora(), pid))
        self.con.commit()
        self.marcar_alteracao()

    def excluir_paciente(self, pid: int) -> None:
        """Exclusão reversível (pode ser desfeita)."""
        self.con.execute("UPDATE pacientes SET excluido_em=? WHERE id=?", (agora(), pid))
        self.con.commit()
        self.marcar_alteracao()

    def desfazer_exclusao(self, pid: int) -> None:
        self.con.execute("UPDATE pacientes SET excluido_em=NULL WHERE id=?", (pid,))
        self.con.commit()
        self.marcar_alteracao()

    def recentes(self, n: int = 6) -> list[dict]:
        return [self._paciente_dict(r) for r in self.con.execute(
            "SELECT * FROM pacientes WHERE excluido_em IS NULL AND arquivado=0 "
            "ORDER BY COALESCE(atualizado_em, criado_em) DESC LIMIT ?", (n,))]

    def aniversariantes(self, dias: int = 7, ref: date | None = None) -> list[dict]:
        ref = ref or hoje()
        lista = []
        for r in self.con.execute("SELECT * FROM pacientes WHERE excluido_em IS NULL AND "
                                  "arquivado=0 AND nascimento IS NOT NULL"):
            prox = _proximo_aniversario(r["nascimento"], ref)
            falta = (prox - ref).days
            if falta < dias:
                p = self._paciente_dict(r)
                p["aniversario"] = prox.isoformat()
                p["dias_para_aniversario"] = falta
                p["fara_anos"] = prox.year - date.fromisoformat(r["nascimento"]).year
                lista.append(p)
        return sorted(lista, key=lambda p: (p["dias_para_aniversario"], p["nome"]))

    # ------------------------------------------------------- listas (v2)
    TIPOS_LISTA = ("modalidade", "convenio")

    def listas(self, tipo: str, so_ativos: bool = True) -> list[dict]:
        sql = "SELECT * FROM listas WHERE tipo=?" + (" AND ativo=1" if so_ativos else "")
        itens = [dict(r) for r in self.con.execute(sql + " ORDER BY fixo DESC, ordem, nome", (tipo,))]
        if tipo == "convenio":
            precos: dict[int, dict] = {}
            for r in self.con.execute("SELECT p.convenio_id, m.nome, p.valor FROM precos p "
                                      "JOIN listas m ON m.id = p.modalidade_id"):
                precos.setdefault(r[0], {})[r[1]] = r[2]
            for c in itens:
                c["precos"] = precos.get(c["id"], {})
        return itens

    def _item(self, item_id: int) -> sqlite3.Row:
        r = self.con.execute("SELECT * FROM listas WHERE id=?", (item_id,)).fetchone()
        if not r:
            raise ValueError("Item não encontrado.")
        return r

    def preco(self, convenio: str | None, modalidade: str | None) -> int | None:
        """Valor configurado para o par convênio × tipo de consulta (None se não houver)."""
        if not modalidade:
            return None
        r = self.con.execute(
            "SELECT p.valor FROM precos p JOIN listas c ON c.id=p.convenio_id AND c.tipo='convenio' "
            "JOIN listas m ON m.id=p.modalidade_id AND m.tipo='modalidade' WHERE c.nome=? AND m.nome=?",
            (convenio or PARTICULAR, modalidade)).fetchone()
        return r[0] if r else None

    def salvar_convenio(self, nome: str, precos: dict, item_id: int | None = None) -> int:
        """Cria/edita um convênio com os valores de cada tipo de consulta.
        precos: {id_do_tipo: valor em centavos | None (sem valor)}."""
        if item_id and self._item(item_id)["fixo"]:
            nome = PARTICULAR  # o Particular não pode ser renomeado
        validos = {r[0] for r in self.con.execute("SELECT id FROM listas WHERE tipo='modalidade'")}
        limpos = {}
        for mid, v in (precos or {}).items():
            mid = int(mid)
            if mid not in validos:
                continue
            if v in (None, "", 0):
                limpos[mid] = None
                continue
            v = int(v)
            if v < 0:
                raise ValueError("Valor inválido.")
            limpos[mid] = v
        cid = self.salvar_item_lista("convenio", nome, None, item_id, _commit=False)
        for mid, v in limpos.items():
            if v is None:
                self.con.execute("DELETE FROM precos WHERE convenio_id=? AND modalidade_id=?", (cid, mid))
            else:
                self.con.execute("INSERT INTO precos(convenio_id, modalidade_id, valor) VALUES(?,?,?) "
                                 "ON CONFLICT(convenio_id, modalidade_id) DO UPDATE SET valor=excluded.valor",
                                 (cid, mid, v))
        self.con.commit()
        self.marcar_alteracao()
        return cid

    def excluir_convenio(self, item_id: int) -> None:
        r = self._item(item_id)
        if r["tipo"] != "convenio":
            raise ValueError("Item inválido.")
        if r["fixo"]:
            raise ValueError("O Particular não pode ser excluído.")
        self.con.execute("DELETE FROM precos WHERE convenio_id=?", (item_id,))
        self.con.execute("DELETE FROM listas WHERE id=?", (item_id,))
        # pacientes com esse convênio passam a Particular; atendimentos antigos mantêm o nome
        self.con.execute("UPDATE pacientes SET convenio=? WHERE convenio=?", (PARTICULAR, r["nome"]))
        self.con.commit()
        self.marcar_alteracao()

    def pacientes_com_convenio(self, nome: str) -> int:
        return self.con.execute("SELECT COUNT(*) FROM pacientes WHERE convenio=? AND excluido_em IS NULL",
                                (nome,)).fetchone()[0]

    def salvar_item_lista(self, tipo: str, nome: str, valor_padrao: int | None = None,
                          item_id: int | None = None, _commit: bool = True) -> int:
        if tipo not in self.TIPOS_LISTA:
            raise ValueError("Lista inválida.")
        nome = " ".join((nome or "").split())
        if not nome:
            raise ValueError("Informe o nome.")
        if valor_padrao is not None and valor_padrao < 0:
            raise ValueError("Valor inválido.")
        if item_id and self._item(item_id)["fixo"] and nome != self._item(item_id)["nome"]:
            raise ValueError("O Particular não pode ser renomeado.")
        try:
            if item_id:
                antigo = self.con.execute("SELECT nome FROM listas WHERE id=?", (item_id,)).fetchone()
                self.con.execute("UPDATE listas SET nome=?, valor_padrao=? WHERE id=?",
                                 (nome, valor_padrao, item_id))
                if antigo and antigo[0] != nome:  # mantém histórico coerente
                    self.con.execute(f"UPDATE atendimentos SET {tipo}=? WHERE {tipo}=?", (nome, antigo[0]))
                    if tipo == "convenio":
                        self.con.execute("UPDATE pacientes SET convenio=? WHERE convenio=?", (nome, antigo[0]))
            else:
                ordem = self.con.execute("SELECT COALESCE(MAX(ordem),-1)+1 FROM listas WHERE tipo=?",
                                         (tipo,)).fetchone()[0]
                item_id = self.con.execute(
                    "INSERT INTO listas(tipo,nome,valor_padrao,ordem) VALUES(?,?,?,?)",
                    (tipo, nome, valor_padrao, ordem)).lastrowid
        except sqlite3.IntegrityError:
            raise ValueError(f"“{nome}” já existe.")
        if _commit:
            self.con.commit()
            self.marcar_alteracao()
        return item_id

    def alternar_item_lista(self, item_id: int) -> None:
        if self._item(item_id)["fixo"]:
            raise ValueError("O Particular não pode ser ocultado.")
        self.con.execute("UPDATE listas SET ativo = 1 - ativo WHERE id=?", (item_id,))
        self.con.commit()

    def mover_item_lista(self, item_id: int, delta: int) -> None:
        r = self.con.execute("SELECT tipo FROM listas WHERE id=?", (item_id,)).fetchone()
        itens = self.listas(r["tipo"], so_ativos=False)
        ids = [x["id"] for x in itens]
        i = ids.index(item_id)
        j = i + delta
        if 0 <= j < len(ids) and not itens[i]["fixo"] and not itens[j]["fixo"]:
            ids[i], ids[j] = ids[j], ids[i]
            for ordem, iid in enumerate(ids):
                self.con.execute("UPDATE listas SET ordem=? WHERE id=?", (ordem, iid))
            self.con.commit()

    # ------------------------------------------------ atendimentos (v2)
    def _validar_data(self, d: str, rotulo: str = "Data") -> str:
        try:
            dt = date.fromisoformat(d or "")
        except ValueError:
            raise ValueError(f"{rotulo} inválida.")
        if dt.year < 2000 or dt > hoje() + timedelta(days=366):
            raise ValueError(f"{rotulo} inválida.")
        return dt.isoformat()

    def calcular(self, data: str, valor: int, nf: bool, pagamentos: list[dict]) -> dict:
        """Prévia dos descontos sem gravar nada."""
        aliq = self.iss_vigente(data) if nf else 0.0
        iss = int(round(valor * aliq)) if nf else 0
        taxas = 0
        for p in pagamentos:
            taxas += int(round(int(p["valor"]) * self.taxa_vigente(p["forma"], p.get("data") or data)))
        pago = sum(int(p["valor"]) for p in pagamentos)
        return {"aliq_iss": aliq, "iss": iss, "taxas": taxas, "pago": pago,
                "liquido": pago - taxas - (iss if pago else 0), "falta": max(valor - pago, 0)}

    def _validar_pagamento(self, p: dict, data_padrao: str) -> dict:
        forma = p.get("forma") or ""
        if forma not in self.formas():
            raise ValueError("Escolha a forma de pagamento.")
        valor = int(p.get("valor") or 0)
        if valor <= 0:
            raise ValueError("O valor pago deve ser maior que zero.")
        data = self._validar_data(p.get("data") or data_padrao, "Data do pagamento")
        pct_ = self.taxa_vigente(forma, data)
        return {"data": data, "forma": forma, "valor": valor, "pct_taxa": pct_,
                "valor_taxa": int(round(valor * pct_))}

    def salvar_atendimento(self, d: dict, aid: int | None = None) -> int:
        """nf: NF já emitida (ISS pela alíquota da data da emissão).
        nf_no_recebimento: a NF será emitida quando o valor for recebido.
        vencimento: obrigatório quando sobra valor a receber."""
        pid = int(d.get("paciente_id") or 0)
        if not pid or not self.paciente(pid):
            raise ValueError("Escolha o paciente.")
        data = self._validar_data(d.get("data"))
        valor = int(d.get("valor") or 0)
        if valor < 0:
            raise ValueError("Valor inválido.")
        nf = bool(d.get("nf"))
        nf_receb = bool(d.get("nf_no_recebimento")) and not nf
        antigo = self.atendimento(aid) if aid else None
        if aid and not antigo:
            raise ValueError("Atendimento não encontrado.")
        if nf:
            nf_data = antigo["nf_data"] if antigo and antigo["nf"] and antigo["nf_data"] else data
        else:
            nf_data = None
        aliq = self.iss_vigente(nf_data) if nf else 0.0
        iss = int(round(valor * aliq)) if nf else 0
        if aid:
            pago = antigo["pago"]
            if pago > valor:
                raise ValueError("O valor não pode ser menor do que o que já foi pago. "
                                 "Exclua um pagamento antes.")
            pags = []
        else:
            pags = [self._validar_pagamento(p, data) for p in d.get("pagamentos") or []]
            pago = sum(p["valor"] for p in pags)
            if pago > valor:
                raise ValueError("Os pagamentos somam mais do que o valor do atendimento.")
        vencimento = None
        if valor > pago:
            if not d.get("vencimento"):
                raise ValueError("Informe a data de vencimento do valor a receber.")
            vencimento = self._validar_data(d["vencimento"], "Data de vencimento")
            if vencimento < data:
                raise ValueError("O vencimento não pode ser antes da data do atendimento.")
        campos = (pid, data, d.get("modalidade") or None, d.get("convenio") or None, valor,
                  int(nf), aliq, iss, (d.get("obs") or "").strip(), vencimento, int(nf_receb), nf_data)
        if aid:
            self.con.execute(
                "UPDATE atendimentos SET paciente_id=?, data=?, modalidade=?, convenio=?, valor=?, nf=?,"
                " aliq_iss=?, valor_iss=?, obs=?, vencimento=?, nf_no_recebimento=?, nf_data=?,"
                " atualizado_em=? WHERE id=?", campos + (agora(), aid))
        else:
            aid = self.con.execute(
                "INSERT INTO atendimentos(paciente_id,data,modalidade,convenio,valor,nf,aliq_iss,"
                "valor_iss,obs,vencimento,nf_no_recebimento,nf_data,criado_em)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", campos + (agora(),)).lastrowid
            for p in pags:
                self._inserir_pagamento(aid, p)
        self.con.commit()
        self.marcar_alteracao()
        return aid

    def _inserir_pagamento(self, aid: int, p: dict) -> int:
        return self.con.execute(
            "INSERT INTO pagamentos(atendimento_id,data,forma,valor,pct_taxa,valor_taxa,criado_em)"
            " VALUES(?,?,?,?,?,?,?)", (aid, p["data"], p["forma"], p["valor"], p["pct_taxa"],
                                       p["valor_taxa"], agora())).lastrowid

    def registrar_pagamento(self, aid: int, p: dict) -> int:
        """Baixa (total ou parcial) de um valor a receber.
        p: forma, valor, data, emitir_nf (opcional), novo_vencimento (se sobrar saldo)."""
        a = self.atendimento(aid)
        if not a:
            raise ValueError("Atendimento não encontrado.")
        pg = self._validar_pagamento(p, hoje().isoformat())
        if pg["valor"] > a["falta"]:
            raise ValueError(f"Falta receber só {a['falta'] / 100:.2f}".replace(".", ",") + ".")
        if pg["data"] < a["data"]:
            raise ValueError("A data do recebimento não pode ser antes do atendimento.")
        sobra = a["falta"] - pg["valor"]
        novo_venc = None
        if sobra > 0 and p.get("novo_vencimento"):
            novo_venc = self._validar_data(p["novo_vencimento"], "Novo vencimento")
        pid = self._inserir_pagamento(aid, pg)
        if p.get("emitir_nf") and not a["nf"]:  # NF emitida agora: ISS pela alíquota desta data
            aliq = self.iss_vigente(pg["data"])
            self.con.execute("UPDATE atendimentos SET nf=1, nf_data=?, aliq_iss=?, valor_iss=?,"
                             " atualizado_em=? WHERE id=?",
                             (pg["data"], aliq, int(round(a["valor"] * aliq)), agora(), aid))
        if novo_venc:
            self.con.execute("UPDATE atendimentos SET vencimento=? WHERE id=?", (novo_venc, aid))
        self.con.commit()
        self.marcar_alteracao()
        return pid

    def alterar_vencimento(self, aid: int, vencimento: str) -> None:
        a = self.atendimento(aid)
        if not a or not a["falta"]:
            raise ValueError("Este atendimento não tem valor a receber.")
        v = self._validar_data(vencimento, "Data de vencimento")
        self.con.execute("UPDATE atendimentos SET vencimento=?, atualizado_em=? WHERE id=?", (v, agora(), aid))
        self.con.commit()
        self.marcar_alteracao()

    def excluir_pagamento(self, pag_id: int) -> None:
        self.con.execute("DELETE FROM pagamentos WHERE id=?", (pag_id,))
        self.con.commit()
        self.marcar_alteracao()

    _SQL_AT = """
        SELECT a.*, p.nome AS paciente, p.telefone AS paciente_telefone,
               COALESCE((SELECT SUM(valor) FROM pagamentos g WHERE g.atendimento_id=a.id),0) AS pago,
               COALESCE((SELECT SUM(valor_taxa) FROM pagamentos g WHERE g.atendimento_id=a.id),0) AS taxas,
               (SELECT GROUP_CONCAT(DISTINCT forma) FROM pagamentos g WHERE g.atendimento_id=a.id) AS formas
        FROM atendimentos a JOIN pacientes p ON p.id=a.paciente_id
        WHERE a.excluido_em IS NULL AND p.excluido_em IS NULL"""

    @staticmethod
    def _at_dict(r: sqlite3.Row) -> dict:
        a = dict(r)
        a["falta"] = max(a["valor"] - a["pago"], 0)
        iss = a["valor_iss"] if a["pago"] else 0
        a["liquido"] = a["pago"] - a["taxas"] - iss
        if a["valor"] == 0:
            a["status"] = "sem_cobranca"
        elif a["pago"] >= a["valor"]:
            a["status"] = "pago"
        elif a["pago"] > 0:
            a["status"] = "parcial"
        else:
            a["status"] = "a_receber"
        a["formas"] = (a["formas"] or "").split(",") if a["formas"] else []
        a["nf_pendente"] = bool(a.get("nf_no_recebimento")) and not a["nf"]
        a["dias_vencimento"] = None
        a["vencido"] = False
        if a["falta"] > 0 and a.get("vencimento"):
            dias = (date.fromisoformat(a["vencimento"]) - hoje()).days
            a["dias_vencimento"] = dias        # negativo = vencido há N dias
            a["vencido"] = dias < 0
        return a

    def atendimento(self, aid: int) -> dict | None:
        r = self.con.execute(self._SQL_AT + " AND a.id=?", (aid,)).fetchone()
        if not r:
            return None
        a = self._at_dict(r)
        a["pagamentos"] = [dict(x) for x in self.con.execute(
            "SELECT * FROM pagamentos WHERE atendimento_id=? ORDER BY data, id", (aid,))]
        return a

    def atendimentos(self, ini: str | None = None, fim: str | None = None, status: str = "todos",
                     busca: str = "", paciente_id: int | None = None) -> list[dict]:
        sql, args = self._SQL_AT, []
        if ini:
            sql += " AND a.data>=?"
            args.append(ini)
        if fim:
            sql += " AND a.data<=?"
            args.append(fim)
        if paciente_id:
            sql += " AND a.paciente_id=?"
            args.append(paciente_id)
        if busca:
            sql += " AND (p.nome LIKE ? OR a.modalidade LIKE ? OR a.convenio LIKE ? OR a.obs LIKE ?)"
            args += [f"%{busca.strip()}%"] * 4
        lista = [self._at_dict(r) for r in self.con.execute(sql + " ORDER BY a.data DESC, a.id DESC", args)]
        if status == "a_receber":
            lista = [a for a in lista if a["falta"] > 0]
        return lista

    def resumo(self, lista: list[dict]) -> dict:
        return {"qtd": len(lista), "valor": sum(a["valor"] for a in lista),
                "recebido": sum(a["pago"] for a in lista),
                "taxas": sum(a["taxas"] for a in lista),
                "iss": sum(a["valor_iss"] for a in lista if a["pago"]),
                "liquido": sum(a["liquido"] for a in lista),
                "a_receber": sum(a["falta"] for a in lista)}

    def total_a_receber(self) -> dict:
        lista = self.atendimentos(status="a_receber")
        venc = [a for a in lista if a["vencido"]]
        semana = [a for a in lista if not a["vencido"] and a["dias_vencimento"] is not None
                  and a["dias_vencimento"] <= 7]
        return {"qtd": len(lista), "valor": sum(a["falta"] for a in lista),
                "vencidos_qtd": len(venc), "vencidos_valor": sum(a["falta"] for a in venc),
                "semana_qtd": len(semana), "semana_valor": sum(a["falta"] for a in semana)}

    def contas_a_receber(self, busca: str = "") -> list[dict]:
        lista = self.atendimentos(status="a_receber", busca=busca)
        return sorted(lista, key=lambda a: (a.get("vencimento") or "9999", a["data"]))

    def excluir_atendimento(self, aid: int) -> None:
        self.con.execute("UPDATE atendimentos SET excluido_em=? WHERE id=?", (agora(), aid))
        self.con.commit()
        self.marcar_alteracao()

    def desfazer_exclusao_atendimento(self, aid: int) -> None:
        self.con.execute("UPDATE atendimentos SET excluido_em=NULL WHERE id=?", (aid,))
        self.con.commit()
        self.marcar_alteracao()

    def sugestao_atendimento(self, pid: int | None) -> dict:
        """Pré-preenche o atendimento: convênio do cadastro do paciente (senão o do
        último atendimento, senão Particular), tipo do último atendimento (senão o
        primeiro) e o valor configurado para esse convênio × tipo."""
        mods = self.listas("modalidade")
        nomes_conv = {c["nome"] for c in self.listas("convenio")}
        r = None
        conv = None
        if pid:
            r = self.con.execute("SELECT * FROM atendimentos WHERE paciente_id=? AND excluido_em IS NULL "
                                 "ORDER BY data DESC, id DESC LIMIT 1", (pid,)).fetchone()
            p = self.con.execute("SELECT convenio FROM pacientes WHERE id=?", (pid,)).fetchone()
            conv = p["convenio"] if p and p["convenio"] else None
        if not conv and r and r["convenio"] in nomes_conv:
            conv = r["convenio"]
        conv = conv or PARTICULAR
        mod = (r["modalidade"] if r else None) or (mods[0]["nome"] if mods else None)
        valor = self.preco(conv, mod)
        if valor is None and r and r["convenio"] == conv and r["modalidade"] == mod:
            valor = r["valor"] or None
        forma = None
        if r:
            g = self.con.execute("SELECT forma FROM pagamentos WHERE atendimento_id=? ORDER BY id DESC LIMIT 1",
                                 (r["id"],)).fetchone()
            forma = g[0] if g else None
        return {"modalidade": mod, "convenio": conv, "valor": valor, "forma": forma,
                "nf": bool(r["nf"]) if r else self.get("emite_nf", "1") == "1"}

class DuplicadoErro(Exception):
    def __init__(self, duplicados: list[dict]):
        self.duplicados = duplicados
        nomes = ", ".join(d["nome"] for d in duplicados)
        super().__init__(f"Já existe paciente parecido: {nomes}.")
