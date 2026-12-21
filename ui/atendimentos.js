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

function somarDias(iso, n) {
  const [a, m, d] = iso.split('-').map(Number);
  const dt = new Date(a, m - 1, d + n);
  return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}-${String(dt.getDate()).padStart(2, '0')}`;
}
function textoVencimento(a) {
  if (!a.falta || a.dias_vencimento == null) return '';
  const d = a.dias_vencimento;
  if (d < 0) return `vencido há ${-d} dia${d === -1 ? '' : 's'}`;
  if (d === 0) return 'vence hoje';
  if (d === 1) return 'vence amanhã';
  return `vence ${dataBR(a.vencimento).slice(0, 5)}`;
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
  const venc = textoVencimento(a);
  if (venc) t += ' · ' + venc;
  const nfp = a.nf_pendente ? ' · NF a emitir' : '';
  return `<span class="status ${a.vencido ? 'vencido' : a.status}">${icone(a.vencido ? 'alerta' : ic)}${esc(t + nfp)}</span>`;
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
    nfModo: ed ? (ed.nf ? 'agora' : ed.nf_no_recebimento ? 'receb' : 'nao') : (s.nf ? 'agora' : 'nao'),
    pago: true, forma: s.forma || 'PIX', dividir: false,
    forma2: null, obs: ed?.obs || '',
    vencimento: ed?.vencimento || somarDias(d.hoje, 30),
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
        <div class="bloco" id="at-receber-bloco" hidden>
          <div class="rotulo-secao">Vencimento do valor a receber</div>
          <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap">
            <input type="date" id="at-venc" value="${r.vencimento}" style="width:180px">
            <div class="chips" id="at-venc-atalhos">${[7, 15, 30].map(n => `<button type="button" class="chip" data-dias="${n}">em ${n} dias</button>`).join('')}</div>
          </div>
        </div>
        <div class="bloco" style="display:flex;align-items:center;gap:20px;flex-wrap:wrap">
          <div id="at-nf-area"></div>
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
              r.nfModo = sg.nf ? 'agora' : 'nao';
              desenharNF();
              atualizar();
            }
            valor.focus();
          });
        }
      };
      const selecionar = (sel, attr, v) => $$(`${sel} .chip`, el).forEach(c => c.classList.toggle('ativo', c.dataset[attr] === v));
      const valor = campoMoeda($('#at-valor', el), valorInicial);
      valor.addEventListener('valor', () => { ajustarDivisao(); desenharNF(); atualizar(); });
      // valor a receber: vencimento + quando emitir a NF
      const aReceber = () => valor.obter() > 0 && (ed ? valor.obter() > (ed.pago || 0) : !r.pago);
      const desenharNF = () => {
        const area = $('#at-nf-area', el);
        if (aReceber()) {
          area.innerHTML = `<div class="rotulo-secao" style="margin-bottom:8px">Nota fiscal</div>
            <div class="segmentos" id="at-nf-seg">${[['agora', 'Emiti agora'], ['receb', 'Emitir no recebimento'], ['nao', 'Sem NF']]
              .map(([k, t]) => `<button type="button" data-nf="${k}" class="${r.nfModo === k ? 'ativo' : ''}">${t}</button>`).join('')}</div>`;
          $$('#at-nf-seg button', area).forEach(b => b.onclick = () => { r.nfModo = b.dataset.nf; desenharNF(); atualizar(); });
        } else {
          if (r.nfModo === 'receb') r.nfModo = 'agora';  // pago agora: a NF sai agora
          area.innerHTML = `<label class="interruptor"><input type="checkbox" id="at-nf" ${r.nfModo === 'agora' ? 'checked' : ''}><span class="trilho"></span><span><b>Emiti nota fiscal</b></span></label>`;
          $('#at-nf', area).onchange = e => { r.nfModo = e.target.checked ? 'agora' : 'nao'; atualizar(); };
        }
        $('#at-receber-bloco', el).hidden = !aReceber();
      };
      $('#at-venc', el).onchange = e => { r.vencimento = e.target.value; atualizar(); };
      $$('#at-venc-atalhos .chip', el).forEach(c => c.onclick = () => {
        r.vencimento = somarDias(r.data, Number(c.dataset.dias));
        $('#at-venc', el).value = r.vencimento; atualizar();
      });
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
        $$('#at-pago button', el).forEach(b => b.onclick = () => { r.pago = b.dataset.p === '1'; seg(); desenharNF(); atualizar(); });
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
        const nf = r.nfModo === 'agora';
        const c = await chamar('atendimento_calcular', r.data, v, nf, pags);
        const linhas = [`<div class="l"><span>Valor da consulta</span><span>${moeda(v)}</span></div>`];
        if (c.taxas) linhas.push(`<div class="l"><span>Taxa da maquininha</span><span>−${moeda(c.taxas)}</span></div>`);
        if (nf && v) linhas.push(`<div class="l"><span>ISS (${pct(c.aliq_iss)}%)</span><span>−${moeda(c.iss)}</span></div>`);
        if (r.nfModo === 'receb' && v) linhas.push(`<div class="l"><span>ISS</span><span>calculado quando a NF for emitida</span></div>`);
        if (!v) linhas.push(`<div class="l total"><span>Atendimento sem cobrança</span><span></span></div>`);
        else if (!c.pago && !ed) linhas.push(`<div class="l total ambar"><span>Fica a receber · vence ${dataBR(r.vencimento)}</span><span>${moeda(v)}</span></div>`);
        else if (ed && v > (ed.pago || 0)) linhas.push(`<div class="l total ambar"><span>Em aberto · vence ${dataBR(r.vencimento)}</span><span>${moeda(v - (ed.pago || 0))}</span></div>`);
        else {
          linhas.push(`<div class="l total verde"><span>Você recebe</span><span>${moeda(c.liquido)}</span></div>`);
          if (c.falta) linhas.push(`<div class="l" style="color:var(--atencao)"><span>Ainda falta receber</span><span>${moeda(c.falta)}</span></div>`);
        }
        $('#at-conta', el).innerHTML = linhas.join('');
      }, 80);
      r._valor = valor; r._pags = pagamentos; r._aReceber = aReceber;
      desenharNF();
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
      valor: v, nf: r.nfModo === 'agora', nf_no_recebimento: r.nfModo === 'receb',
      vencimento: r._aReceber() ? r.vencimento : null,
      obs: $('#at-obs', mm.el).value, pagamentos: r._pags(),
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
async function abrirAtendimento(id, focarBaixa = false) {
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
        <div><div class="rotulo">ISS${a.nf ? ` (${pct(a.aliq_iss)}%)` : ''}</div><div class="v">${a.nf ? moeda(a.pago ? a.valor_iss : 0) : a.nf_pendente ? 'NF a emitir' : 'Sem NF'}</div></div>
        <div><div class="rotulo">Você recebeu</div><div class="v" style="color:var(--sucesso)">${moeda(a.liquido)}</div></div>
      </div>
      ${a.falta ? `<div class="faixa ${a.vencido ? 'perigo' : 'alerta'}" style="margin-top:14px">${icone(a.vencido ? 'alerta' : 'ampulheta')}
        <span><b>${moeda(a.falta)}</b> a receber · vencimento <b>${dataBR(a.vencimento)}</b> (${esc(textoVencimento(a))})${a.nf_pendente ? ' · NF a emitir no recebimento' : ''}</span>
        <button class="btn-sec" id="d-venc">Alterar vencimento</button></div>` : ''}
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
          <div class="rotulo-secao">Dar baixa (registrar recebimento)</div>
          <div class="chips formas" id="d-formas">${formas.map(f => `<button type="button" class="chip" data-forma="${esc(f)}">${esc(f)}</button>`).join('')}</div>
          <div class="form" style="margin-top:14px;grid-template-columns:1fr 1fr auto;align-items:end">
            <div class="campo"><label>Valor recebido</label><input id="d-valor" style="text-align:right"></div>
            <div class="campo"><label>Data do recebimento</label><input type="date" id="d-data" value="${hojeISO()}" min="${a.data}" max="${hojeISO()}"></div>
            <button class="btn" id="d-registrar">${icone('ok')} Dar baixa</button>
          </div>
          ${!a.nf ? `<label class="interruptor" style="margin-top:14px"><input type="checkbox" id="d-nf" ${a.nf_pendente ? 'checked' : ''}><span class="trilho"></span>
            <span><b>Emiti a nota fiscal agora</b><br><span class="mudo pequeno">O ISS é calculado com a alíquota da data do recebimento.</span></span></label>` : ''}
          <div class="campo" id="d-novo-venc-campo" style="margin-top:14px;max-width:240px" hidden><label>Vencimento do restante</label>
            <input type="date" id="d-novo-venc" value="${a.vencimento > hojeISO() ? a.vencimento : somarDias(hojeISO(), 30)}"></div>
          </div>` : ''}`,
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
    v.addEventListener('valor', () => { $('#d-novo-venc-campo', el).hidden = !(v.obter() > 0 && v.obter() < a.falta); });
    $('#d-venc', el).onclick = () => {
      abrirModal({
        titulo: 'Alterar vencimento',
        corpo: `<div class="campo" style="max-width:220px"><label>Novo vencimento</label><input type="date" id="nv-data" value="${a.vencimento}"></div>`,
        botoes: [{ texto: 'Cancelar' }, { texto: 'Salvar', classe: 'btn', principal: true, acao: async mm => {
          await chamar('vencimento_alterar', a.id, $('#nv-data', mm.el).value);
          m.fechar(); aviso('Vencimento alterado'); abrirAtendimento(a.id); rota();
        } }],
      });
    };
    $$('#d-formas .chip', el).forEach(c => c.onclick = () => {
      forma = c.dataset.forma;
      $$('#d-formas .chip', el).forEach(x => x.classList.toggle('ativo', x === c));
    });
    if (focarBaixa) setTimeout(() => $('#d-novo', el)?.scrollIntoView({ block: 'nearest' }), 50);
    $('#d-registrar', el).onclick = async () => {
      try {
        if (!forma) throw new Error('Escolha a forma de pagamento.');
        const parcial = v.obter() < a.falta;
        await chamar('pagamento_registrar', a.id, {
          forma, valor: v.obter(), data: $('#d-data', el).value,
          emitir_nf: !!$('#d-nf', el)?.checked,
          novo_vencimento: parcial ? $('#d-novo-venc', el).value : null,
        });
        m.fechar(); aviso(parcial ? 'Recebimento parcial registrado' : 'Baixa registrada'); abrirAtendimento(a.id); rota();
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
    if (todos) return carregarContas();
    const { lista, resumo, a_receber_total } = await chamar('atendimentos_listar', ini, fim, atFiltro, atBusca);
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
  async function carregarContas() {
    const { lista, total } = await chamar('contas_a_receber', atBusca);
    $('#at-mesnav').hidden = true;
    $('#at-abas').innerHTML = `<button data-f="todos">Por mês</button>
      <button data-f="a_receber" class="ativo">A receber<span class="n">${total.qtd}</span></button>`;
    $$('#at-abas button').forEach(b => b.onclick = () => { atFiltro = b.dataset.f; carregar(); });
    const card = (ic, rot, val, sub, cor) => `<div class="card numero">${icone(ic)}<div><div class="valor" style="font-size:20px${cor ? ';color:' + cor : ''}">${val}</div><div class="rotulo">${rot}</div>${sub ? `<div class="sub">${sub}</div>` : ''}</div></div>`;
    $('#at-resumo').innerHTML =
      card('alerta', 'Vencidos', moeda(total.vencidos_valor), `${total.vencidos_qtd} atendimento(s)`, total.vencidos_qtd ? 'var(--perigo)' : '')
      + card('ampulheta', 'Vencem em até 7 dias', moeda(total.semana_valor), `${total.semana_qtd} atendimento(s)`)
      + card('dinheiro', 'Total em aberto', moeda(total.valor), `${total.qtd} atendimento(s)`);
    const el = $('#at-lista');
    if (!lista.length) {
      el.innerHTML = `<div class="card"><div class="vazio-grande">${icone('ok')}<h3>Nada a receber</h3><p>Todos os atendimentos estão pagos.</p></div></div>`;
      return;
    }
    const grupos = [['Vencidos', a => a.dias_vencimento < 0], ['Vencem hoje', a => a.dias_vencimento === 0],
                    ['Próximos 7 dias', a => a.dias_vencimento > 0 && a.dias_vencimento <= 7],
                    ['Mais adiante', a => a.dias_vencimento > 7 || a.dias_vencimento == null]];
    el.innerHTML = grupos.map(([titulo, f]) => {
      const itens = lista.filter(f);
      if (!itens.length) return '';
      return `<div class="dia"><h3><b ${titulo === 'Vencidos' ? 'style="color:var(--perigo)"' : ''}>${titulo}</b></h3>
          <span>${itens.length} · ${moeda(itens.reduce((t, a) => t + a.falta, 0))}</span></div>
        <div class="card"><div class="lista com-divisoria">${itens.map(a => `
          <div class="item" data-at="${a.id}">${avatar(a.paciente)}
            <div><div class="item-nome">${esc(a.paciente)}</div>
              <div class="item-info">Atendimento ${dataBR(a.data)}${descricaoAtendimento(a) ? ' · ' + descricaoAtendimento(a) : ''} · vencimento ${dataBR(a.vencimento)}</div></div>
            <div class="valor-lado"><b>${moeda(a.falta)}</b>${statusBadge(a)}</div>
            <button class="btn-sec" data-baixa="${a.id}" style="margin-left:12px">${icone('dinheiro')} Dar baixa</button></div>`).join('')}</div></div>`;
    }).join('');
    $$('[data-at]', el).forEach(i => i.onclick = e => { if (!e.target.closest('[data-baixa]')) abrirAtendimento(i.dataset.at); });
    $$('[data-baixa]', el).forEach(b => b.onclick = () => abrirAtendimento(b.dataset.baixa, true));
  }
  await carregar();
}

iniciar().catch(e => {
  document.body.innerHTML = `<div style="padding:40px;font-family:sans-serif"><h2>Não foi possível iniciar</h2><p>${esc(e.message)}</p></div>`;
});
