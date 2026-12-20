'use strict';
/* =====================================================================
   Atendimentos e pagamentos (etapa 2)
   ===================================================================== */

function moeda(centavos) {
  const v = (centavos || 0) / 100;
  return (v < 0 ? '-' : '') + 'R$ ' + Math.abs(v).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

// Campo de dinheiro estilo "caixa": digita 45000 → R$ 450,00
function campoMoeda(input, centavos = 0) {
  let valor = centavos || 0;
  let substituir = false;  // ao entrar no campo, o primeiro número digitado substitui o valor
  const desenhar = () => { input.value = moeda(valor); };
  input.addEventListener('keydown', e => {
    if (/^\d$/.test(e.key)) {
      e.preventDefault();
      if (substituir) { valor = 0; substituir = false; }
      if (valor < 1e9) valor = valor * 10 + Number(e.key);
    } else if (e.key === 'Backspace') {
      e.preventDefault(); substituir = false; valor = Math.floor(valor / 10);
    } else if (e.key === 'Delete') {
      e.preventDefault(); valor = 0;
    } else return;
    desenhar(); input.dispatchEvent(new Event('valor'));
  });
  input.addEventListener('paste', e => {
    e.preventDefault();
    const t = (e.clipboardData.getData('text') || '').replace(/[^\d,.-]/g, '');
    const n = lerNumero(t);
    if (n != null) { valor = Math.round(n * 100); desenhar(); input.dispatchEvent(new Event('valor')); }
  });
  input.addEventListener('focus', () => { substituir = valor > 0; setTimeout(() => input.select()); });
  input.addEventListener('mouseup', e => e.preventDefault());
  input.inputMode = 'numeric';
  input.obter = () => valor;
  input.definir = v => { valor = v || 0; desenhar(); };
  desenhar();
  return input;
}

const STATUS = {
  pago: ['ok', 'Pago'], a_receber: ['ampulheta', 'A receber'], parcial: ['ampulheta', 'Parcial'],
  sem_cobranca: ['ok', 'Sem cobrança'],
};
function statusBadge(a) {
  const [ic, txt] = STATUS[a.status];
  let t = txt;
  if (a.status === 'pago' && a.formas.length) t = 'Pago · ' + a.formas.join(' + ');
  if (a.status === 'parcial') t = `Falta ${moeda(a.falta)}`;
  return `<span class="status ${a.status}">${icone(ic)}${esc(t)}</span>`;
}
function descricaoAtendimento(a) {
  return [a.modalidade, a.convenio, a.nf ? 'com NF' : ''].filter(Boolean).map(esc).join(' · ');
}

/* ------------------------------------------------------ escolher paciente */
function seletorPaciente(caixa, aoEscolher) {
  caixa.innerHTML = `
    <div class="busca-pequena" style="max-width:none">${icone('busca')}
      <input id="sp-busca" placeholder="Digite o nome, telefone ou CPF do paciente" autocomplete="off">
      <div class="resultados" id="sp-res" hidden></div></div>`;
  const input = $('#sp-busca', caixa), res = $('#sp-res', caixa);
  let itens = [], foco = 0;
  const mostrar = async () => {
    const t = input.value.trim();
    if (!t) { res.hidden = true; return; }
    itens = (await chamar('pacientes_buscar', t, 'ativos')).lista.slice(0, 6);
    foco = 0;
    res.innerHTML = itens.map((p, i) => `<div class="item ${i === 0 ? 'foco' : ''}" data-i="${i}">${avatar(p.nome)}
        <div><div class="item-nome">${esc(p.nome)}</div><div class="item-info">${[idadeTxt(p), fmtTel(p.telefone)].filter(Boolean).map(esc).join(' · ')}</div></div></div>`).join('')
      + `<div class="item" data-novo style="color:var(--primaria)">${icone('mais')}<span>Cadastrar <b>${esc(t)}</b></span></div>`;
    res.hidden = false;
    $$('[data-i]', res).forEach(el => el.onmousedown = e => { e.preventDefault(); aoEscolher(itens[el.dataset.i]); });
    $('[data-novo]', res).onmousedown = e => { e.preventDefault(); cadastrarRapido(t); };
  };
  const cadastrarRapido = nome => {
    formPaciente(null, { nome }, async id => aoEscolher(await chamar('paciente_obter', id)));
  };
  input.addEventListener('input', debounce(mostrar, 120));
  input.addEventListener('blur', () => setTimeout(() => { res.hidden = true; }, 150));
  input.addEventListener('keydown', e => {
    const els = $$('[data-i]', res);
    if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && els.length) {
      e.preventDefault();
      foco = (foco + (e.key === 'ArrowDown' ? 1 : -1) + els.length) % els.length;
      els.forEach((el, i) => el.classList.toggle('foco', i === foco));
    } else if (e.key === 'Enter') {
      e.preventDefault(); e.stopPropagation();
      if (itens[foco]) aoEscolher(itens[foco]);
    }
  });
  setTimeout(() => input.focus(), 40);
}

