"""Ponte entre a interface (HTML/JS) e o Python.

Cada método público é chamado do JavaScript (window.pywebview.api.<metodo>)
e sempre devolve {"ok": True, "dados": ...} ou {"ok": False, "erro": "..."}.
"""
from __future__ import annotations

import functools
import logging
import os
import threading
import webbrowser
from datetime import datetime

from . import atualizacao, backup, nuvem, paths, security
from .db import INTERVALO_PADRAO, VIGENCIA_INICIAL, Banco, DuplicadoErro, agora, hoje, so_digitos
from .version import VERSAO

log = logging.getLogger(__name__)
HORAS_ENTRE_BACKUPS = 24          # pelo menos um backup por dia
ESPERA_APOS_ALTERACAO = 90        # s sem novas alterações antes de fazer o backup
MINIMO_ENTRE_BACKUPS = 5 * 60     # s entre dois backups seguidos
ALERTA_ENVIO_MIN = 30             # min sem o OneDrive confirmar o envio → alerta


def _dt(texto: str) -> datetime | None:
    try:
        return datetime.strptime(texto, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def endpoint(publico: bool = False):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(self, *args):
            with self._trava:
                if not publico and not self._liberado:
                    return {"ok": False, "erro": "Sistema bloqueado.", "tipo": "bloqueado"}
                try:
                    return {"ok": True, "dados": fn(self, *args)}
                except DuplicadoErro as e:
                    return {"ok": False, "erro": str(e), "tipo": "duplicado",
                            "dados": e.duplicados}
                except (ValueError, backup.ErroBackup) as e:
                    return {"ok": False, "erro": str(e)}
                except Exception as e:  # erro inesperado: registra no log
                    log.exception("Erro em %s", fn.__name__)
                    return {"ok": False, "erro": f"Erro inesperado: {e}"}
        wrapper.endpoint = True
        return wrapper
    return deco


class Api:
    def __init__(self, caminho_db: str):
        self._caminho_db = caminho_db
        self._banco = Banco(caminho_db)
        self._trava = threading.RLock()
        self._liberado = False
        self._chave_pendente = ""
        self._janela = None  # definida em main.py
        self._nuvem_registrado = None
        self._atu = {"estado": "parado"}
        self._atu_info = None
        self._atu_verificado = 0.0
        self._atualizado_de = ""
        anterior = self._db.get("versao_programa")
        if anterior and anterior != VERSAO:
            self._atualizado_de = anterior
        self._db.set("versao_programa", VERSAO)
        atualizacao.limpar_sobras()

    def _definir_janela(self, janela) -> None:
        self._janela = janela

    @staticmethod
    def _tratamento(d: dict) -> str:
        """'Dra.', 'Dr.' ou '' (nenhum). Só usa 'Dra.' se o campo não veio."""
        t = d.get("tratamento")
        if t is None:
            return "Dra."
        t = str(t).strip()
        return t if t in ("Dra.", "Dr.", "") else "Dra."

    @staticmethod
    def _modo_dev() -> bool:
        """Modo desenvolvedor: existe o arquivo dados/modo_dev.txt (só no computador de teste)."""
        return os.path.isfile(os.path.join(paths.PASTA_DADOS, "modo_dev.txt"))

    @property
    def _db(self) -> Banco:
        return self._banco

    # ============================================================ acesso
    @endpoint(publico=True)
    def estado(self):
        return {"configurado": self._db.get("configurado") == "1",
                "liberado": self._liberado,
                "medica": self._db.get("medica"),
                "consultorio": self._db.get("consultorio"),
                "bloqueio_minutos": int(self._db.get("bloqueio_minutos", "15") or 0),
                "tratamento": self._db.get("tratamento", "Dra."),
                "pin_tamanho": int(self._db.get("pin_tamanho", "0") or 0),
                "atualizado_de": self._atualizado_de,
                "modo_dev": self._modo_dev(),
                "versao": VERSAO}

    @endpoint(publico=True)
    def desbloquear(self, pin):
        if self._db.get("configurado") != "1":
            raise ValueError("Sistema ainda não configurado.")
        if not security.conferir(str(pin), self._db.get("pin_hash")):
            raise ValueError("PIN incorreto.")
        self._liberado = True
        return True

    @endpoint(publico=True)
    def bloquear(self):
        self._liberado = False
        return True

    # ======================================================== assistente
    def _exigir_nao_configurado(self):
        if self._db.get("configurado") == "1":
            raise ValueError("O sistema já foi configurado.")

    @endpoint(publico=True)
    def assistente_dados(self):
        self._exigir_nao_configurado()
        if not self._chave_pendente:
            self._chave_pendente = backup.nova_chave_recuperacao()
        return {"nuvens": backup.detectar_pastas_nuvem(),
                "subpasta_padrao": backup.SUBPASTA_NUVEM,
                "chave": self._chave_pendente,
                "taxas": self._db.taxas_atuais()["taxas"],
                "iss": self._db.iss_vigente()}

    @endpoint(publico=True)
    def assistente_concluir(self, d):
        self._exigir_nao_configurado()
        medica = " ".join((d.get("medica") or "").split())
        if not medica:
            raise ValueError("Informe seu nome.")
        pin = str(d.get("pin") or "")
        if not security.pin_valido(pin):
            raise ValueError("O PIN deve ter de 4 a 8 números.")
        pasta = (d.get("pasta_nuvem") or "").strip()
        if pasta and not os.path.isdir(pasta):
            raise ValueError("A pasta de backup escolhida não existe.")
        taxas = {f: float(v) / 100 for f, v in (d.get("taxas") or {}).items()}
        self._db.set("medica", medica)
        self._db.set("tratamento", self._tratamento(d))
        self._db.set("consultorio", " ".join((d.get("consultorio") or "").split()))
        self._db.set("pin_hash", security.gerar_hash(pin))
        self._db.set("pin_tamanho", len(pin))
        self._db.set("pasta_nuvem", pasta)
        self._db.set("subpasta_backup", backup.validar_subpasta(d.get("subpasta") or ""))
        self._db.set("chave_dados", backup.nova_chave_dados())
        self._db.set("chave_recuperacao", self._chave_pendente or backup.nova_chave_recuperacao())
        self._db.set("bloqueio_minutos", "15")
        if taxas:
            self._db.salvar_taxas(VIGENCIA_INICIAL, taxas)
        self._db.set("emite_nf", "1" if d.get("emite_nf", True) else "0")
        if d.get("iss") is not None:
            self._db.salvar_iss(float(d["iss"]) / 100, VIGENCIA_INICIAL)
        self._db.set("configurado", "1")
        self._liberado = True
        self._chave_pendente = ""
        self._fazer_backup()
        return True

    @endpoint(publico=True)
    def assistente_restaurar(self, arquivo, chave_recuperacao):
        """Computador novo: restaura o backup e já entra no sistema."""
        self._exigir_nao_configurado()
        self._restaurar(arquivo, chave_recuperacao)
        return self._pos_restauracao()

    # ========================================================= diálogos
    @endpoint(publico=True)
    def escolher_pasta(self):
        if not self._janela:
            return None
        import webview
        tipo = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
        r = self._janela.create_file_dialog(tipo)
        return r[0] if r else None

    @endpoint(publico=True)
    def escolher_backup(self):
        if not self._janela:
            return None
        import webview
        inicial = os.path.join(self._db.get("pasta_nuvem"), self._subpasta())
        if not os.path.isdir(inicial):
            inicial = paths.PASTA_BACKUPS
        tipo = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        r = self._janela.create_file_dialog(tipo, directory=inicial,
                                            file_types=("Backup do consultório (*.cbk)",))
        return r[0] if r else None

    @endpoint(publico=True)
    def precisa_chave(self, arquivo):
        if not arquivo or not os.path.isfile(arquivo):
            raise ValueError("Arquivo não encontrado.")
        return backup.precisa_chave(arquivo, self._db.get("chave_dados"))

    @endpoint()
    def abrir_whatsapp(self, telefone):
        dig = so_digitos(telefone)
        if len(dig) in (10, 11):
            webbrowser.open(f"https://wa.me/55{dig}")
            return True
        raise ValueError("Telefone inválido para WhatsApp.")

    # ============================================================ início
    @endpoint()
    def inicio(self):
        h = datetime.now().hour
        return {"saudacao": "Bom dia" if h < 12 else "Boa tarde" if h < 18 else "Boa noite",
                "tratamento": self._db.get("tratamento", "Dra."),
                "medica": self._db.get("medica").split(" ")[0] if self._db.get("medica") else "",
                "hoje": hoje().isoformat(),
                "contagem": self._db.contar_pacientes(),
                "recentes": self._db.recentes(6),
                "atendimentos_hoje": self._db.atendimentos(hoje().isoformat(), hoje().isoformat()),
                "mes": self._db.resumo(self._db.atendimentos(hoje().replace(day=1).isoformat(),
                                                             hoje().isoformat())),
                "a_receber": self._db.total_a_receber(),
                "aniversariantes": self._db.aniversariantes(7),
                "backup": self._status_backup()}

    # ========================================================= pacientes
    @endpoint()
    def pacientes_buscar(self, texto="", filtro="ativos"):
        return {"lista": self._db.buscar_pacientes(texto, filtro),
                "contagem": self._db.contar_pacientes()}

    @endpoint()
    def paciente_obter(self, pid):
        p = self._db.paciente(int(pid))
        if not p:
            raise ValueError("Paciente não encontrado.")
        ats = self._db.atendimentos(paciente_id=p["id"])
        p["atendimentos"] = ats
        p["resumo"] = self._db.resumo(ats)
        p["ultimo_atendimento"] = ats[0]["data"] if ats else None
        p["linha_do_tempo"] = [{"data": p["criado_em"], "tipo": "cadastro", "titulo": "Cadastro criado"}]
        return p

    @endpoint()
    def convenios_lista(self):
        return [c["nome"] for c in self._db.listas("convenio")]

    @endpoint()
    def paciente_salvar(self, dados, pid=None):
        return self._db.salvar_paciente(dados, int(pid) if pid else None)

    @endpoint()
    def paciente_arquivar(self, pid, arquivar=True):
        self._db.arquivar_paciente(int(pid), bool(arquivar))
        return True

    @endpoint()
    def paciente_excluir(self, pid):
        self._db.excluir_paciente(int(pid))
        return True

    @endpoint()
    def paciente_desfazer_exclusao(self, pid):
        self._db.desfazer_exclusao(int(pid))
        return True

    # ===================================================== configurações
    @endpoint()
    def config_obter(self):
        return {"medica": self._db.get("medica"), "tratamento": self._db.get("tratamento", "Dra."),
                "consultorio": self._db.get("consultorio"),
                "bloqueio_minutos": int(self._db.get("bloqueio_minutos", "15") or 0),
                "pasta_nuvem": self._db.get("pasta_nuvem"),
                "nuvens": backup.detectar_pastas_nuvem(),
                "backup": self._status_backup(),
                "taxas": self._db.taxas_atuais(), "historico_taxas": self._db.historico_taxas(),
                "emite_nf": self._db.get("emite_nf", "1") == "1",
                "iss": self._db.iss_vigente(), "historico_iss": self._db.historico_iss(),
                "intervalo_padrao": INTERVALO_PADRAO,
                "listas": {t: self._db.listas(t, so_ativos=False) for t in self._db.TIPOS_LISTA},
                "versao": VERSAO, "pasta_programa": paths.BASE}

    @endpoint()
    def config_consultorio(self, d):
        medica = " ".join((d.get("medica") or "").split())
        if not medica:
            raise ValueError("Informe seu nome.")
        self._db.set("medica", medica)
        self._db.set("tratamento", self._tratamento(d))
        self._db.set("consultorio", " ".join((d.get("consultorio") or "").split()))
        minutos = int(d.get("bloqueio_minutos") or 0)
        if minutos not in (0, 5, 10, 15, 30, 60):
            raise ValueError("Tempo de bloqueio inválido.")
        self._db.set("bloqueio_minutos", str(minutos))
        return True

    @endpoint()
    def pin_alterar(self, atual, novo):
        if not security.conferir(str(atual), self._db.get("pin_hash")):
            raise ValueError("PIN atual incorreto.")
        if not security.pin_valido(str(novo)):
            raise ValueError("O novo PIN deve ter de 4 a 8 números.")
        self._db.set("pin_hash", security.gerar_hash(str(novo)))
        self._db.set("pin_tamanho", len(str(novo)))
        return True

    @endpoint(publico=True)
    def pin_redefinir(self, chave_recuperacao, novo):
        """Esqueceu o PIN: cria outro usando a chave de recuperação."""
        guardada = self._db.get("chave_recuperacao")
        if not guardada or backup.normalizar_chave(chave_recuperacao) != guardada:
            raise ValueError("Chave de recuperação incorreta.")
        if not security.pin_valido(str(novo)):
            raise ValueError("O novo PIN deve ter de 4 a 8 números.")
        self._db.set("pin_hash", security.gerar_hash(str(novo)))
        self._db.set("pin_tamanho", len(str(novo)))
        self._liberado = True
        return True

    @endpoint()
    def chave_ver(self, pin):
        if not security.conferir(str(pin), self._db.get("pin_hash")):
            raise ValueError("PIN incorreto.")
        return self._db.get("chave_recuperacao")

    @endpoint()
    def taxas_salvar(self, vigencia, taxas):
        if not vigencia:
            raise ValueError("Informe a partir de quando as taxas valem.")
        self._db.salvar_taxas(vigencia, {f: float(v) / 100 for f, v in taxas.items()})
        return True

    @endpoint()
    def taxas_excluir(self, vigencia):
        self._db.excluir_taxas(vigencia)
        return True

    @endpoint()
    def nf_salvar(self, emite_nf, iss, vigencia):
        self._db.set("emite_nf", "1" if emite_nf else "0")
        if iss is not None:
            atual = self._db.iss_vigente(vigencia)
            if abs(atual - float(iss) / 100) > 1e-9:
                self._db.salvar_iss(float(iss) / 100, vigencia or hoje().isoformat())
        return True

    @endpoint()
    def iss_excluir(self, vigencia):
        self._db.excluir_iss(vigencia)
        return True

    @endpoint()
    def iss_adicionar(self, aliquota_pct, vigencia):
        if not vigencia:
            raise ValueError("Informe a partir de quando vale.")
        self._db.salvar_iss(float(aliquota_pct) / 100, vigencia)
        return True

    # ------------------------------------------- tipos de consulta / convênios
    @endpoint()
    def lista_salvar(self, tipo, nome, valor_padrao=None, item_id=None):
        return self._db.salvar_item_lista(tipo, nome, int(valor_padrao) if valor_padrao not in (None, "") else None,
                                          int(item_id) if item_id else None)

    @endpoint()
    def convenio_salvar(self, nome, precos, item_id=None):
        return self._db.salvar_convenio(nome, precos or {}, int(item_id) if item_id else None)

    @endpoint()
    def convenio_excluir(self, item_id):
        self._db.excluir_convenio(int(item_id))
        return True

    @endpoint()
    def convenio_pacientes(self, nome):
        return self._db.pacientes_com_convenio(nome)

    @endpoint()
    def lista_alternar(self, item_id):
        self._db.alternar_item_lista(int(item_id))
        return True

    @endpoint()
    def lista_mover(self, item_id, delta):
        self._db.mover_item_lista(int(item_id), int(delta))
        return True

    # ======================================================= atendimentos
    @endpoint()
    def atendimento_dados(self, paciente_id=None):
        return {"modalidades": self._db.listas("modalidade"), "convenios": self._db.listas("convenio"),
                "formas": self._db.formas(), "emite_nf": self._db.get("emite_nf", "1") == "1",
                "hoje": hoje().isoformat(),
                "sugestao": self._db.sugestao_atendimento(int(paciente_id) if paciente_id else None),
                "paciente": self._db.paciente(int(paciente_id)) if paciente_id else None}

    @endpoint()
    def atendimento_calcular(self, data, valor, nf, pagamentos):
        return self._db.calcular(data or hoje().isoformat(), int(valor or 0), bool(nf), pagamentos or [])

    @endpoint()
    def atendimento_salvar(self, dados, aid=None):
        return self._db.salvar_atendimento(dados, int(aid) if aid else None)

    @endpoint()
    def atendimento_obter(self, aid):
        a = self._db.atendimento(int(aid))
        if not a:
            raise ValueError("Atendimento não encontrado.")
        return a

    @endpoint()
    def atendimento_excluir(self, aid):
        self._db.excluir_atendimento(int(aid))
        return True

    @endpoint()
    def atendimento_desfazer_exclusao(self, aid):
        self._db.desfazer_exclusao_atendimento(int(aid))
        return True

    @endpoint()
    def pagamento_registrar(self, aid, pagamento):
        return self._db.registrar_pagamento(int(aid), pagamento)

    @endpoint()
    def vencimento_alterar(self, aid, vencimento):
        self._db.alterar_vencimento(int(aid), vencimento)
        return True

    @endpoint()
    def contas_a_receber(self, busca=""):
        return {"lista": self._db.contas_a_receber(busca), "total": self._db.total_a_receber()}

    @endpoint()
    def pagamento_excluir(self, pag_id):
        self._db.excluir_pagamento(int(pag_id))
        return True

    @endpoint()
    def atendimentos_listar(self, ini, fim, status="todos", busca=""):
        lista = self._db.atendimentos(ini, fim, status, busca)
        return {"lista": lista, "resumo": self._db.resumo(lista),
                "a_receber_total": self._db.total_a_receber()}

    # ======================================================= atualização
    @endpoint()
    def atualizacao_verificar(self, forcar=False):
        import time
        dev = self._modo_dev()
        intervalo = 10 * 60 if dev else 6 * 3600
        if forcar or time.time() - self._atu_verificado > intervalo or dev != getattr(self, "_atu_dev", None):
            self._atu_dev = dev
            try:
                self._atu_info = atualizacao.verificar(canal_teste=dev)
            except atualizacao.ErroAtualizacao as e:
                if forcar:
                    raise ValueError(str(e))
                log.info("Verificação de atualização: %s", e)
                return {"atual": VERSAO, "nova": None, "pode_instalar": atualizacao.disponivel(),
                        "modo_dev": dev}
            self._atu_verificado = time.time()
        return {"atual": VERSAO, "nova": self._atu_info, "pode_instalar": atualizacao.disponivel(),
                "modo_dev": dev}

    @endpoint()
    def logs_ler(self, nome):
        """Modo desenvolvedor: últimas linhas de um registro."""
        if not self._modo_dev():
            raise ValueError("Disponível só no modo desenvolvedor.")
        arquivos = {"sistema": "sistema.log", "atualizacao": "atualizacao.log"}
        if nome not in arquivos:
            raise ValueError("Registro desconhecido.")
        caminho = os.path.join(paths.PASTA_LOGS, arquivos[nome])
        if not os.path.isfile(caminho):
            return {"caminho": caminho, "texto": "(registro vazio)"}
        with open(caminho, encoding="utf-8", errors="replace") as f:
            linhas = f.readlines()[-400:]
        return {"caminho": caminho, "texto": "".join(linhas)}

    @endpoint()
    def atualizacao_baixar(self):
        if not self._atu_info:
            raise ValueError("Nenhuma atualização disponível.")
        if self._atu.get("estado") == "baixando":
            return self._atu
        info = self._atu_info
        self._atu = {"estado": "baixando", "feito": 0, "total": info.get("tamanho", 0)}

        def progresso(feito, total):
            self._atu.update(feito=feito, total=total)

        def trabalho():
            try:
                pasta = atualizacao.baixar(info, progresso)
                self._atu = {"estado": "pronto", "pasta": pasta, "feito": 1, "total": 1}
            except atualizacao.ErroAtualizacao as e:
                self._atu = {"estado": "erro", "erro": str(e)}
            except Exception as e:
                log.exception("Falha no download da atualização")
                self._atu = {"estado": "erro", "erro": f"Erro inesperado: {e}"}

        threading.Thread(target=trabalho, daemon=True).start()
        return self._atu

    @endpoint()
    def atualizacao_status(self):
        return {k: v for k, v in self._atu.items() if k != "pasta"}

    @endpoint()
    def atualizacao_instalar(self):
        if self._atu.get("estado") != "pronto":
            raise ValueError("A atualização ainda não foi baixada.")
        self._fazer_backup()  # segurança antes de trocar o programa
        atualizacao.aplicar(self._atu["pasta"])
        if self._janela:
            janela = self._janela
            threading.Timer(0.8, janela.destroy).start()
        return True

    # ============================================================ backup
    def _subpasta(self) -> str:
        return self._db.get("subpasta_backup") or backup.SUBPASTA_NUVEM

    def _status_backup(self) -> dict:
        ult = self._db.get("ultimo_backup")
        pasta = self._db.get("pasta_nuvem")
        erro = self._db.get("ultimo_backup_erro")
        destino = os.path.join(pasta, self._subpasta()) if pasta else ""
        agora_ = datetime.now()
        dt_ult = _dt(ult)
        dias = (agora_ - dt_ult).days if dt_ult else None
        nuvem_estado, confirmado = "nao_verificavel", None
        minutos_pendente = 0
        if pasta and not erro and destino:
            arquivos = backup.listar_backups(destino)
            if arquivos:
                nuvem_estado = nuvem.estado_arquivo(arquivos[0][1])
                chave = (arquivos[0][1], nuvem_estado)
                if chave != self._nuvem_registrado:  # registra só quando muda
                    self._nuvem_registrado = chave
                    try:
                        log.info("Nuvem: %s -> %s | %s", os.path.basename(arquivos[0][1]),
                                 nuvem_estado, nuvem.diagnostico(arquivos[0][1]))
                    except Exception:
                        log.exception("Diagnóstico da nuvem falhou")
                if nuvem_estado == "na_nuvem":
                    confirmado = arquivos[0][0]
                elif nuvem_estado == "pendente":
                    minutos_pendente = int((agora_ - arquivos[0][0]).total_seconds() // 60)
                    for d, p in arquivos[1:6]:  # último backup já confirmado na nuvem
                        if nuvem.estado_arquivo(p) == "na_nuvem":
                            confirmado = d
                            break
        if not pasta:
            nivel, msg = "alerta", "Backup só neste computador. Escolha uma pasta na nuvem."
        elif erro:
            nivel, msg = "alerta", "O último backup não chegou à pasta da nuvem."
        elif not ult:
            nivel, msg = "alerta", "Nenhum backup feito ainda."
        elif dias >= 2:
            nivel, msg = "alerta", f"Último backup há {dias} dias."
        elif nuvem_estado == "pendente" and minutos_pendente >= ALERTA_ENVIO_MIN:
            nivel = "alerta"
            msg = (f"O OneDrive ainda não enviou o backup de {minutos_pendente // 60}h{minutos_pendente % 60:02d} atrás. "
                   if minutos_pendente >= 60 else
                   f"O OneDrive ainda não enviou o backup de {minutos_pendente} minutos atrás. ")
            msg += "Confira se o OneDrive está aberto, conectado e com espaço."
        elif nuvem_estado == "pendente":
            nivel, msg = "enviando", "Enviando o último backup para a nuvem…"
        elif nuvem_estado == "na_nuvem":
            nivel, msg = "ok", "Backup em dia e confirmado na nuvem"
        else:
            nivel, msg = "ok", "Backup em dia (gravado na pasta da nuvem)"
        return {"nivel": nivel, "mensagem": msg, "ultimo": ult, "erro": erro, "pasta": pasta,
                "subpasta": self._subpasta(), "destino": destino, "nuvem": nuvem_estado,
                "confirmado_em": confirmado.strftime("%Y-%m-%d %H:%M:%S") if confirmado else None}

    @endpoint()
    def backup_status(self):
        return self._status_backup()

    def _fazer_backup(self) -> dict:
        seq = self._db.get("seq_alteracao", "0")  # alterações até aqui entram neste backup
        res = backup.gerar_backup(self._db.con, self._db.get("chave_dados"),
                                  self._db.get("chave_recuperacao"), self._db.get("pasta_nuvem"),
                                  self._subpasta())
        self._db.set("ultimo_backup", agora())
        self._db.set("seq_backup", seq)
        self._db.set("ultimo_backup_erro", res["erro_nuvem"] or "")
        if res["erro_nuvem"]:
            log.warning("Backup sem nuvem: %s", res["erro_nuvem"])
        return res

    @endpoint()
    def backup_agora(self):
        res = self._fazer_backup()
        return {"nuvem": bool(res["nuvem"]), "erro_nuvem": res["erro_nuvem"],
                "status": self._status_backup()}

    @endpoint()
    def backup_pasta(self, caminho, subpasta=None):
        caminho = (caminho or "").strip()
        if caminho and not os.path.isdir(caminho):
            raise ValueError("Pasta não encontrada.")
        if subpasta is not None:
            self._db.set("subpasta_backup", backup.validar_subpasta(subpasta))
        self._db.set("pasta_nuvem", caminho)
        self._db.set("ultimo_backup_erro", "")
        if caminho:
            self._fazer_backup()
        return self._status_backup()

    @endpoint()
    def backup_restaurar(self, arquivo, chave_recuperacao=""):
        self._restaurar(arquivo, chave_recuperacao)
        return self._pos_restauracao()

    def _restaurar(self, arquivo: str, chave_recuperacao: str) -> None:
        if not arquivo or not os.path.isfile(arquivo):
            raise ValueError("Arquivo de backup não encontrado.")
        chave_local = self._db.get("chave_dados")
        # valida antes de fechar o banco atual
        with open(arquivo, "rb") as f:
            backup.descriptografar(f.read(), chave_local, chave_recuperacao)
        self._banco.fechar()
        try:
            backup.restaurar(arquivo, self._caminho_db, chave_local, chave_recuperacao)
        finally:
            self._banco = Banco(self._caminho_db)

    def _pos_restauracao(self) -> dict:
        avisos = []
        pasta = self._db.get("pasta_nuvem")
        if pasta and not os.path.isdir(pasta):
            self._db.set("pasta_nuvem", "")
            avisos.append("A pasta de backup do outro computador não existe aqui. "
                          "Escolha a pasta da nuvem em Configurações.")
        self._liberado = True
        return {"avisos": avisos, "pacientes": self._db.contar_pacientes()["ativos"]}

    # ---------------------------------------------- chamados pelo main.py
    def precisa_backup(self, agora_: datetime | None = None) -> bool:
        """Backup logo após alterações (agrupadas) e pelo menos um por dia."""
        agora_ = agora_ or datetime.now()
        ult = _dt(self._db.get("ultimo_backup"))
        if not ult:
            return True
        desde_backup = (agora_ - ult).total_seconds()
        if desde_backup >= HORAS_ENTRE_BACKUPS * 3600:
            return True
        if self._db.alterado_desde_backup():
            alt = _dt(self._db.get("ultima_alteracao")) or ult
            return ((agora_ - alt).total_seconds() >= ESPERA_APOS_ALTERACAO
                    and desde_backup >= MINIMO_ENTRE_BACKUPS)
        return False

    def backup_automatico(self) -> None:
        with self._trava:
            if self._db.get("configurado") != "1" or not self.precisa_backup():
                return
            try:
                self._fazer_backup()
            except Exception:
                log.exception("Backup automático falhou")

    def ao_fechar(self) -> None:
        with self._trava:
            try:
                if self._db.get("configurado") == "1":
                    if self._db.alterado_desde_backup() or not self._db.get("ultimo_backup"):
                        self._fazer_backup()
            except Exception:
                log.exception("Backup ao fechar falhou")
            finally:
                self._banco.fechar()
