'use strict';
/* =====================================================================
   Contas a receber (menu próprio): filtros, ordenação e baixa
   ===================================================================== */
const filtroReceber = {
  situacao: 'todos', convenio: '', nf: '', de: '', ate: '', busca: '', ordem: 'venc_asc',
};

const SITUACOES = [
  ['todos', 'Todos'], ['vencidos', 'Vencidos'], ['hoje', 'Vencem hoje'],
  ['semana', 'Próximos 7 dias'], ['depois', 'Depois de 7 dias'],
];
const ORDENS = [
  ['venc_asc', 'Vencimento: mais antigo primeiro'], ['venc_desc', 'Vencimento: mais distante primeiro'],
  ['valor_desc', 'Valor: maior primeiro'], ['valor_asc', 'Valor: menor primeiro'],
  ['paciente', 'Paciente (A–Z)'], ['atend_asc', 'Data do atendimento: mais antiga'],
  ['atend_desc', 'Data do atendimento: mais recente'],
];

function situacaoDe(a) {
  const d = a.dias_vencimento;
  if (d == null) return 'depois';
  if (d < 0) return 'vencidos';
  if (d === 0) return 'hoje';
  if (d <= 7) return 'semana';
  return 'depois';
}

function aplicarFiltros(lista) {
  const f = filtroReceber;
  let r = lista.filter(a => {
    if (f.situacao !== 'todos' && situacaoDe(a) !== f.situacao) return false;
    if (f.convenio && (a.convenio || '') !== (f.convenio === '(sem)' ? '' : f.convenio)) return false;
    if (f.nf === 'pendente' && !a.nf_pendente) return false;
    if (f.nf === 'emitida' && !a.nf) return false;
    if (f.nf === 'sem' && (a.nf || a.nf_pendente)) return false;
    if (f.de && (a.vencimento || '') < f.de) return false;
    if (f.ate && (a.vencimento || '9999') > f.ate) return false;
    return true;
  });
  const cmp = {
    venc_asc: (x, y) => (x.vencimento || '9999').localeCompare(y.vencimento || '9999'),
    venc_desc: (x, y) => (y.vencimento || '').localeCompare(x.vencimento || ''),
    valor_desc: (x, y) => y.falta - x.falta,
    valor_asc: (x, y) => x.falta - y.falta,
    paciente: (x, y) => x.paciente.localeCompare(y.paciente, 'pt-BR'),
    atend_asc: (x, y) => x.data.localeCompare(y.data),
    atend_desc: (x, y) => y.data.localeCompare(x.data),
  }[f.ordem];
  return r.sort((x, y) => cmp(x, y) || x.paciente.localeCompare(y.paciente, 'pt-BR'));
}