/* ------------------------------------------------- registrar / editar */
async function formAtendimento({ pacienteId = null, atendimento = null } = {}) {
  const ed = atendimento;
  const d = await chamar('atendimento_dados', pacienteId || ed?.paciente_id || null);
  const s = d.sugestao;
  const r = {
    paciente: d.paciente, data: ed?.data || d.hoje,
    modalidade: ed ? ed.modalidade : s.modalidade, convenio: ed ? ed.convenio : s.convenio,
    nf: ed ? !!ed.nf : s.nf, pago: true, forma: s.forma || 'PIX', dividir: false,
    forma2: null, obs: ed?.obs || '',
  };
  const valorInicial = ed ? ed.valor : (s.valor || 0);
  const nomesMod = d.modalidades.map(m => m.nome);
  if (r.modalidade && !nomesMod.includes(r.modalidade)) d.modalidades.push({ nome: r.modalidade });
  if (r.convenio && !d.convenios.some(c => c.nome === r.convenio)) d.convenios.push({ nome: r.convenio });

  const chips = (lista, atual, attr) => lista.map(x => `<button type="button" class="chip ${x === atual ? 'ativo' : ''}" data-${attr}="${esc(x)}">${esc(x)}</button>`).join('');

  const m = abrirModal({
    titulo: ed ? 'Editar atendimento' : 'Registrar atendimento', largo: true,
    corpo: `
      <div class="pilha" style="gap:18px">
        <div><div class="rotulo-secao">Paciente</div><div id="at-pac"></div></div>
        <div class="form" style="grid-template-columns:200px 1fr">
          <div class="campo"><label>Data</label><input type="date" id="at-data" value="${r.data}" max="${d.hoje}"></div>
          <div class="campo"><label>Valor da consulta</label><input id="at-valor" class="moeda"></div>
        </div>
        <div><div class="rotulo-secao">Tipo de consulta</div><div class="chips" id="at-mod">${chips(d.modalidades.map(x => x.nome), r.modalidade, 'mod')}</div></div>
        <div><div class="rotulo-secao">Convênio</div><div class="chips" id="at-conv">${chips(d.convenios.map(x => x.nome), r.convenio, 'conv')}</div></div>
        ${ed ? `<div class="faixa info">${icone('dinheiro')}<span>Os pagamentos deste atendimento são registrados ou excluídos no detalhe do atendimento.</span></div>` : `
        <div class="bloco">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
            <div class="rotulo-secao" style="margin:0">Pagamento</div>
            <div class="segmentos" id="at-pago"><button type="button" data-p="1">${icone('ok')} Pago agora</button><button type="button" data-p="0">${icone('ampulheta')} Fica a receber</button></div>
          </div>
          <div id="at-pag-corpo" style="margin-top:14px">
            <div class="chips formas" id="at-formas">${chips(d.formas, r.forma, 'forma')}</div>
            <div id="at-div"></div>
            <button type="button" class="link" id="at-dividir" style="margin-top:12px">${icone('mais')} Dividir em duas formas de pagamento</button>
          </div>
        </div>`}
        <div class="bloco" style="display:flex;align-items:center;gap:20px;flex-wrap:wrap">
          <label class="interruptor"><input type="checkbox" id="at-nf" ${r.nf ? 'checked' : ''}><span class="trilho"></span><span><b>Emiti nota fiscal</b></span></label>
          <button type="button" class="link" id="at-obs-btn" style="margin-left:auto" ${r.obs ? 'hidden' : ''}>${icone('lapis')} Adicionar observação</button>
        </div>
        <div class="campo" id="at-obs-campo" ${r.obs ? '' : 'hidden'}><label>Observação</label><textarea id="at-obs" style="min-height:64px">${esc(r.obs)}</textarea></div>
        <div class="conta" id="at-conta"></div>
      </div>`,
    botoes: [
      { texto: 'Cancelar' },
      { texto: ed ? 'Salvar alterações' : 'Registrar atendimento', classe: 'btn', principal: true, acao: salvar },
    ],
    aoAbrir: mm => {
      const el = mm.el;
      // paciente
      const desenharPaciente = () => {
        const caixa = $('#at-pac', el);
        if (r.paciente) {
          caixa.innerHTML = `<div class="paciente-escolhido">${avatar(r.paciente.nome)}<div><b>${esc(r.paciente.nome)}</b>
            <div class="item-info">${[idadeTxt(r.paciente), fmtTel(r.paciente.telefone)].filter(Boolean).map(esc).join(' · ')}</div></div>
            ${pacienteId || ed ? '' : `<button type="button" class="btn-fantasma" id="at-trocar">Trocar</button>`}</div>`;
          $('#at-trocar', caixa)?.addEventListener('click', () => { r.paciente = null; desenharPaciente(); });
        } else {
          seletorPaciente(caixa, async p => {
            r.paciente = p; desenharPaciente();
            if (!ed) {  // aplica sugestão deste paciente
              const sg = (await chamar('atendimento_dados', p.id)).sugestao;
              if (sg.valor != null && !valor.obter()) valor.definir(sg.valor);
              selecionar('#at-mod', 'mod', r.modalidade = sg.modalidade);
              selecionar('#at-conv', 'conv', r.convenio = sg.convenio);
              if (sg.forma) selecionar('#at-formas', 'forma', r.forma = sg.forma);
              r.nf = sg.nf; $('#at-nf', el).checked = sg.nf;
              atualizar();
            }
            valor.focus();
          });
        }
      };
      const selecionar = (sel, attr, v) => $$(`${sel} .chip`, el).forEach(c => c.classList.toggle('ativo', c.dataset[attr] === v));
      const valor = campoMoeda($('#at-valor', el), valorInicial);
      valor.addEventListener('valor', () => { ajustarDivisao(); atualizar(); });
      $$('#at-mod .chip', el).forEach(c => c.onclick = () => {
        r.modalidade = r.modalidade === c.dataset.mod ? null : c.dataset.mod;
        selecionar('#at-mod', 'mod', r.modalidade);
        const pad = d.modalidades.find(x => x.nome === r.modalidade)?.valor_padrao;
        if (pad != null && !ed) { valor.definir(pad); ajustarDivisao(); }
        atualizar();
      });
      $$('#at-conv .chip', el).forEach(c => c.onclick = () => {
        r.convenio = r.convenio === c.dataset.conv ? null : c.dataset.conv;
        selecionar('#at-conv', 'conv', r.convenio);
      });
      $('#at-nf', el).onchange = e => { r.nf = e.target.checked; atualizar(); };
      $('#at-data', el).onchange = e => { r.data = e.target.value; atualizar(); };
      $('#at-obs-btn', el).onclick = () => { $('#at-obs-btn', el).hidden = true; $('#at-obs-campo', el).hidden = false; $('#at-obs', el).focus(); };

      // pagamento (só no registro)
      let valor2 = null;
      const ajustarDivisao = () => {
        if (valor2 && valor2.obter() > valor.obter()) valor2.definir(0);
      };
      if (!ed) {
        const seg = () => {
          $$('#at-pago button', el).forEach(b => b.classList.toggle('ativo', (b.dataset.p === '1') === r.pago));
          $('#at-pag-corpo', el).hidden = !r.pago;
        };
        $$('#at-pago button', el).forEach(b => b.onclick = () => { r.pago = b.dataset.p === '1'; seg(); atualizar(); });
        seg();
        $$('#at-formas .chip', el).forEach(c => c.onclick = () => { r.forma = c.dataset.forma; selecionar('#at-formas', 'forma', r.forma); atualizar(); });
        $('#at-dividir', el).onclick = () => {
          r.dividir = true; $('#at-dividir', el).hidden = true;
          r.forma2 = d.formas.find(f => f !== r.forma) || d.formas[0];
          $('#at-div', el).innerHTML = `
            <p class="mudo pequeno" style="margin-top:14px">A forma marcada acima recebe o restante. Informe a segunda forma:</p>
            <div class="linha-pag"><select id="at-forma2">${d.formas.map(f => `<option ${f === r.forma2 ? 'selected' : ''}>${esc(f)}</option>`).join('')}</select>
            <input id="at-valor2" style="text-align:right"><button type="button" class="btn-fantasma btn-icone" id="at-tirar" title="Remover">${icone('fechar')}</button></div>`;
          valor2 = campoMoeda($('#at-valor2', el), 0);
          valor2.addEventListener('valor', () => { ajustarDivisao(); atualizar(); });
          $('#at-forma2', el).onchange = e => { r.forma2 = e.target.value; atualizar(); };
          $('#at-tirar', el).onclick = () => { r.dividir = false; valor2 = null; $('#at-div', el).innerHTML = ''; $('#at-dividir', el).hidden = false; atualizar(); };
          valor2.focus();
        };
      }

      const pagamentos = () => {
        if (ed || !r.pago || !valor.obter()) return [];
        const v2 = r.dividir && valor2 ? valor2.obter() : 0;
        const lista = [{ forma: r.forma, valor: valor.obter() - v2 }];
        if (v2) lista.push({ forma: r.forma2, valor: v2 });
        return lista.filter(p => p.valor > 0);
      };
      const atualizar = debounce(async () => {
        const v = valor.obter();
        const pags = ed ? (ed.pagamentos || []) : pagamentos();
        const c = await chamar('atendimento_calcular', r.data, v, r.nf, pags);
        const linhas = [`<div class="l"><span>Valor da consulta</span><span>${moeda(v)}</span></div>`];
        if (c.taxas) linhas.push(`<div class="l"><span>Taxa da maquininha</span><span>−${moeda(c.taxas)}</span></div>`);
        if (r.nf && v) linhas.push(`<div class="l"><span>ISS (${pct(c.aliq_iss)}%)</span><span>−${moeda(c.iss)}</span></div>`);
        if (!v) linhas.push(`<div class="l total"><span>Atendimento sem cobrança</span><span></span></div>`);
        else if (!c.pago) linhas.push(`<div class="l total ambar"><span>Fica a receber</span><span>${moeda(v)}</span></div>`);
        else {
          linhas.push(`<div class="l total verde"><span>Você recebe</span><span>${moeda(c.liquido)}</span></div>`);
          if (c.falta) linhas.push(`<div class="l" style="color:var(--atencao)"><span>Ainda falta receber</span><span>${moeda(c.falta)}</span></div>`);
        }
        $('#at-conta', el).innerHTML = linhas.join('');
      }, 80);
      r._valor = valor; r._pags = pagamentos;
      desenharPaciente();
      atualizar();
      if (r.paciente) setTimeout(() => valor.focus(), 50);
    },
  });

  async function salvar(mm) {
    if (!r.paciente) throw new Error('Escolha o paciente.');
    const v = r._valor.obter();
    const dados = {
      paciente_id: r.paciente.id, data: r.data, modalidade: r.modalidade, convenio: r.convenio,
      valor: v, nf: r.nf, obs: $('#at-obs', mm.el).value, pagamentos: r._pags(),
    };
    const id = await chamar('atendimento_salvar', dados, ed ? ed.id : null);
    mm.fechar();
    if (ed) aviso('Atendimento atualizado');
    else aviso('Atendimento registrado', {
      acao: 'Desfazer', fn: async () => { await chamar('atendimento_excluir', id); rota(); },
    });
    rota();
    return false;
  }
}

/* ------------------------------------------------------------- detalhe */
async function abrirAtendimento(id) {
  const a = await chamar('atendimento_obter', id);
  const formas = (await chamar('atendimento_dados', null)).formas;
  const m = abrirModal({
    titulo: 'Atendimento', largo: true,
    corpo: `
      <div class="paciente-escolhido" style="margin-bottom:16px">${avatar(a.paciente)}
        <div><b>${esc(a.paciente)}</b><div class="item-info">${(x => x[0].toUpperCase() + x.slice(1))(dataExtenso(a.data))} · ${descricaoAtendimento(a) || 'Consulta'}</div></div>
        <a class="btn-fantasma" href="#/paciente/${a.paciente_id}" id="d-ficha">Abrir ficha ${icone('seta')}</a></div>
      <div class="valores">
        <div><div class="rotulo">Valor</div><div class="v">${moeda(a.valor)}</div></div>
        <div><div class="rotulo">Recebido</div><div class="v">${moeda(a.pago)}</div></div>
        <div><div class="rotulo">${a.falta ? 'Falta receber' : 'Situação'}</div><div class="v" style="color:${a.falta ? 'var(--atencao)' : 'var(--sucesso)'}">${a.falta ? moeda(a.falta) : (a.valor ? 'Quitado' : 'Sem cobrança')}</div></div>
        <div><div class="rotulo">Taxas da maquininha</div><div class="v">${moeda(a.taxas)}</div></div>
        <div><div class="rotulo">ISS${a.nf ? ` (${pct(a.aliq_iss)}%)` : ''}</div><div class="v">${a.nf ? moeda(a.pago ? a.valor_iss : 0) : 'Sem NF'}</div></div>
        <div><div class="rotulo">Você recebeu</div><div class="v" style="color:var(--sucesso)">${moeda(a.liquido)}</div></div>
      </div>
      ${a.obs ? `<div class="bloco" style="margin-top:14px;white-space:pre-wrap"><div class="rotulo-secao">Observação</div>${esc(a.obs)}</div>` : ''}
      <div class="rotulo-secao" style="margin-top:20px">Pagamentos</div>
      ${a.pagamentos.length ? `<table class="tabela-lista">${a.pagamentos.map(p => `<tr>
          <td>${dataBR(p.data)}</td><td><b>${esc(p.forma)}</b></td>
          <td class="mudo pequeno">${p.valor_taxa ? `taxa ${pct(p.pct_taxa)}% = ${moeda(p.valor_taxa)}` : 'sem taxa'}</td>
          <td style="text-align:right;font-variant-numeric:tabular-nums"><b>${moeda(p.valor)}</b></td>
          <td class="acoes"><button class="btn-fantasma" data-excluir-pg="${p.id}" title="Excluir pagamento">${icone('lixo')}</button></td></tr>`).join('')}</table>`
        : `<p class="mudo">Nenhum pagamento registrado.</p>`}
      ${a.falta ? `
        <div class="bloco" style="margin-top:14px" id="d-novo">
          <div class="rotulo-secao">Registrar pagamento</div>
          <div class="chips formas" id="d-formas">${formas.map(f => `<button type="button" class="chip" data-forma="${esc(f)}">${esc(f)}</button>`).join('')}</div>
          <div class="form" style="margin-top:14px;grid-template-columns:1fr 1fr auto;align-items:end">
            <div class="campo"><label>Valor</label><input id="d-valor" style="text-align:right"></div>
            <div class="campo"><label>Data</label><input type="date" id="d-data" value="${hojeISO()}" max="${hojeISO()}"></div>
            <button class="btn" id="d-registrar">${icone('ok')} Registrar</button>
          </div></div>` : ''}`,
    botoes: [
      { texto: `${icone('lixo')} Excluir`, classe: 'btn-fantasma', acao: async mm => {
        if (!await confirmar('Excluir atendimento?', `O atendimento de ${esc(a.paciente)} em ${dataBR(a.data)} e seus pagamentos saem dos relatórios.`, { ok: 'Excluir', perigo: true })) return false;
        await chamar('atendimento_excluir', a.id);
        mm.fechar(); rota();
        aviso('Atendimento excluído', { acao: 'Desfazer', fn: async () => { await chamar('atendimento_desfazer_exclusao', a.id); rota(); } });
      } },
      { texto: `${icone('lapis')} Editar`, acao: mm => { mm.fechar(); formAtendimento({ atendimento: a }); } },
      { texto: 'Fechar', classe: 'btn', principal: !a.falta },
    ],
  });
  const el = m.el;
  $('.modal-rodape button', el).style.marginRight = 'auto';
  $('#d-ficha', el).onclick = () => m.fechar();
  $$('[data-excluir-pg]', el).forEach(b => b.onclick = async () => {
    if (!await confirmar('Excluir pagamento?', 'O valor volta a ficar como “a receber”.', { ok: 'Excluir', perigo: true })) return;
    await chamar('pagamento_excluir', b.dataset.excluirPg);
    m.fechar(); abrirAtendimento(a.id); rota();
  });
  if (a.falta) {
    let forma = null;
    const v = campoMoeda($('#d-valor', el), a.falta);
    $$('#d-formas .chip', el).forEach(c => c.onclick = () => {
      forma = c.dataset.forma;
      $$('#d-formas .chip', el).forEach(x => x.classList.toggle('ativo', x === c));
    });
    $('#d-registrar', el).onclick = async () => {
      try {
        if (!forma) throw new Error('Escolha a forma de pagamento.');
        await chamar('pagamento_registrar', a.id, { forma, valor: v.obter(), data: $('#d-data', el).value });
        m.fechar(); aviso('Pagamento registrado'); abrirAtendimento(a.id); rota();
      } catch (e) { m.erro(e.message); }
    };
  }
}