async function paginaReceber() {
  const f = filtroReceber;
  $('#conteudo').innerHTML = `
    <div class="pagina">
      <div class="cabecalho">
        <div><h1>Contas a receber</h1><p class="mudo">Valores em aberto dos atendimentos</p></div>
        <button class="btn" id="cr-novo">${icone('mais')} Novo atendimento</button>
      </div>
      <div class="grade-4" id="cr-cards" style="margin-bottom:20px"></div>
      <div class="card" style="margin-bottom:16px"><div class="card-corpo" style="padding:16px 18px">
        <div class="barra" style="margin-bottom:12px">
          <div class="busca-pequena">${icone('busca')}<input id="cr-busca" placeholder="Buscar paciente, tipo, convênio" value="${esc(f.busca)}"></div>
          <div class="abas" id="cr-sit"></div>
        </div>
        <div class="filtros">
          <div class="campo"><label>Convênio</label><select id="cr-conv"></select></div>
          <div class="campo"><label>Nota fiscal</label><select id="cr-nf">
            ${[['', 'Todas'], ['pendente', 'NF a emitir'], ['emitida', 'NF emitida'], ['sem', 'Sem NF']]
              .map(([v, t]) => `<option value="${v}" ${f.nf === v ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
          <div class="campo"><label>Vencimento de</label><input type="date" id="cr-de" value="${f.de}"></div>
          <div class="campo"><label>até</label><input type="date" id="cr-ate" value="${f.ate}"></div>
          <div class="campo"><label>Ordenar por</label><select id="cr-ordem">
            ${ORDENS.map(([v, t]) => `<option value="${v}" ${f.ordem === v ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
          <button class="btn-fantasma" id="cr-limpar" style="align-self:end">${icone('fechar')} Limpar filtros</button>
        </div>
      </div></div>
      <div id="cr-lista"></div>
    </div>`;
  $('#cr-novo').onclick = () => formAtendimento();
  let dados = { lista: [], total: {} };

  const desenharSituacao = () => {
    const cont = s => s === 'todos' ? dados.lista.length : dados.lista.filter(a => situacaoDe(a) === s).length;
    $('#cr-sit').innerHTML = SITUACOES.map(([v, t]) => `<button data-s="${v}" class="${f.situacao === v ? 'ativo' : ''}">${t}<span class="n">${cont(v)}</span></button>`).join('');
    $$('#cr-sit button').forEach(b => b.onclick = () => { f.situacao = b.dataset.s; desenhar(); });
  };

  function desenhar() {
    desenharSituacao();
    const lista = aplicarFiltros(dados.lista);
    const t = dados.total;
    const card = (sit, ic, rot, val, sub, cor) => `<button class="card numero cartao-filtro ${f.situacao === sit ? 'ativo' : ''}" data-sit="${sit}">${icone(ic)}
      <div style="text-align:left"><div class="valor" style="font-size:20px${cor ? ';color:' + cor : ''}">${val}</div><div class="rotulo">${rot}</div><div class="sub">${sub}</div></div></button>`;
    const soma = s => dados.lista.filter(a => situacaoDe(a) === s);
    const hoje = soma('hoje');
    $('#cr-cards').innerHTML =
      card('vencidos', 'alerta', 'Vencidos', moeda(t.vencidos_valor), `${t.vencidos_qtd} em aberto`, t.vencidos_qtd ? 'var(--perigo)' : '')
      + card('hoje', 'relogio', 'Vencem hoje', moeda(hoje.reduce((x, a) => x + a.falta, 0)), `${hoje.length} em aberto`)
      + card('semana', 'ampulheta', 'Próximos 7 dias', moeda(soma('semana').reduce((x, a) => x + a.falta, 0)), `${soma('semana').length} em aberto`)
      + card('todos', 'dinheiro', 'Total em aberto', moeda(t.valor), `${t.qtd} em aberto`);
    $$('#cr-cards [data-sit]').forEach(b => b.onclick = () => { f.situacao = b.dataset.sit; desenhar(); });

    const el = $('#cr-lista');
    if (!dados.lista.length) {
      el.innerHTML = `<div class="card"><div class="vazio-grande">${icone('ok')}<h3>Nada a receber</h3><p>Todos os atendimentos estão pagos.</p></div></div>`;
      return;
    }
    if (!lista.length) {
      el.innerHTML = `<div class="card"><div class="vazio-grande">${icone('busca')}<h3>Nada com esses filtros</h3><p>Ajuste ou limpe os filtros.</p></div></div>`;
      return;
    }
    el.innerHTML = `
      <div class="dia"><h3><b>${lista.length}</b> ${lista.length === 1 ? 'valor em aberto' : 'valores em aberto'}${lista.length !== dados.lista.length ? ' (filtrados)' : ''}</h3>
        <span>Total: <b>${moeda(lista.reduce((x, a) => x + a.falta, 0))}</b></span></div>
      <div class="card"><table class="tabela-receber">
        <thead><tr><th>Paciente</th><th>Atendimento</th><th>Vencimento</th><th class="num">Em aberto</th><th></th></tr></thead>
        <tbody>${lista.map(a => `
          <tr data-at="${a.id}" class="${a.vencido ? 'vencido' : ''}">
            <td><div style="display:flex;align-items:center;gap:12px">${avatar(a.paciente)}<div><div class="item-nome">${esc(a.paciente)}</div>
              <div class="item-info">${a.nf_pendente ? '<span class="etiqueta amarela">NF a emitir</span>' : a.nf ? '<span class="etiqueta cinza">NF emitida</span>' : ''}</div></div></div></td>
            <td><div>${dataBR(a.data)}</div><div class="mudo pequeno">${descricaoAtendimento(a) || 'Consulta'}</div></td>
            <td><div>${dataBR(a.vencimento)}</div><div class="pequeno" style="color:${a.vencido ? 'var(--perigo)' : a.dias_vencimento === 0 ? 'var(--atencao)' : 'var(--texto-2)'}">${esc(textoVencimento(a))}</div></td>
            <td class="num"><b>${moeda(a.falta)}</b>${a.pago ? `<div class="mudo pequeno">de ${moeda(a.valor)}</div>` : ''}</td>
            <td class="acoes"><button class="btn-sec" data-baixa="${a.id}">${icone('dinheiro')} Dar baixa</button></td>
          </tr>`).join('')}</tbody></table></div>`;
    $$('#cr-lista tr[data-at]').forEach(tr => tr.onclick = e => {
      if (e.target.closest('[data-baixa]')) return;
      abrirAtendimento(tr.dataset.at);
    });
    $$('#cr-lista [data-baixa]').forEach(b => b.onclick = () => abrirAtendimento(b.dataset.baixa, true));
  }

  async function carregar() {
    dados = await chamar('contas_a_receber', f.busca);
    const convs = [...new Set(dados.lista.map(a => a.convenio || '(sem)'))].sort();
    if (f.convenio && !convs.includes(f.convenio)) convs.push(f.convenio);
    $('#cr-conv').innerHTML = `<option value="">Todos</option>` + convs.map(c => `<option ${f.convenio === c ? 'selected' : ''}>${esc(c)}</option>`).join('');
    desenhar();
  }

  $('#cr-busca').addEventListener('input', debounce(e => { f.busca = e.target.value; carregar(); }, 150));
  $('#cr-conv').onchange = e => { f.convenio = e.target.value; desenhar(); };
  $('#cr-nf').onchange = e => { f.nf = e.target.value; desenhar(); };
  $('#cr-de').onchange = e => { f.de = e.target.value; desenhar(); };
  $('#cr-ate').onchange = e => { f.ate = e.target.value; desenhar(); };
  $('#cr-ordem').onchange = e => { f.ordem = e.target.value; desenhar(); };
  $('#cr-limpar').onclick = () => {
    Object.assign(f, { situacao: 'todos', convenio: '', nf: '', de: '', ate: '', busca: '', ordem: 'venc_asc' });
    paginaReceber();
  };
  await carregar();
}

/* contador de vencidos no menu */
async function atualizarSeloReceber() {
  try {
    const t = (await chamar('contas_a_receber', '')).total;
    const s = $('#selo-receber');
    s.textContent = t.vencidos_qtd || '';
    s.hidden = !t.vencidos_qtd;
    s.title = t.vencidos_qtd ? `${t.vencidos_qtd} vencido(s)` : '';
  } catch { }
}