/* -------------------------------------------------------------- página */
let atMes = null, atFiltro = 'todos', atBusca = '';

async function paginaAtendimentos() {
  if (!atMes) { const h = hojeISO(); atMes = [Number(h.slice(0, 4)), Number(h.slice(5, 7))]; }
  $('#conteudo').innerHTML = `
    <div class="pagina">
      <div class="cabecalho">
        <div><h1>Atendimentos</h1><p class="mudo">Consultas e pagamentos</p></div>
        <button class="btn" id="at-novo">${icone('mais')} Novo atendimento</button>
      </div>
      <div class="barra">
        <div class="abas" id="at-abas"></div>
        <div class="mes-nav" id="at-mesnav"><button class="btn-fantasma btn-icone" id="at-ant" title="Mês anterior">${icone('anterior')}</button>
          <b id="at-mes"></b><button class="btn-fantasma btn-icone" id="at-prox" title="Próximo mês">${icone('seta')}</button></div>
        <div class="busca-pequena" style="margin-left:auto">${icone('busca')}<input id="at-busca" placeholder="Buscar paciente, tipo, convênio" value="${esc(atBusca)}"></div>
      </div>
      <div class="grade-4" id="at-resumo" style="margin-bottom:8px"></div>
      <div id="at-lista"></div>
    </div>`;
  $('#at-novo').onclick = () => formAtendimento();
  $('#at-ant').onclick = () => { atMes = atMes[1] === 1 ? [atMes[0] - 1, 12] : [atMes[0], atMes[1] - 1]; carregar(); };
  $('#at-prox').onclick = () => { atMes = atMes[1] === 12 ? [atMes[0] + 1, 1] : [atMes[0], atMes[1] + 1]; carregar(); };
  $('#at-busca').addEventListener('input', debounce(e => { atBusca = e.target.value; carregar(); }, 150));

  async function carregar() {
    const [ano, mes] = atMes;
    const ini = `${ano}-${String(mes).padStart(2, '0')}-01`;
    const fim = `${ano}-${String(mes).padStart(2, '0')}-${String(new Date(ano, mes, 0).getDate()).padStart(2, '0')}`;
    const todos = atFiltro === 'a_receber';
    const { lista, resumo, a_receber_total } = await chamar('atendimentos_listar', todos ? null : ini, todos ? null : fim, atFiltro, atBusca);
    $('#at-mes').textContent = `${MESES[mes - 1][0].toUpperCase() + MESES[mes - 1].slice(1)} de ${ano}`;
    $('#at-mesnav').hidden = todos;
    $('#at-abas').innerHTML = `<button data-f="todos" class="${!todos ? 'ativo' : ''}">Por mês</button>
      <button data-f="a_receber" class="${todos ? 'ativo' : ''}">A receber<span class="n">${a_receber_total.qtd}</span></button>`;
    $$('#at-abas button').forEach(b => b.onclick = () => { atFiltro = b.dataset.f; carregar(); });
    const card = (ic, rot, val, sub = '') => `<div class="card numero">${icone(ic)}<div><div class="valor" style="font-size:20px">${val}</div><div class="rotulo">${rot}</div>${sub ? `<div class="sub">${sub}</div>` : ''}</div></div>`;
    $('#at-resumo').innerHTML = todos
      ? card('ampulheta', 'Total a receber', moeda(a_receber_total.valor), `${a_receber_total.qtd} atendimento(s)`)
      : card('agenda', 'Atendimentos', resumo.qtd)
      + card('dinheiro', 'Recebido', moeda(resumo.recebido), `de ${moeda(resumo.valor)} cobrados`)
      + card('ok', 'Você recebeu (líquido)', moeda(resumo.liquido), `taxas ${moeda(resumo.taxas)} · ISS ${moeda(resumo.iss)}`)
      + card('ampulheta', 'A receber deste mês', moeda(resumo.a_receber));
    const el = $('#at-lista');
    if (!lista.length) {
      el.innerHTML = `<div class="card"><div class="vazio-grande">${icone(todos ? 'ok' : 'agenda')}
        <h3>${todos ? 'Nada a receber' : atBusca ? 'Nada encontrado' : 'Nenhum atendimento neste mês'}</h3>
        <p>${todos ? 'Todos os atendimentos estão pagos.' : 'Registre atendimentos pela ficha do paciente ou pelo botão “Novo atendimento”.'}</p></div></div>`;
      return;
    }
    const grupos = {};
    lista.forEach(a => (grupos[a.data] = grupos[a.data] || []).push(a));
    const h = hojeISO();
    const ontem = (() => { const d = new Date(); d.setDate(d.getDate() - 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; })();
    el.innerHTML = Object.entries(grupos).map(([data, ats]) => `
      <div class="dia"><h3>${data === h ? '<b>Hoje</b> · ' : data === ontem ? '<b>Ontem</b> · ' : ''}${dataExtenso(data)}</h3>
        <span>${ats.length} atendimento${ats.length > 1 ? 's' : ''} · ${moeda(ats.reduce((s, a) => s + a.valor, 0))}</span></div>
      <div class="card"><div class="lista com-divisoria">${ats.map(a => `
        <div class="item" data-at="${a.id}">${avatar(a.paciente)}
          <div><div class="item-nome">${esc(a.paciente)}</div><div class="item-info">${descricaoAtendimento(a) || 'Consulta'}</div></div>
          <div class="valor-lado"><b>${moeda(a.valor)}</b>${statusBadge(a)}</div></div>`).join('')}</div></div>`).join('');
    $$('[data-at]', el).forEach(i => i.onclick = () => abrirAtendimento(i.dataset.at));
  }
  await carregar();
}

iniciar().catch(e => {
  document.body.innerHTML = `<div style="padding:40px;font-family:sans-serif"><h2>Não foi possível iniciar</h2><p>${esc(e.message)}</p></div>`;
});
