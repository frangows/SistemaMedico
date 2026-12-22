'use strict';

/* =====================================================================
   Ponte com o Python
   ===================================================================== */
const DEV = new URLSearchParams(location.search).has('dev');

function apiPronta() {
  if (DEV || (window.pywebview && window.pywebview.api)) return Promise.resolve();
  return new Promise(r => window.addEventListener('pywebviewready', r, { once: true }));
}

async function chamar(metodo, ...args) {
  await apiPronta();
  let r;
  if (DEV) {
    r = await (await fetch('/api/' + metodo, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(args),
    })).json();
  } else {
    r = await window.pywebview.api[metodo](...args);
  }
  if (!r.ok) {
    const e = new Error(r.erro);
    e.tipo = r.tipo; e.dados = r.dados;
    if (r.tipo === 'bloqueado') bloquear(false);
    throw e;
  }
  return r.dados;
}

/* =====================================================================
   Utilidades
   ===================================================================== */
const $ = (sel, raiz = document) => raiz.querySelector(sel);
const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const digitos = s => String(s ?? '').replace(/\D/g, '');
const MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
const SEMANA = ['domingo', 'segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado'];

function hojeISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function dataBR(iso) {
  if (!iso) return '';
  const [a, m, d] = iso.slice(0, 10).split('-');
  return `${d}/${m}/${a}`;
}
function dataExtenso(iso) {
  const [a, m, d] = iso.split('-').map(Number);
  const dt = new Date(a, m - 1, d);
  return `${SEMANA[dt.getDay()]}, ${d} de ${MESES[m - 1]}`;
}
function relativo(dataHora) {
  const [d, h = '00:00:00'] = dataHora.split(' ');
  const [a, m, di] = d.split('-').map(Number);
  const [hh, mm] = h.split(':').map(Number);
  const dt = new Date(a, m - 1, di, hh, mm);
  const dias = Math.floor((new Date().setHours(0, 0, 0, 0) - new Date(a, m - 1, di).getTime()) / 864e5);
  const hora = `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`;
  if (dias <= 0) return `hoje às ${hora}`;
  if (dias === 1) return `ontem às ${hora}`;
  if (dias < 7) return `há ${dias} dias`;
  return `${dataBR(d)}`;
}
function fmtTel(t) {
  const d = digitos(t);
  if (d.length === 11) return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
  if (d.length === 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
  return t || '';
}
function fmtCPF(c) {
  const d = digitos(c);
  return d.length === 11 ? `${d.slice(0, 3)}.${d.slice(3, 6)}.${d.slice(6, 9)}-${d.slice(9)}` : (c || '');
}
function pct(fracao) {
  return (Math.round(fracao * 10000) / 100).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function lerNumero(txt) {
  const n = parseFloat(String(txt).replace(/\./g, '').replace(',', '.'));
  return isNaN(n) ? null : n;
}
function iniciais(nome) {
  const p = (nome || '').trim().split(/\s+/).filter(x => x.length > 2 || x === x.toUpperCase());
  const ps = p.length ? p : (nome || '?').split(/\s+/);
  return ((ps[0] || '?')[0] + (ps.length > 1 ? ps[ps.length - 1][0] : '')).toUpperCase();
}
function corAvatar(nome) {
  let h = 0;
  for (const c of nome || '') h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return 'c' + (h % 6 || '');
}
function avatar(nome, grande = false) {
  return `<span class="avatar ${corAvatar(nome)} ${grande ? 'g' : ''}">${esc(iniciais(nome))}</span>`;
}
function idadeTxt(p) {
  return p.idade == null ? '' : `${p.idade} ${p.idade === 1 ? 'ano' : 'anos'}`;
}
function mascarar(input, tipo) {
  input.addEventListener('input', () => {
    const d = digitos(input.value);
    let v = d;
    if (tipo === 'tel') {
      const x = d.slice(0, 11);
      if (x.length > 10) v = `(${x.slice(0, 2)}) ${x.slice(2, 7)}-${x.slice(7)}`;
      else if (x.length > 6) v = `(${x.slice(0, 2)}) ${x.slice(2, 6)}-${x.slice(6)}`;
      else if (x.length > 2) v = `(${x.slice(0, 2)}) ${x.slice(2)}`;
      else if (x.length) v = `(${x}`;
    } else if (tipo === 'cpf') {
      const x = d.slice(0, 11);
      v = x.replace(/(\d{3})(\d)/, '$1.$2').replace(/(\d{3})(\d)/, '$1.$2').replace(/(\d{3})(\d{1,2})$/, '$1-$2');
    } else if (tipo === 'pin') {
      v = d.slice(0, 8);
    } else if (tipo === 'chave') {
      const x = input.value.toUpperCase().replace(/[^A-HJ-NP-Z2-9]/g, '').slice(0, 20);
      v = x.replace(/(.{4})(?=.)/g, '$1-');
    }
    input.value = v;
  });
}
function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}
async function copiar(texto) {
  try { await navigator.clipboard.writeText(texto); }
  catch {
    const t = document.createElement('textarea');
    t.value = texto; document.body.appendChild(t); t.select();
    document.execCommand('copy'); t.remove();
  }
  aviso('Copiado');
}
function imprimirChave(chave) {
  $('#impressao').innerHTML = `
    <h1 style="font-size:22px">Chave de recuperação do sistema do consultório</h1>
    <p style="margin:12px 0 24px">${esc(estado.tratamento || '')} ${esc(estado.medica || '')}${estado.consultorio ? ' — ' + esc(estado.consultorio) : ''}</p>
    <div class="chave-caixa">${esc(chave)}</div>
    <p style="margin-top:24px">Guarde esta folha em local seguro. Ela é necessária para:</p>
    <ul><li>restaurar os dados em outro computador (troca ou defeito);</li><li>criar um novo PIN, se esquecer o atual.</li></ul>
    <p style="margin-top:24px;color:#666">Impresso em ${dataBR(hojeISO())}</p>`;
  window.print();
}

/* =====================================================================
   Avisos (toast) e modais
   ===================================================================== */
function aviso(msg, { acao, fn, erro = false, tempo = 5000 } = {}) {
  const caixa = $('#avisos');
  while (caixa.children.length >= 2) caixa.firstElementChild.remove();
  const el = document.createElement('div');
  el.className = 'aviso' + (erro ? ' erro' : '');
  el.innerHTML = `${icone(erro ? 'alerta' : 'ok')}<span>${esc(msg)}</span>${acao ? `<button>${esc(acao)}</button>` : ''}`;
  $('#avisos').appendChild(el);
  const sair = () => el.remove();
  if (acao) $('button', el).onclick = () => { sair(); fn(); };
  setTimeout(sair, tempo);
}
const erroAviso = e => aviso(e.message || String(e), { erro: true });

function abrirModal({ titulo, corpo, botoes = [], largo = false, aoAbrir }) {
  const fundo = document.createElement('div');
  fundo.className = 'fundo-modal';
  fundo.innerHTML = `
    <div class="modal ${largo ? 'largo' : ''}" role="dialog" aria-modal="true">
      <div class="modal-topo"><h2>${esc(titulo)}</h2>
        <button class="btn-fantasma btn-icone" data-fechar title="Fechar">${icone('fechar')}</button></div>
      <div class="modal-corpo">${corpo}<div class="erro-msg" data-erro></div></div>
      <div class="modal-rodape"></div>
    </div>`;
  const rodape = $('.modal-rodape', fundo);
  const fechar = () => { fundo.remove(); document.removeEventListener('keydown', tecla); };
  const erroEl = $('[data-erro]', fundo);
  const ctx = { el: fundo, fechar, erro: m => { erroEl.textContent = m || ''; } };
  botoes.forEach(b => {
    const bt = document.createElement('button');
    bt.className = b.classe || 'btn-sec';
    bt.innerHTML = b.texto;
    if (b.principal) bt.dataset.principal = '1';
    bt.onclick = async () => {
      if (!b.acao) return fechar();
      bt.disabled = true;
      try {
        ctx.erro('');
        const r = await b.acao(ctx);
        if (r !== false) fechar();
      } catch (e) { ctx.erro(e.message); }
      finally { bt.disabled = false; }
    };
    rodape.appendChild(bt);
  });
  if (!botoes.length) rodape.remove();
  $('[data-fechar]', fundo).onclick = fechar;
  fundo.addEventListener('mousedown', e => { if (e.target === fundo) fechar(); });
  function tecla(e) {
    if ($('#modais').lastElementChild !== fundo) return;
    if (e.key === 'Escape') fechar();
    if (e.key === 'Enter' && e.target.tagName !== 'TEXTAREA' && e.target.tagName !== 'BUTTON') {
      const p = $('[data-principal]', fundo);
      if (p) { e.preventDefault(); p.click(); }
    }
  }
  document.addEventListener('keydown', tecla);
  $('#modais').appendChild(fundo);
  if (aoAbrir) aoAbrir(ctx);
  const foco = $('input:not([type=checkbox]), select, textarea', fundo);
  if (foco) setTimeout(() => foco.focus(), 30);
  return ctx;
}

function confirmar(titulo, texto, { ok = 'Confirmar', perigo = false } = {}) {
  return new Promise(res => {
    const m = abrirModal({
      titulo, corpo: `<p class="mudo">${texto}</p>`,
      botoes: [
        { texto: 'Cancelar', acao: () => res(false) },
        { texto: ok, classe: perigo ? 'btn-perigo' : 'btn', principal: true, acao: () => res(true) },
      ],
    });
    $('[data-fechar]', m.el).addEventListener('click', () => res(false));
  });
}

/* =====================================================================
   Inicialização, bloqueio e rotas
   ===================================================================== */
let estado = {};
let ultimoUso = Date.now();

async function iniciar() {
  aplicarIcones();
  estado = await chamar('estado');
  if (estado.modo_dev) {
    document.body.classList.add('modo-dev');
    $('#faixa-dev-versao').textContent = 'v' + estado.versao;
    document.title = '[DEV] ' + document.title;
  }
  if (!estado.configurado) return assistente();
  if (!estado.liberado) return telaPin();
  entrar();
}

function entrar() {
  $('#tela-cheia').hidden = true;
  $('#app').hidden = false;
  $('#marca-nome').textContent = estado.consultorio || 'Consultório';
  $('#marca-sub').textContent = [estado.tratamento, (estado.medica || '').split(' ')[0]].filter(Boolean).join(' ');
  ultimoUso = Date.now();
  if (!location.hash || location.hash === '#') location.hash = '#/inicio';
  else rota();
  atualizarStatusBackup();
  if (estado.atualizado_de) {
    aviso(`Sistema atualizado para a versão ${estado.versao}`, { tempo: 8000 });
    estado.atualizado_de = '';
  }
  setTimeout(() => verificarAtualizacao(false), 2500);
}
// confere de tempos em tempos (no servidor: a cada 6 h; no modo desenvolvedor, a cada 10 min)
setInterval(() => { if (!$('#app').hidden) verificarAtualizacao(false); }, 10 * 60000);

async function bloquear(avisarServidor = true) {
  if (avisarServidor) try { await chamar('bloquear'); } catch { }
  $('#modais').innerHTML = '';
  $('#avisos').innerHTML = '';
  $('#app').hidden = true;
  telaPin();
}

['mousemove', 'keydown', 'mousedown', 'wheel'].forEach(ev =>
  document.addEventListener(ev, () => { ultimoUso = Date.now(); }, { passive: true }));
setInterval(() => {
  const min = estado.bloqueio_minutos;
  if (min && !$('#app').hidden && Date.now() - ultimoUso > min * 60000) bloquear();
}, 20000);

$('#btn-bloquear').onclick = () => bloquear();
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && !$('#app').hidden) {
    e.preventDefault();
    if (location.hash !== '#/inicio') location.hash = '#/inicio';
    setTimeout(() => $('#busca-inicio')?.focus(), 50);
  }
});

window.addEventListener('hashchange', rota);
async function rota() {
  if ($('#app').hidden) return;
  const h = location.hash.replace(/^#\//, '');
  const [pag, arg] = h.split('/');
  atualizarSeloReceber();
  $$('.menu a').forEach(a => a.classList.toggle('ativo',
    a.dataset.rota === pag || (pag === 'paciente' && a.dataset.rota === 'pacientes')));
  const conteudo = $('#conteudo');
  conteudo.scrollTop = 0;
  try {
    if (pag === 'pacientes') await paginaPacientes();
    else if (pag === 'atendimentos') await paginaAtendimentos();
    else if (pag === 'receber') await paginaReceber();
    else if (pag === 'paciente') await paginaFicha(Number(arg));
    else if (pag === 'config') await paginaConfig(arg);
    else await paginaInicio();
  } catch (e) {
    if (e.tipo !== 'bloqueado') conteudo.innerHTML = `<div class="pagina"><div class="faixa perigo">${icone('alerta')}${esc(e.message)}</div></div>`;
  }
}

async function atualizarStatusBackup(status) {
  try {
    const s = status || await chamar('backup_status');
    const el = $('#status-backup');
    const txt = { ok: s.nuvem === 'na_nuvem' ? 'Backup na nuvem' : 'Backup em dia', enviando: 'Enviando backup…', alerta: 'Verificar backup' }[s.nivel];
    el.className = 'status-backup ' + s.nivel;
    el.title = s.mensagem;
    el.innerHTML = `${icone(s.nivel === 'alerta' ? 'alerta' : s.nivel === 'enviando' ? 'relogio' : 'nuvem')}<span>${esc(txt)}</span>`;
  } catch { }
}
setInterval(() => { if (!$('#app').hidden) atualizarStatusBackup(); }, 60000);

/* =====================================================================
   PIN
   ===================================================================== */
function telaPin() {
  const tam = estado.pin_tamanho || 4;
  const tela = $('#tela-cheia');
  tela.hidden = false;
  const nome = [estado.tratamento, (estado.medica || '').split(' ')[0]].filter(Boolean).join(' ');
  tela.innerHTML = `
    <div class="cartao-central" style="width:400px;text-align:center">
      <div style="display:flex;justify-content:center;margin-bottom:14px">${avatar(estado.medica || 'C', true)}</div>
      <h1 style="font-size:22px">Olá${nome ? ', ' + esc(nome) : ''}</h1>
      <p class="mudo">Digite seu PIN para entrar</p>
      <div class="pin-bolinhas">${'<span></span>'.repeat(tam)}</div>
      <div class="erro-msg" id="pin-erro" style="text-align:center"></div>
      <div class="teclado">
        ${[1, 2, 3, 4, 5, 6, 7, 8, 9].map(n => `<button data-n="${n}">${n}</button>`).join('')}
        <button class="sem-borda" id="esqueci">Esqueci</button>
        <button data-n="0">0</button>
        <button class="sem-borda" id="apagar" title="Apagar">${icone('apagar')}</button>
      </div>
    </div>`;
  let pin = '';
  const bolas = $$('.pin-bolinhas span', tela);
  const desenhar = () => bolas.forEach((b, i) => b.classList.toggle('cheia', i < pin.length));
  const tentar = async () => {
    try {
      await chamar('desbloquear', pin);
      document.removeEventListener('keydown', teclado);
      estado = await chamar('estado');
      entrar();
    } catch (e) {
      $('#pin-erro').textContent = e.message;
      const c = $('.pin-bolinhas', tela);
      c.classList.remove('tremer'); void c.offsetWidth; c.classList.add('tremer');
      pin = ''; desenhar();
    }
  };
  const digitar = n => {
    if (pin.length >= tam) return;
    pin += n; desenhar(); $('#pin-erro').textContent = '';
    if (pin.length === tam) setTimeout(tentar, 120);
  };
  $$('[data-n]', tela).forEach(b => b.onclick = () => digitar(b.dataset.n));
  $('#apagar').onclick = () => { pin = pin.slice(0, -1); desenhar(); };
  $('#esqueci').onclick = esqueciPin;
  function teclado(e) {
    if ($('#tela-cheia').hidden || $('#modais').children.length) return;
    if (/^\d$/.test(e.key)) digitar(e.key);
    else if (e.key === 'Backspace') { pin = pin.slice(0, -1); desenhar(); }
  }
  document.addEventListener('keydown', teclado);
}

function esqueciPin() {
  abrirModal({
    titulo: 'Esqueci o PIN',
    corpo: `
      <p class="mudo" style="margin-bottom:16px">Use a <b>chave de recuperação</b> que você imprimiu ou guardou na configuração inicial para criar um PIN novo.</p>
      <div class="pilha" style="gap:14px">
        <div class="campo"><label>Chave de recuperação</label><input id="r-chave" placeholder="XXXX-XXXX-XXXX-XXXX-XXXX" style="font-family:Consolas,monospace;letter-spacing:1px"></div>
        <div class="campo"><label>Novo PIN (4 a 8 números)</label><input id="r-pin" type="password" inputmode="numeric" class="campo-pin"></div>
      </div>`,
    aoAbrir: m => { mascarar($('#r-chave', m.el), 'chave'); mascarar($('#r-pin', m.el), 'pin'); },
    botoes: [
      { texto: 'Cancelar' },
      {
        texto: 'Criar novo PIN', classe: 'btn', principal: true, acao: async m => {
          await chamar('pin_redefinir', $('#r-chave', m.el).value, $('#r-pin', m.el).value);
          estado = await chamar('estado');
          aviso('PIN alterado');
          entrar();
        },
      },
    ],
  });
}

/* =====================================================================
   Assistente de primeiro uso
   ===================================================================== */
async function assistente() {
  const dados = await chamar('assistente_dados');
  const tela = $('#tela-cheia');
  tela.hidden = false;
  const r = {
    tratamento: 'Dra.', medica: '', consultorio: '', pin: '', pin2: '',
    pasta: dados.nuvens[0]?.caminho ?? null, subpasta: dados.subpasta_padrao, guardou: false,
    taxas: Object.fromEntries(dados.taxas.map(t => [t.forma, pct(t.percentual)])),
    emite_nf: true, iss: pct(dados.iss),
  };
  const TOTAL = 6;
  let passo = 0;

  const PASSOS = [
    // 0 — boas-vindas
    () => ({
      titulo: 'Bem-vinda ao seu consultório', texto: 'Vamos deixar tudo pronto em poucos minutos. Primeiro, como você prefere ser chamada?',
      corpo: `
        <div class="form">
          <div class="campo"><label>Tratamento</label>
            <select id="a-trat">${['Dra.', 'Dr.', ''].map(t => `<option value="${t}" ${r.tratamento === t ? 'selected' : ''}>${t || '(nenhum)'}</option>`).join('')}</select></div>
          <div class="campo"><label>Seu nome</label><input id="a-medica" value="${esc(r.medica)}" placeholder="Ex.: Ana Paula Souza"></div>
          <div class="campo inteiro"><label>Nome do consultório <span class="fraco">(opcional)</span></label><input id="a-cons" value="${esc(r.consultorio)}" placeholder="Ex.: Consultório Dra. Ana"></div>
        </div>
        <button class="btn-fantasma" id="a-restaurar" style="margin-top:22px;padding-left:0">${icone('restaurar')} Já uso este sistema em outro computador</button>`,
      montar: () => { $('#a-restaurar').onclick = assistenteRestaurar; },
      validar: () => {
        r.tratamento = $('#a-trat').value; r.medica = $('#a-medica').value.trim(); r.consultorio = $('#a-cons').value.trim();
        if (r.medica.length < 2) throw new Error('Informe seu nome.');
      },
    }),
    // 1 — PIN
    () => ({
      titulo: 'Crie seu PIN', texto: 'O PIN protege os dados dos pacientes. Ele será pedido ao abrir o sistema e depois de alguns minutos sem uso.',
      corpo: `
        <div class="form">
          <div class="campo"><label>PIN (4 a 8 números)</label><input id="a-pin" type="password" inputmode="numeric" class="campo-pin" value="${esc(r.pin)}"></div>
          <div class="campo"><label>Repita o PIN</label><input id="a-pin2" type="password" inputmode="numeric" class="campo-pin" value="${esc(r.pin2)}"></div>
        </div>`,
      montar: () => { mascarar($('#a-pin'), 'pin'); mascarar($('#a-pin2'), 'pin'); },
      validar: () => {
        r.pin = $('#a-pin').value; r.pin2 = $('#a-pin2').value;
        if (r.pin.length < 4) throw new Error('O PIN precisa ter pelo menos 4 números.');
        if (r.pin !== r.pin2) throw new Error('Os dois PINs estão diferentes.');
      },
    }),
    // 2 — backup
    () => ({
      titulo: 'Onde guardar o backup?', texto: 'Uma cópia protegida dos dados é salva automaticamente todos os dias. Guardando na nuvem, nada se perde se o computador quebrar.',
      corpo: `
        <div class="opcoes" id="a-opcoes">
          ${dados.nuvens.map(n => `<button class="opcao" data-pasta="${esc(n.caminho)}">${icone('nuvem')}<span><b>${esc(n.nome)}</b><small>${esc(n.caminho)}</small></span></button>`).join('')}
          <button class="opcao" data-escolher>${icone('pasta')}<span><b>Escolher outra pasta…</b><small id="a-outra">${r.pasta && !dados.nuvens.some(n => n.caminho === r.pasta) ? esc(r.pasta) : 'Google Drive, pendrive ou outra pasta'}</small></span></button>
          <button class="opcao" data-pasta="">${icone('alerta')}<span><b>Agora não</b><small>Só neste computador (não recomendado)</small></span></button>
        </div>
        <div class="campo" id="a-sub-campo" style="margin-top:16px;max-width:340px"><label>Nome da subpasta</label>
          <input id="a-sub" value="${esc(r.subpasta)}"><span class="ajuda">Criada dentro da pasta escolhida.</span></div>`,
      montar: () => {
        const marcar = () => $$('#a-opcoes .opcao').forEach(o => o.classList.toggle('ativo',
          o.dataset.escolher !== undefined ? (r.pasta && !dados.nuvens.some(n => n.caminho === r.pasta)) : o.dataset.pasta === (r.pasta ?? '')));
        $$('#a-opcoes [data-pasta]').forEach(o => o.onclick = () => { r.pasta = o.dataset.pasta; marcar(); });
        $('#a-opcoes [data-escolher]').onclick = async () => {
          const p = await chamar('escolher_pasta');
          if (p) { r.pasta = p; $('#a-outra').textContent = p; marcar(); }
        };
        if (r.pasta === null) r.pasta = '';
        marcar();
        const vis = () => { $('#a-sub-campo').hidden = !r.pasta; };
        $('#a-opcoes').addEventListener('click', () => setTimeout(vis));
        vis();
      },
      validar: () => {
        r.subpasta = $('#a-sub').value.trim() || dados.subpasta_padrao;
        if (/[\\/:*?"<>|]/.test(r.subpasta)) throw new Error('O nome da subpasta não pode ter \\ / : * ? " < > |');
      },
    }),
    // 3 — chave
    () => ({
      titulo: 'Sua chave de recuperação', texto: 'Com ela você recupera os dados em outro computador e cria um PIN novo se esquecer o atual. Imprima ou anote e guarde em local seguro, longe do computador.',
      corpo: `
        <div class="chave-caixa">${esc(dados.chave)}</div>
        <div class="linha-acoes" style="justify-content:center">
          <button class="btn-sec" id="a-imprimir">${icone('impressora')} Imprimir</button>
          <button class="btn-sec" id="a-copiar">${icone('copiar')} Copiar</button>
        </div>
        <label class="marcar"><input type="checkbox" id="a-guardou" ${r.guardou ? 'checked' : ''}><span>Guardei minha chave de recuperação em um lugar seguro</span></label>`,
      montar: () => {
        $('#a-imprimir').onclick = () => { estado = { ...estado, medica: r.medica, tratamento: r.tratamento, consultorio: r.consultorio }; imprimirChave(dados.chave); };
        $('#a-copiar').onclick = () => copiar(dados.chave);
      },
      validar: () => {
        r.guardou = $('#a-guardou').checked;
        if (!r.guardou) throw new Error('Confirme que guardou a chave para continuar.');
      },
    }),
    // 4 — maquininha
    () => ({
      titulo: 'Taxas da maquininha', texto: 'Confira quanto a maquininha cobra em cada forma de pagamento. Elas são descontadas automaticamente para calcular quanto você realmente recebe.',
      corpo: `<div class="taxas">${Object.entries(r.taxas).map(([f, v]) => `
          <div class="taxa"><span>${esc(f)}</span><div class="sufixo"><input data-forma="${esc(f)}" value="${esc(v)}" inputmode="decimal"><span>%</span></div></div>`).join('')}</div>
        <p class="mudo pequeno" style="margin-top:16px">Quando a maquininha mudar as taxas, é só atualizar em Configurações.</p>`,
      validar: () => {
        $$('[data-forma]').forEach(i => {
          const n = lerNumero(i.value);
          if (n == null || n < 0 || n >= 100) throw new Error(`Taxa inválida em ${i.dataset.forma}.`);
          r.taxas[i.dataset.forma] = i.value;
        });
      },
    }),
    // 5 — nota fiscal
    () => ({
      titulo: 'Nota fiscal', texto: 'Quando você emite nota fiscal de serviço, o ISS é descontado do valor recebido.',
      corpo: `
        <label class="interruptor"><input type="checkbox" id="a-nf" ${r.emite_nf ? 'checked' : ''}><span class="trilho"></span>
          <span><b>Emito nota fiscal de serviço</b><br><span class="mudo pequeno">Você escolhe em cada atendimento se emitiu ou não.</span></span></label>
        <div class="campo" id="a-iss-campo" style="margin-top:20px;max-width:220px"><label>Alíquota do ISS</label>
          <div class="sufixo"><input id="a-iss" value="${esc(r.iss)}" inputmode="decimal"><span>%</span></div>
          <span class="ajuda">Confirme com sua contabilidade.</span></div>`,
      montar: () => {
        const f = () => { $('#a-iss-campo').hidden = !$('#a-nf').checked; };
        $('#a-nf').onchange = f; f();
      },
      validar: () => {
        r.emite_nf = $('#a-nf').checked; r.iss = $('#a-iss').value;
        const n = lerNumero(r.iss);
        if (r.emite_nf && (n == null || n < 0 || n > 20)) throw new Error('Alíquota de ISS inválida.');
      },
    }),
    // 6 — pronto
    () => ({
      titulo: 'Tudo pronto!', texto: 'Confira o resumo. Você pode mudar qualquer item depois, em Configurações.',
      corpo: `
        <div class="lista">
          ${[['pessoa', 'Nome', `${r.tratamento} ${r.medica}`], ['predio', 'Consultório', r.consultorio || '—'],
          ['cadeado', 'PIN', `${r.pin.length} números`],
          ['nuvem', 'Backup', r.pasta ? `${r.pasta}\\${r.subpasta}` : 'Só neste computador'], ['chave', 'Chave de recuperação', 'Guardada'],
          ['recibo', 'Nota fiscal', r.emite_nf ? `Sim — ISS ${r.iss}%` : 'Não emito']]
          .map(([i, a, b]) => `<div class="item" style="cursor:default">${icone(i)}<span class="mudo" style="width:170px">${a}</span><b style="word-break:break-all">${esc(b)}</b></div>`).join('')}
        </div>`,
      validar: () => { },
    }),
  ];

  function desenhar() {
    const p = PASSOS[passo]();
    tela.innerHTML = `
      <div class="cartao-central largo">
        <div class="passos">${Array.from({ length: TOTAL + 1 }, (_, i) => `<span class="${i <= passo ? 'feito' : ''}"></span>`).join('')}</div>
        <h1 class="passo-titulo">${p.titulo}</h1>
        <p class="passo-texto">${p.texto}</p>
        ${p.corpo}
        <div class="erro-msg" id="a-erro" style="margin-top:12px"></div>
        <div class="passo-rodape">
          ${passo ? `<button class="btn-fantasma" id="a-voltar">${icone('voltar')} Voltar</button>` : '<span></span>'}
          <button class="btn btn-grande" id="a-seguir">${passo === TOTAL ? 'Começar a usar' : 'Continuar'}</button>
        </div>
      </div>`;
    if (p.montar) p.montar();
    if (passo) $('#a-voltar').onclick = () => { passo--; desenhar(); };
    $('#a-seguir').onclick = async () => {
      try {
        p.validar();
        if (passo < TOTAL) { passo++; desenhar(); return; }
        $('#a-seguir').disabled = true;
        await chamar('assistente_concluir', {
          tratamento: r.tratamento, medica: r.medica, consultorio: r.consultorio, pin: r.pin,
          pasta_nuvem: r.pasta || '', subpasta: r.subpasta, emite_nf: r.emite_nf,
          taxas: Object.fromEntries(Object.entries(r.taxas).map(([f, v]) => [f, lerNumero(v)])),
          iss: lerNumero(r.iss),
        });
        estado = await chamar('estado');
        entrar();
        aviso('Sistema configurado. Bom trabalho!');
      } catch (e) {
        $('#a-erro').textContent = e.message;
        $('#a-seguir').disabled = false;
      }
    };
    const primeiro = $('input:not([type=checkbox]), select', tela);
    if (primeiro) primeiro.focus();
    tela.oninput = tela.onchange = () => { $('#a-erro').textContent = ''; };
    tela.onkeydown = e => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') $('#a-seguir').click(); };
  }
  desenhar();
}

function assistenteRestaurar() {
  let arquivo = '';
  abrirModal({
    titulo: 'Trazer dados de outro computador',
    corpo: `
      <p class="mudo" style="margin-bottom:18px">Escolha o arquivo de backup (fica na pasta <b>Consultorio Backup</b> da sua nuvem) e digite a chave de recuperação.</p>
      <div class="pilha" style="gap:14px">
        <div class="campo"><label>Arquivo de backup</label>
          <div style="display:flex;gap:8px"><input id="r-arq" placeholder="Nenhum arquivo escolhido" readonly><button class="btn-sec" id="r-escolher">${icone('pasta')} Escolher</button></div></div>
        <div class="campo"><label>Chave de recuperação</label><input id="r-chave" placeholder="XXXX-XXXX-XXXX-XXXX-XXXX" style="font-family:Consolas,monospace;letter-spacing:1px"></div>
      </div>`,
    aoAbrir: m => {
      mascarar($('#r-chave', m.el), 'chave');
      $('#r-escolher', m.el).onclick = async () => {
        const a = await chamar('escolher_backup');
        if (a) { arquivo = a; $('#r-arq', m.el).value = a; }
      };
      if (DEV) $('#r-arq', m.el).readOnly = false;
    },
    botoes: [
      { texto: 'Cancelar' },
      {
        texto: 'Restaurar', classe: 'btn', principal: true, acao: async m => {
          arquivo = arquivo || $('#r-arq', m.el).value;
          if (!arquivo) throw new Error('Escolha o arquivo de backup.');
          const res = await chamar('assistente_restaurar', arquivo, $('#r-chave', m.el).value);
          estado = await chamar('estado');
          entrar();
          aviso(`Dados restaurados: ${res.pacientes} pacientes`);
          res.avisos.forEach(a => aviso(a, { erro: true, tempo: 12000 }));
        },
      },
    ],
  });
}

/* =====================================================================
   Início
   ===================================================================== */
async function paginaInicio() {
  const d = await chamar('inicio');
  const c = d.contagem;
  const nome = [d.tratamento, d.medica].filter(Boolean).join(' ');
  const hojeTot = d.atendimentos_hoje.reduce((s, a) => s + a.valor, 0);
  $('#conteudo').innerHTML = `
    <div class="pagina">
      <div class="cabecalho">
        <div><h1>${esc(d.saudacao)}${nome ? ', ' + esc(nome) : ''}</h1>
          <p class="mudo">${(x => x[0].toUpperCase() + x.slice(1))(dataExtenso(d.hoje))}</p></div>
        <div style="display:flex;gap:10px">
          <button class="btn-sec" id="i-novo">${icone('novoPaciente')} Novo paciente</button>
          <button class="btn" id="i-atend">${icone('mais')} Novo atendimento</button>
        </div>
      </div>
      ${d.backup.nivel === 'alerta' ? `<div class="faixa alerta" style="margin-bottom:20px">${icone('alerta')}<span>${esc(d.backup.mensagem)}</span><a class="btn-sec" href="#/config/backup">Resolver</a></div>` : ''}
      ${d.a_receber.vencidos_qtd ? `<div class="faixa perigo" style="margin-bottom:20px">${icone('alerta')}<span><b>${d.a_receber.vencidos_qtd} recebimento(s) vencido(s)</b> · ${moeda(d.a_receber.vencidos_valor)}</span><a class="btn-sec" href="#/receber">Ver contas a receber</a></div>` : ''}
      ${novaVersao ? `<div class="faixa info" style="margin-bottom:20px">${icone('estrela')}<span>Nova versão <b>${esc(novaVersao.versao)}</b> do sistema disponível.</span><button class="btn-sec" id="i-atualizar">Ver novidades</button></div>` : ''}
      <div class="busca-grande" style="margin-bottom:24px">
        ${icone('busca')}
        <input id="busca-inicio" class="campo-busca" placeholder="Buscar paciente por nome, telefone ou CPF…" autocomplete="off">
        <div class="resultados" id="resultados" hidden></div>
      </div>
      <div class="grade-4" style="margin-bottom:20px">
        <a class="card numero" href="#/atendimentos">${icone('agenda')}<div><div class="valor">${d.atendimentos_hoje.length}</div><div class="rotulo">Atendimentos hoje</div>${hojeTot ? `<div class="sub">${moeda(hojeTot)}</div>` : ''}</div></a>
        <a class="card numero" href="#/atendimentos">${icone('dinheiro')}<div><div class="valor">${moeda(d.mes.liquido)}</div><div class="rotulo">Recebido no mês (líquido)</div>${d.mes.recebido ? `<div class="sub">bruto ${moeda(d.mes.recebido)}</div>` : ''}</div></a>
        <a class="card numero" href="#/receber">${icone('ampulheta')}<div><div class="valor" ${d.a_receber.valor ? 'style="color:var(--atencao)"' : ''}>${moeda(d.a_receber.valor)}</div><div class="rotulo">A receber</div>${d.a_receber.qtd ? `<div class="sub" ${d.a_receber.vencidos_qtd ? 'style="color:var(--perigo)"' : ''}>${d.a_receber.vencidos_qtd ? `${d.a_receber.vencidos_qtd} vencido(s) · ` : ''}${d.a_receber.qtd} em aberto</div>` : ''}</div></a>
        <a class="card numero" href="#/pacientes">${icone('pessoas')}<div><div class="valor">${c.ativos}</div><div class="rotulo">Pacientes ativos</div>${c.medicacao ? `<div class="sub">${c.medicacao} com medicação contínua</div>` : ''}</div></a>
      </div>
      <div class="grade-2">
        <div class="card">
          <div class="card-titulo">${icone('agenda')}<h2>Atendimentos de hoje</h2><a class="acao pequeno" href="#/atendimentos">Ver todos</a></div>
          ${d.atendimentos_hoje.length ? `<div class="lista" style="padding:10px 8px">${d.atendimentos_hoje.map(a => `
            <div class="item" data-at="${a.id}">${avatar(a.paciente)}
              <div><div class="item-nome">${esc(a.paciente)}</div><div class="item-info">${descricaoAtendimento(a) || 'Consulta'}</div></div>
              <div class="valor-lado"><b>${moeda(a.valor)}</b>${statusBadge(a)}</div></div>`).join('')}</div>`
      : `<div class="vazio-grande" style="padding:32px">${icone('agenda')}<p>Nenhum atendimento registrado hoje.</p>
             <button class="btn-sec" style="margin-top:14px" id="i-atend2">${icone('mais')} Registrar atendimento</button></div>`}
        </div>
        <div class="pilha">
          <div class="card">
            <div class="card-titulo">${icone('bolo')}<h2>Aniversariantes da semana</h2></div>
            ${d.aniversariantes.length ? `<div class="lista" style="padding:10px 8px">${d.aniversariantes.map(p => `
              <div class="item" data-id="${p.id}">${avatar(p.nome)}
                <div><div class="item-nome">${esc(p.nome)}</div>
                <div class="item-info"><span>${p.dias_para_aniversario === 0 ? '<b style="color:var(--primaria)">Hoje</b>' : p.dias_para_aniversario === 1 ? 'Amanhã' : `Em ${p.dias_para_aniversario} dias`} · faz ${p.fara_anos} anos</span></div></div>
                ${p.telefone ? `<button class="btn-fantasma btn-icone seta" data-zap="${esc(p.telefone)}" title="Mandar mensagem no WhatsApp">${icone('mensagem')}</button>` : `<span class="seta">${icone('seta')}</span>`}
              </div>`).join('')}</div>` : `<p class="mudo" style="padding:14px 22px 20px">Nenhum aniversário nos próximos 7 dias.</p>`}
          </div>
          <div class="card">
            <div class="card-titulo">${icone('relogio')}<h2>Vistos recentemente</h2><a class="acao pequeno" href="#/pacientes">Ver todos</a></div>
            ${d.recentes.length ? `<div class="lista" style="padding:10px 8px">${d.recentes.slice(0, 4).map(p => `
              <div class="item" data-id="${p.id}">${avatar(p.nome)}
                <div><div class="item-nome">${esc(p.nome)}</div>
                <div class="item-info">${[idadeTxt(p), fmtTel(p.telefone)].filter(Boolean).map(esc).join(' · ') || '<span class="fraco">Sem telefone</span>'}</div></div>
                <span class="seta">${icone('seta')}</span></div>`).join('')}</div>`
      : `<div class="vazio-grande" style="padding:28px">${icone('novoPaciente')}<h3>Nenhum paciente ainda</h3><p>Comece cadastrando o primeiro.</p></div>`}
          </div>
        </div>
      </div>
    </div>`;
  $('#i-novo').onclick = () => formPaciente();
  $('#i-atend').onclick = () => formAtendimento();
  $('#i-atualizar')?.addEventListener('click', modalAtualizacao);
  $('#i-atend2')?.addEventListener('click', () => formAtendimento());
  $$('#conteudo [data-id]').forEach(el => el.onclick = e => {
    if (e.target.closest('[data-zap]')) return;
    location.hash = '#/paciente/' + el.dataset.id;
  });
  $$('#conteudo [data-at]').forEach(el => el.onclick = () => abrirAtendimento(el.dataset.at));
  $$('#conteudo [data-zap]').forEach(b => b.onclick = () => chamar('abrir_whatsapp', b.dataset.zap).catch(erroAviso));
  ligarBuscaInicio();
  atualizarStatusBackup(d.backup);
}

function ligarBuscaInicio() {
  const input = $('#busca-inicio');
  const caixa = $('#resultados');
  let itens = [], foco = -1;
  const mostrar = async () => {
    const t = input.value.trim();
    if (!t) { caixa.hidden = true; return; }
    const { lista } = await chamar('pacientes_buscar', t, 'ativos');
    itens = lista.slice(0, 8);
    foco = itens.length ? 0 : -1;
    caixa.innerHTML = (itens.length ? itens.map((p, i) => `
      <div class="item ${i === foco ? 'foco' : ''}" data-i="${i}">${avatar(p.nome)}
        <div><div class="item-nome">${esc(p.nome)}</div><div class="item-info">${[idadeTxt(p), fmtTel(p.telefone), p.cpf ? 'CPF ' + fmtCPF(p.cpf) : ''].filter(Boolean).map(esc).join(' · ')}</div></div>
        <span class="seta">${icone('seta')}</span></div>`).join('') : `<div class="vazio">Nenhum paciente encontrado.</div>`)
      + `<div class="item" data-novo style="color:var(--primaria)">${icone('mais')}<span>Cadastrar <b>${esc(t)}</b> como novo paciente</span></div>`;
    caixa.hidden = false;
    $$('[data-i]', caixa).forEach(el => el.onmousedown = () => { location.hash = '#/paciente/' + itens[el.dataset.i].id; });
    $('[data-novo]', caixa).onmousedown = () => formPaciente(null, { nome: t });
  };
  input.addEventListener('input', debounce(mostrar, 120));
  input.addEventListener('blur', () => setTimeout(() => { caixa.hidden = true; }, 150));
  input.addEventListener('focus', () => { if (input.value.trim()) mostrar(); });
  input.addEventListener('keydown', e => {
    const els = $$('[data-i]', caixa);
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!els.length) return;
      foco = (foco + (e.key === 'ArrowDown' ? 1 : -1) + els.length) % els.length;
      els.forEach((el, i) => el.classList.toggle('foco', i === foco));
    } else if (e.key === 'Enter') {
      if (foco >= 0 && itens[foco]) location.hash = '#/paciente/' + itens[foco].id;
      else if (input.value.trim()) formPaciente(null, { nome: input.value.trim() });
    } else if (e.key === 'Escape') { input.value = ''; caixa.hidden = true; }
  });
}

/* =====================================================================
   Pacientes
   ===================================================================== */
let filtroPacientes = 'ativos';
let buscaPacientes = '';

async function paginaPacientes() {
  $('#conteudo').innerHTML = `
    <div class="pagina">
      <div class="cabecalho">
        <div><h1>Pacientes</h1><p class="mudo" id="p-sub"></p></div>
        <button class="btn" id="p-novo">${icone('novoPaciente')} Novo paciente</button>
      </div>
      <div class="barra">
        <div class="busca-pequena">${icone('busca')}<input id="p-busca" placeholder="Buscar por nome, telefone ou CPF" value="${esc(buscaPacientes)}" autocomplete="off"></div>
        <div class="abas" id="p-abas"></div>
      </div>
      <div class="card" id="p-lista"></div>
    </div>`;
  $('#p-novo').onclick = () => formPaciente();
  const busca = $('#p-busca');
  busca.addEventListener('input', debounce(() => { buscaPacientes = busca.value; carregar(); }, 150));
  busca.focus();
  async function carregar() {
    const { lista, contagem } = await chamar('pacientes_buscar', buscaPacientes, filtroPacientes);
    $('#p-sub').textContent = `${contagem.ativos} ${contagem.ativos === 1 ? 'paciente ativo' : 'pacientes ativos'}`;
    $('#p-abas').innerHTML = [['ativos', 'Ativos', contagem.ativos], ['medicacao', 'Medicação contínua', contagem.medicacao],
    ['arquivados', 'Arquivados', contagem.arquivados]].map(([k, t, n]) =>
      `<button data-f="${k}" class="${filtroPacientes === k ? 'ativo' : ''}">${t}<span class="n">${n}</span></button>`).join('');
    $$('#p-abas button').forEach(b => b.onclick = () => { filtroPacientes = b.dataset.f; carregar(); });
    const el = $('#p-lista');
    if (!lista.length) {
      el.innerHTML = buscaPacientes
        ? `<div class="vazio-grande">${icone('busca')}<h3>Ninguém encontrado</h3><p>Nenhum paciente com “${esc(buscaPacientes)}”.</p>
           <button class="btn" style="margin-top:16px" id="p-cad">${icone('mais')} Cadastrar “${esc(buscaPacientes)}”</button></div>`
        : `<div class="vazio-grande">${icone(filtroPacientes === 'arquivados' ? 'arquivo' : 'pessoas')}<h3>${filtroPacientes === 'arquivados' ? 'Nenhum paciente arquivado' : 'Nenhum paciente aqui ainda'}</h3>
           <p>${filtroPacientes === 'medicacao' ? 'Marque “Recebe medicação contínua” no cadastro do paciente.' : filtroPacientes === 'arquivados' ? 'Pacientes que não vêm mais podem ser arquivados na ficha.' : 'Cadastre o primeiro paciente para começar.'}</p></div>`;
      $('#p-cad')?.addEventListener('click', () => formPaciente(null, { nome: buscaPacientes }));
      return;
    }
    el.innerHTML = `<div class="lista com-divisoria">${lista.map(p => `
      <div class="item" data-id="${p.id}">${avatar(p.nome)}
        <div style="min-width:0"><div class="item-nome">${esc(p.nome)}
          ${p.medicacao_continua ? `<span class="etiqueta verde" style="margin-left:6px">${icone('pilula')} Medicação contínua</span>` : ''}</div>
          <div class="item-info">${[idadeTxt(p), fmtTel(p.telefone), p.cpf ? 'CPF ' + fmtCPF(p.cpf) : ''].filter(Boolean).map(x => `<span>${esc(x)}</span>`).join('') || '<span class="fraco">Sem dados de contato</span>'}</div></div>
        <span class="seta">${icone('seta')}</span></div>`).join('')}</div>`;
    $$('[data-id]', el).forEach(i => i.onclick = () => { location.hash = '#/paciente/' + i.dataset.id; });
  }
  await carregar();
}

/* ------------------------------------------------------------- ficha */
async function paginaFicha(id) {
  const p = await chamar('paciente_obter', id);
  const dado = (ic, rot, val, extra = '') => `<div class="dado"><div class="rotulo">${rot}</div>
    <div class="valor ${val ? '' : 'vazio'}">${icone(ic)}${val ? esc(val) : 'Não informado'}${extra}</div></div>`;
  $('#conteudo').innerHTML = `
    <div class="pagina">
      <a href="#/pacientes" class="btn-fantasma" style="margin:-8px 0 12px -12px">${icone('voltar')} Pacientes</a>
      ${p.arquivado ? `<div class="faixa info" style="margin-bottom:16px">${icone('arquivo')}<span>Paciente arquivado — não aparece na lista do dia a dia.</span><button class="btn-sec" id="f-reativar">Reativar</button></div>` : ''}
      <div class="card" style="margin-bottom:20px">
        <div class="ficha-topo">${avatar(p.nome, true)}
          <div><h1>${esc(p.nome)}</h1>
            <p class="mudo">${[idadeTxt(p), p.nascimento ? 'nasc. ' + dataBR(p.nascimento) : ''].filter(Boolean).join(' · ') || 'Data de nascimento não informada'}</p>
            <div style="display:flex;gap:6px;margin-top:8px;flex-wrap:wrap">
              ${p.medicacao_continua ? `<span class="etiqueta verde">${icone('pilula')} Medicação contínua · entrega a cada ${p.intervalo_efetivo} dias</span>` : ''}
              ${p.arquivado ? `<span class="etiqueta cinza">${icone('arquivo')} Arquivado</span>` : ''}
            </div>
            <button class="btn" id="f-atend" style="margin-top:14px">${icone('mais')} Registrar atendimento</button></div>
          <div class="ficha-acoes">
            ${p.telefone ? `<button class="btn-sec btn-icone" id="f-zap" title="WhatsApp">${icone('mensagem')}</button>` : ''}
            <button class="btn-sec" id="f-editar">${icone('lapis')} Editar</button>
            <button class="btn-sec btn-icone" id="f-arquivar" title="${p.arquivado ? 'Reativar' : 'Arquivar'}">${icone('arquivo')}</button>
            <button class="btn-sec btn-icone" id="f-excluir" title="Excluir">${icone('lixo')}</button>
          </div>
        </div>
      </div>
      <div class="grade-2" style="margin-bottom:20px">
        <div class="card"><div class="card-titulo">${icone('pessoa')}<h2>Dados</h2></div>
          <div class="dados">
            ${dado('telefone', 'Telefone / WhatsApp', fmtTel(p.telefone))}
            ${dado('cartao', 'CPF', fmtCPF(p.cpf))}
            ${dado('bolo', 'Nascimento', p.nascimento ? dataBR(p.nascimento) : '')}
            ${dado('email', 'E-mail', p.email)}
            ${dado('dinheiro', 'Convênio', p.convenio || 'Particular')}
            ${dado('cartao', 'Carteirinha', p.carteirinha)}
            <div class="dado" style="grid-column:1/-1"><div class="rotulo">Endereço</div>
              <div class="valor ${enderecoTexto(p) ? '' : 'vazio'}">${icone('casa')}${enderecoTexto(p) ? esc(enderecoTexto(p)) : 'Não informado'}</div></div>
          </div></div>
        <div class="card"><div class="card-titulo">${icone('lapis')}<h2>Observações</h2></div>
          <div class="card-corpo" style="white-space:pre-wrap">${p.obs ? esc(p.obs) : '<span class="fraco">Nenhuma observação.</span>'}</div></div>
      </div>
      ${p.resumo.a_receber ? `<div class="faixa alerta" style="margin-bottom:20px">${icone('ampulheta')}<span><b>${moeda(p.resumo.a_receber)}</b> a receber deste paciente</span></div>` : ''}
      <div class="card">
        <div class="card-titulo">${icone('agenda')}<h2>Atendimentos</h2>
          <span class="acao mudo pequeno">${p.atendimentos.length ? `${p.atendimentos.length} no total · ${moeda(p.resumo.valor)}` : ''}</span></div>
        ${p.atendimentos.length ? `<div class="lista com-divisoria" style="margin-top:8px">${p.atendimentos.map(a => `
          <div class="item" data-at="${a.id}"><div style="width:96px" class="mudo">${dataBR(a.data)}</div>
            <div><div class="item-nome">${esc(a.modalidade || 'Consulta')}</div><div class="item-info">${[a.convenio, a.nf ? 'com NF' : ''].filter(Boolean).map(esc).join(' · ')}${a.obs ? ` · <span title="${esc(a.obs)}">${icone('lapis')}</span>` : ''}</div></div>
            <div class="valor-lado"><b>${moeda(a.valor)}</b>${statusBadge(a)}</div></div>`).join('')}</div>`
        : `<p class="mudo" style="padding:12px 22px 4px">Nenhum atendimento registrado ainda.</p>`}
        <ul class="tempo" style="padding-top:12px">${p.linha_do_tempo.map(e => `<li><span class="mudo pequeno">${esc(e.titulo)} · ${relativo(e.data)}</span></li>`).join('')}</ul>
      </div>
    </div>`;
  $('#f-editar').onclick = () => formPaciente(p);
  $('#f-atend').onclick = () => formAtendimento({ pacienteId: p.id });
  $$('#conteudo [data-at]').forEach(el => el.onclick = () => abrirAtendimento(el.dataset.at));
  $('#f-zap')?.addEventListener('click', () => chamar('abrir_whatsapp', p.telefone).catch(erroAviso));
  const alternarArquivo = async () => {
    const arq = !p.arquivado;
    await chamar('paciente_arquivar', p.id, arq);
    rota();
    aviso(arq ? 'Paciente arquivado' : 'Paciente reativado', {
      acao: 'Desfazer', fn: async () => { await chamar('paciente_arquivar', p.id, !arq); rota(); },
    });
  };
  $('#f-arquivar').onclick = alternarArquivo;
  $('#f-reativar')?.addEventListener('click', alternarArquivo);
  $('#f-excluir').onclick = async () => {
    if (!await confirmar(`Excluir ${p.nome}?`, 'O cadastro sai do sistema. Se o paciente só deixou de vir, prefira <b>arquivar</b>.', { ok: 'Excluir', perigo: true })) return;
    await chamar('paciente_excluir', p.id);
    location.hash = '#/pacientes';
    aviso('Paciente excluído', {
      acao: 'Desfazer', fn: async () => { await chamar('paciente_desfazer_exclusao', p.id); location.hash = '#/paciente/' + p.id; },
    });
  };
}

/* ------------------------------------------------------------- formulário */
function fmtCEP(c) {
  const d = digitos(c);
  return d.length === 8 ? `${d.slice(0, 5)}-${d.slice(5)}` : (c || '');
}
function enderecoTexto(p) {
  const l1 = [p.logradouro, p.numero].filter(Boolean).join(', ') + (p.complemento ? ` – ${p.complemento}` : '');
  const l2 = [p.bairro, [p.cidade, p.uf].filter(Boolean).join('/')].filter(Boolean).join(', ');
  return [l1, l2, p.cep ? 'CEP ' + fmtCEP(p.cep) : ''].filter(Boolean).join(' · ');
}

async function formPaciente(p = null, inicial = {}, aoSalvar = null) {
  const v = { ...inicial, ...(p || {}) };
  const editando = !!p;
  let convenios = [];
  try { convenios = await chamar('convenios_lista'); } catch { }
  if (v.convenio && !convenios.includes(v.convenio)) convenios.push(v.convenio);
  const convAtual = v.convenio || 'Particular';
  const m = abrirModal({
    titulo: editando ? 'Editar paciente' : 'Novo paciente', largo: true,
    corpo: `
      <div class="form">
        <div class="campo inteiro"><label>Nome completo *</label><input id="fp-nome" value="${esc(v.nome)}" autocomplete="off"></div>
        <div class="campo"><label>Telefone / WhatsApp</label><input id="fp-tel" type="tel" value="${esc(fmtTel(v.telefone))}" placeholder="(65) 99999-9999"></div>
        <div class="campo"><label>Data de nascimento</label><input id="fp-nasc" type="date" value="${esc(v.nascimento || '')}" max="${hojeISO()}"></div>
        <div class="campo"><label>CPF</label><input id="fp-cpf" value="${esc(fmtCPF(v.cpf))}" placeholder="000.000.000-00"><span class="ajuda">Usado na nota fiscal.</span></div>
        <div class="campo"><label>E-mail</label><input id="fp-email" type="email" value="${esc(v.email || '')}"></div>
        <div class="titulo-grupo">Convênio</div>
        <div class="campo"><label>Convênio</label><select id="fp-conv">
          ${convenios.map(c => `<option ${convAtual === c ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
          <span class="ajuda">Vem selecionado ao registrar atendimentos.</span></div>
        <div class="campo"><label>Número da carteirinha</label><input id="fp-cart" value="${esc(v.carteirinha || '')}" autocomplete="off"></div>
        <div class="titulo-grupo">Endereço</div>
        <div class="campo"><label>CEP</label><input id="fp-cep" value="${esc(fmtCEP(v.cep))}" placeholder="00000-000" inputmode="numeric">
          <span class="ajuda" id="fp-cep-msg">Preenche o endereço automaticamente (precisa de internet).</span></div>
        <div class="campo"><label>Logradouro</label><input id="fp-log" value="${esc(v.logradouro || '')}" placeholder="Rua, avenida…"></div>
        <div class="campo"><label>Número</label><input id="fp-num" value="${esc(v.numero || '')}"></div>
        <div class="campo"><label>Complemento</label><input id="fp-comp" value="${esc(v.complemento || '')}" placeholder="Apto, bloco, casa…"></div>
        <div class="campo"><label>Bairro</label><input id="fp-bairro" value="${esc(v.bairro || '')}"></div>
        <div class="campo"><div class="t3">
          <div class="campo"><label>UF</label><input id="fp-uf" value="${esc(v.uf || '')}" maxlength="2" style="text-transform:uppercase"></div>
          <div class="campo"><label>Cidade</label><input id="fp-cidade" value="${esc(v.cidade || '')}"></div></div></div>
        <div class="titulo-grupo">Outros</div>
        <div class="campo inteiro"><label>Observações</label><textarea id="fp-obs" placeholder="Alergias, preferências, informações importantes…">${esc(v.obs || '')}</textarea></div>
        <div class="inteiro" style="padding:14px 16px;border:1px solid var(--borda);border-radius:var(--raio)">
          <label class="interruptor"><input type="checkbox" id="fp-med" ${v.medicacao_continua ? 'checked' : ''}><span class="trilho"></span>
            <span><b>Recebe medicação contínua</b><br><span class="mudo pequeno">O sistema vai avisar quando a próxima entrega estiver chegando.</span></span></label>
          <div class="campo" id="fp-int-campo" style="margin:14px 0 0 52px;max-width:220px"><label>Entregar a cada</label>
            <div class="sufixo"><input id="fp-int" type="number" min="1" max="730" value="${v.intervalo_dias || v.intervalo_efetivo || 90}"><span>dias</span></div></div>
        </div>
      </div>`,
    aoAbrir: mm => {
      mascarar($('#fp-tel', mm.el), 'tel');
      mascarar($('#fp-cpf', mm.el), 'cpf');
      const cep = $('#fp-cep', mm.el);
      cep.addEventListener('input', () => {
        const d = digitos(cep.value).slice(0, 8);
        cep.value = d.length > 5 ? `${d.slice(0, 5)}-${d.slice(5)}` : d;
        if (d.length === 8) buscarCEP(d);
      });
      async function buscarCEP(d) {
        const msg = $('#fp-cep-msg', mm.el);
        msg.textContent = 'Buscando endereço…';
        try {
          const ctl = new AbortController(); setTimeout(() => ctl.abort(), 6000);
          const r = await (await fetch(`https://viacep.com.br/ws/${d}/json/`, { signal: ctl.signal })).json();
          if (r.erro) { msg.textContent = 'CEP não encontrado. Preencha o endereço manualmente.'; return; }
          const pore = (id, val) => { const i = $(id, mm.el); if (val && !i.value.trim()) i.value = val; };
          pore('#fp-log', r.logradouro); pore('#fp-bairro', r.bairro); pore('#fp-cidade', r.localidade); pore('#fp-uf', r.uf);
          if (!$('#fp-comp', mm.el).value && r.complemento) $('#fp-comp', mm.el).value = r.complemento;
          msg.textContent = 'Endereço preenchido. Confira e informe o número.';
          $('#fp-num', mm.el).focus();
        } catch { msg.textContent = 'Sem internet para buscar o CEP. Preencha manualmente.'; }
      }
      const f = () => { $('#fp-int-campo', mm.el).hidden = !$('#fp-med', mm.el).checked; };
      $('#fp-med', mm.el).onchange = f; f();
    },
    botoes: [
      { texto: 'Cancelar' },
      { texto: editando ? 'Salvar alterações' : 'Cadastrar paciente', classe: 'btn', principal: true, acao: mm => salvar(mm, false) },
    ],
  });
  async function salvar(mm, confirmarDup) {
    const el = mm.el;
    const dados = {
      nome: $('#fp-nome', el).value, telefone: $('#fp-tel', el).value, nascimento: $('#fp-nasc', el).value,
      cpf: $('#fp-cpf', el).value, email: $('#fp-email', el).value, obs: $('#fp-obs', el).value,
      medicacao_continua: $('#fp-med', el).checked, intervalo_dias: $('#fp-int', el).value,
      convenio: $('#fp-conv', el).value, carteirinha: $('#fp-cart', el).value,
      cep: $('#fp-cep', el).value, logradouro: $('#fp-log', el).value, numero: $('#fp-num', el).value,
      complemento: $('#fp-comp', el).value, bairro: $('#fp-bairro', el).value,
      cidade: $('#fp-cidade', el).value, uf: $('#fp-uf', el).value,
      confirmar_duplicado: confirmarDup,
    };
    try {
      const id = await chamar('paciente_salvar', dados, editando ? p.id : null);
      mm.fechar();
      aviso(editando ? 'Alterações salvas' : 'Paciente cadastrado');
      if (aoSalvar) return aoSalvar(id);
      if (location.hash === '#/paciente/' + id) rota(); else location.hash = '#/paciente/' + id;
    } catch (e) {
      if (e.tipo !== 'duplicado') throw e;
      const nomes = e.dados.map(d => `<b>${esc(d.nome)}</b>`).join(', ');
      if (await confirmar('Paciente parecido já cadastrado', `Já existe ${nomes} com o mesmo nome ou CPF. Deseja salvar mesmo assim?`, { ok: 'Salvar mesmo assim' })) {
        await salvar(mm, true);
      }
    }
    return false;
  }
  return m;
}

/* =====================================================================
   Configurações
   ===================================================================== */
const ABAS_CONFIG = [
  ['consultorio', 'predio', 'Consultório'],
  ['consultas', 'agenda', 'Consultas e convênios'],
  ['maquininha', 'cartao', 'Taxas da maquininha'],
  ['nf', 'recibo', 'Nota fiscal e ISS'],
  ['seguranca', 'escudo', 'Segurança'],
  ['backup', 'nuvem', 'Backup'],
  ['sistema', 'estetoscopio', 'Sistema'],
];
let abaConfig = 'consultorio';

async function paginaConfig(ancora) {
  if (ancora && ABAS_CONFIG.some(a => a[0] === ancora)) abaConfig = ancora;
  const c = await chamar('config_obter');
  const t = c.taxas;
  const s = c.backup;
  $('#conteudo').innerHTML = `
    <div class="pagina">
      <div class="cabecalho"><div><h1>Configurações</h1></div></div>
      <div class="config-layout">
      <nav class="config-abas" id="c-abas">${ABAS_CONFIG.map(([id, ic, nome]) => `
        <a href="#/config/${id}" data-aba="${id}" class="${abaConfig === id ? 'ativo' : ''}">${icone(ic)}<span>${nome}</span>
          ${id === 'backup' && s.nivel !== 'ok' && s.nivel !== 'enviando' ? '<i class="ponto-alerta"></i>' : ''}</a>`).join('')}</nav>
      <div class="card config-painel"><div class="card-corpo">

      <div class="secao" data-aba="consultorio">
        <div class="secao-info"><h2>${icone('predio')} Consultório</h2><p>Como você aparece no sistema.</p></div>
        <div class="secao-corpo">
          <div class="form">
            <div class="campo"><label>Tratamento</label><select id="c-trat">${['Dra.', 'Dr.', ''].map(x => `<option value="${x}" ${c.tratamento === x ? 'selected' : ''}>${x || '(nenhum)'}</option>`).join('')}</select></div>
            <div class="campo"><label>Seu nome</label><input id="c-medica" value="${esc(c.medica)}"></div>
            <div class="campo"><label>Nome do consultório</label><input id="c-cons" value="${esc(c.consultorio)}"></div>
          </div>
          <div class="linha-acoes"><button class="btn" id="c-salvar-cons">Salvar</button></div>
        </div>
      </div>

      <div class="secao" data-aba="consultas">
        <div class="secao-info"><h2>${icone('agenda')} Consultas e convênios</h2><p>Valor de cada tipo de consulta no Particular e em cada convênio. Ao registrar um atendimento, o valor já vem preenchido conforme o convênio do paciente e o tipo de consulta.</p></div>
        <div class="secao-corpo">
          <div class="rotulo-linha"><div class="rotulo-secao">Convênios e valores</div>
            <button class="btn-sec" data-add-conv>${icone('mais')} Adicionar convênio</button></div>
          <div id="c-convenios"></div>
          <div class="rotulo-linha" style="margin-top:30px"><div class="rotulo-secao">Tipos de consulta</div>
            <button class="btn-sec" data-add="modalidade">${icone('mais')} Adicionar tipo</button></div>
          <table class="tabela-lista" id="c-lista-modalidade"></table>
        </div>
      </div>

      <div class="secao" data-aba="seguranca">
        <div class="secao-info"><h2>${icone('escudo')} Segurança</h2><p>Bloqueio automático, PIN de acesso e chave de recuperação.</p></div>
        <div class="secao-corpo">
          <div class="rotulo-secao">Bloqueio automático</div>
          <div class="form" style="max-width:340px">
            <div class="campo inteiro"><label>Bloquear após ficar sem uso</label><select id="c-bloq">
              ${[[5, '5 minutos'], [10, '10 minutos'], [15, '15 minutos'], [30, '30 minutos'], [60, '1 hora'], [0, 'Nunca']].map(([n, txt]) => `<option value="${n}" ${c.bloqueio_minutos === n ? 'selected' : ''}>${txt}</option>`).join('')}</select></div>
          </div>
          <div class="linha-acoes"><button class="btn" id="c-salvar-bloq">Salvar</button></div>
          <div class="rotulo-secao" style="margin-top:26px">PIN e chave de recuperação</div>
          <p class="mudo pequeno" style="margin-bottom:12px">A chave de recuperação é necessária para restaurar os dados em outro computador ou criar um PIN novo se esquecer o atual.</p>
          <div class="linha-acoes" style="margin-top:0">
            <button class="btn-sec" id="c-pin">${icone('cadeado')} Alterar PIN</button>
            <button class="btn-sec" id="c-chave">${icone('chave')} Ver chave de recuperação</button>
          </div>
        </div>
      </div>

      <div class="secao" id="sec-backup" data-aba="backup">
        <div class="secao-info"><h2>${icone('nuvem')} Backup</h2><p>Feito automaticamente cerca de 1 minuto e meio depois de cada alteração, ao fechar o sistema e pelo menos uma vez por dia. Guardamos tudo das últimas 24 horas e um backup por dia (7 dias), por semana (4 semanas) e por mês (12 meses).</p></div>
        <div class="secao-corpo">
          <div class="faixa ${s.nivel === 'enviando' ? 'info' : s.nivel}" id="c-bk-status">${icone(s.nivel === 'ok' ? 'ok' : s.nivel === 'enviando' ? 'relogio' : 'alerta')}<span>${esc(s.mensagem)}</span>
            <button class="btn-sec" id="c-bk-atualizar" title="Conferir de novo">${icone('restaurar')}</button></div>
          <div class="dados" style="padding:16px 0 0;grid-template-columns:repeat(3,1fr)">
            <div class="dado"><div class="rotulo">Último backup</div><div class="valor ${s.ultimo ? '' : 'vazio'}">${s.ultimo ? relativo(s.ultimo) : 'Nunca'}</div></div>
            <div class="dado"><div class="rotulo">Confirmado na nuvem</div><div class="valor ${s.confirmado_em ? '' : 'vazio'}">${s.nuvem === 'nao_verificavel' ? '<span class="fraco">Não verificável nesta pasta</span>' : s.confirmado_em ? relativo(s.confirmado_em) : 'Ainda não'}</div></div>
            <div class="dado"><div class="rotulo">Frequência</div><div class="valor">Após cada alteração</div></div>
          </div>
          <div class="dado" style="margin-top:16px"><div class="rotulo">Os backups vão para</div>
            <div class="valor ${c.pasta_nuvem ? '' : 'vazio'}" style="word-break:break-all">${icone('pasta')}${esc(s.destino || 'Nenhuma pasta na nuvem — só neste computador')}</div></div>
          <div class="linha-acoes">
            <button class="btn" id="c-bk-agora">${icone('nuvem')} Fazer backup agora</button>
            <button class="btn-sec" id="c-bk-pasta">${icone('pasta')} ${c.pasta_nuvem ? 'Trocar pasta' : 'Escolher pasta'}</button>
            <button class="btn-sec" id="c-bk-rest">${icone('restaurar')} Restaurar um backup</button>
          </div>
        </div>
      </div>

      <div class="secao" data-aba="maquininha">
        <div class="secao-info"><h2>${icone('cartao')} Taxas da maquininha</h2><p>Taxas cobradas em cada forma de pagamento${t.vigencia && t.vigencia > '2000-01-01' ? `, válidas desde ${dataBR(t.vigencia)}` : ''}.</p></div>
        <div class="secao-corpo">
          <table class="simples"><thead><tr><th>Forma de pagamento</th><th class="num">Taxa</th></tr></thead>
            <tbody>${t.taxas.map(x => `<tr><td>${esc(x.forma)}</td><td class="num">${pct(x.percentual)}%</td></tr>`).join('')}</tbody></table>
          <div class="linha-acoes">
            <button class="btn-sec" id="c-tx-mudar">${icone('lapis')} As taxas mudaram</button>
            <button class="btn-fantasma" id="c-tx-hist">${icone('relogio')} Ver histórico completo</button>
          </div>
        </div>
      </div>

      <div class="secao" data-aba="nf">
        <div class="secao-info"><h2>${icone('recibo')} Nota fiscal e ISS</h2><p>O ISS é descontado dos atendimentos marcados com nota fiscal, usando a alíquota válida na data do atendimento.</p></div>
        <div class="secao-corpo">
          <label class="interruptor"><input type="checkbox" id="c-nf" ${c.emite_nf ? 'checked' : ''}><span class="trilho"></span>
            <span><b>Emito nota fiscal de serviço</b><br><span class="mudo pequeno">Deixa “Emiti nota fiscal” já marcado nos novos atendimentos.</span></span></label>
          <div class="rotulo-secao" style="margin-top:22px">Alíquotas do ISS</div>
          <table class="simples"><thead><tr><th>Válida a partir de</th><th class="num">Alíquota</th><th></th></tr></thead>
            <tbody>${c.historico_iss.map((x, i) => `<tr><td>${x.vigencia > '2000-01-01' ? dataBR(x.vigencia) : 'Início'}${i === 0 ? ' <span class="etiqueta verde">atual</span>' : ''}</td>
              <td class="num">${pct(x.aliquota)}%</td>
              <td class="num">${c.historico_iss.length > 1 ? `<button class="btn-fantasma" style="height:30px;color:var(--perigo)" data-iss="${x.vigencia}">Excluir</button>` : ''}</td></tr>`).join('')}</tbody></table>
          <div class="linha-acoes"><button class="btn-sec" id="c-iss-nova">${icone('lapis')} A alíquota mudou</button></div>
        </div>
      </div>

      <div class="secao" data-aba="sistema">
        <div class="secao-info"><h2>${icone('estetoscopio')} Sistema</h2><p>Versão instalada, atualizações automáticas e informações técnicas.</p></div>
        <div class="secao-corpo">
          <p>Versão <b>${esc(c.versao)}</b></p>
          <p class="mudo pequeno" style="word-break:break-all;margin-top:4px">Pasta do programa: ${esc(c.pasta_programa)}</p>
          <div class="linha-acoes"><button class="btn-sec" id="c-atu">${icone('baixar')} Verificar atualizações</button></div>
          ${estado.modo_dev ? `
          <div class="faixa info" style="margin-top:16px">${icone('ajustes')}<span><b>Modo desenvolvedor ativo</b> — este computador recebe também as versões de teste (pré-releases). Para desligar, apague <code>dados\\modo_dev.txt</code>.</span></div>
          <div class="linha-acoes">
            <button class="btn-sec" data-log="sistema">${icone('recibo')} Registro do sistema</button>
            <button class="btn-sec" data-log="atualizacao">${icone('recibo')} Registro de atualizações</button>
          </div>` : ''}
        </div>
      </div>
      </div></div></div>
    </div>`;
  const mostrarAba = id => {
    abaConfig = id;
    $$('#conteudo .secao').forEach(x => { x.hidden = x.dataset.aba !== id; });
    $$('#c-abas a').forEach(x => x.classList.toggle('ativo', x.dataset.aba === id));
  };
  mostrarAba(abaConfig);
  // troca de aba sem recarregar a página (não perde o que foi digitado)
  $$('#c-abas a').forEach(x => x.onclick = e => {
    e.preventDefault();
    mostrarAba(x.dataset.aba);
    history.replaceState(null, '', '#/config/' + x.dataset.aba);
    $('#conteudo').scrollTop = 0;
  });

  const salvarConsultorio = async (msg) => {
    try {
      await chamar('config_consultorio', { tratamento: $('#c-trat').value, medica: $('#c-medica').value, consultorio: $('#c-cons').value, bloqueio_minutos: Number($('#c-bloq').value) });
      estado = await chamar('estado');
      $('#marca-nome').textContent = estado.consultorio || 'Consultório';
      $('#marca-sub').textContent = [estado.tratamento, (estado.medica || '').split(' ')[0]].filter(Boolean).join(' ');
      aviso(msg);
    } catch (e) { erroAviso(e); }
  };
  $('#c-salvar-cons').onclick = () => salvarConsultorio('Dados do consultório salvos');
  $('#c-salvar-bloq').onclick = () => salvarConsultorio('Bloqueio automático salvo');
  $('#c-pin').onclick = modalAlterarPin;
  $$('[data-log]').forEach(b => b.onclick = async () => {
    try {
      const r = await chamar('logs_ler', b.dataset.log);
      const m = abrirModal({
        titulo: b.dataset.log === 'sistema' ? 'Registro do sistema' : 'Registro de atualizações', largo: true,
        corpo: `<p class="mudo pequeno" style="margin-bottom:8px;word-break:break-all">${esc(r.caminho)}</p>
          <pre id="log-txt" style="max-height:60vh;overflow:auto;background:#0f172a;color:#e2e8f0;padding:14px;border-radius:10px;font-size:12px;white-space:pre-wrap;word-break:break-all">${esc(r.texto)}</pre>`,
        botoes: [{ texto: `${icone('copiar')} Copiar`, acao: () => { copiar(r.texto); return false; } },
                 { texto: 'Fechar', classe: 'btn', principal: true }],
      });
      const pre = $('#log-txt', m.el); pre.scrollTop = pre.scrollHeight;
    } catch (e) { erroAviso(e); }
  });
  $('#c-atu').onclick = async e => {
    e.currentTarget.disabled = true;
    try {
      const r = await verificarAtualizacao(true);
      if (r && r.nova) modalAtualizacao();
      else aviso(`Você já está na versão mais recente (${c.versao}).`);
    } catch (er) { erroAviso(er); }
    finally { e.currentTarget.disabled = false; }
  };
  $('#c-chave').onclick = modalVerChave;
  $('#c-bk-agora').onclick = async e => {
    e.currentTarget.disabled = true;
    try {
      const r = await chamar('backup_agora');
      if (r.erro_nuvem) aviso('Backup salvo só neste computador: a pasta da nuvem não respondeu.', { erro: true });
      else aviso(r.nuvem ? 'Backup feito e enviado para a nuvem' : 'Backup feito neste computador');
      paginaConfig('backup');
    } catch (er) { erroAviso(er); e.currentTarget.disabled = false; }
  };
  $('#c-bk-pasta').onclick = () => modalPastaBackup(c);
  $('#c-bk-atualizar').onclick = () => paginaConfig('backup');
  $('#c-bk-rest').onclick = modalRestaurar;
  $('#c-tx-mudar').onclick = () => modalTaxas(t);
  $('#c-tx-hist').onclick = () => modalHistoricoTaxas(c.historico_taxas);
  $('#c-nf').onchange = async e => {
    try { await chamar('nf_salvar', e.target.checked, null, null); aviso('Preferência de nota fiscal salva'); }
    catch (er) { erroAviso(er); }
  };
  $('#c-iss-nova').onclick = modalNovaAliquota;
  $$('[data-iss]').forEach(b => b.onclick = async () => {
    if (!await confirmar('Excluir alíquota?', 'Use só se ela foi cadastrada por engano. Atendimentos já registrados não mudam.', { ok: 'Excluir', perigo: true })) return;
    try { await chamar('iss_excluir', b.dataset.iss); aviso('Alíquota excluída'); paginaConfig(); } catch (e) { erroAviso(e); }
  });
  desenharListas(c.listas);
  atualizarStatusBackup(s);
}

function modalAlterarPin() {
  abrirModal({
    titulo: 'Alterar PIN',
    corpo: `<div class="pilha" style="gap:14px">
      <div class="campo"><label>PIN atual</label><input id="m-atual" type="password" inputmode="numeric" class="campo-pin"></div>
      <div class="campo"><label>Novo PIN (4 a 8 números)</label><input id="m-novo" type="password" inputmode="numeric" class="campo-pin"></div>
      <div class="campo"><label>Repita o novo PIN</label><input id="m-novo2" type="password" inputmode="numeric" class="campo-pin"></div></div>`,
    aoAbrir: m => $$('input', m.el).forEach(i => mascarar(i, 'pin')),
    botoes: [{ texto: 'Cancelar' }, {
      texto: 'Alterar PIN', classe: 'btn', principal: true, acao: async m => {
        if ($('#m-novo', m.el).value !== $('#m-novo2', m.el).value) throw new Error('Os novos PINs estão diferentes.');
        await chamar('pin_alterar', $('#m-atual', m.el).value, $('#m-novo', m.el).value);
        estado = await chamar('estado');
        aviso('PIN alterado');
      },
    }],
  });
}

function modalVerChave() {
  abrirModal({
    titulo: 'Chave de recuperação',
    corpo: `<p class="mudo" style="margin-bottom:14px">Por segurança, confirme seu PIN.</p>
      <input id="m-pin" type="password" inputmode="numeric" class="campo-pin" style="max-width:240px">`,
    aoAbrir: m => mascarar($('#m-pin', m.el), 'pin'),
    botoes: [{ texto: 'Cancelar' }, {
      texto: 'Mostrar', classe: 'btn', principal: true, acao: async m => {
        const chave = await chamar('chave_ver', $('#m-pin', m.el).value);
        m.fechar();
        abrirModal({
          titulo: 'Chave de recuperação',
          corpo: `<div class="chave-caixa">${esc(chave)}</div>
            <p class="mudo pequeno" style="margin-top:14px">Necessária para restaurar os dados em outro computador ou criar um PIN novo.</p>`,
          botoes: [
            { texto: `${icone('copiar')} Copiar`, acao: () => { copiar(chave); return false; } },
            { texto: `${icone('impressora')} Imprimir`, acao: () => { imprimirChave(chave); return false; } },
            { texto: 'Fechar', classe: 'btn', principal: true },
          ],
        });
        return false;
      },
    }],
  });
}

function modalPastaBackup(c) {
  let escolhida = c.pasta_nuvem;
  const m = abrirModal({
    titulo: 'Pasta do backup',
    corpo: `<p class="mudo" style="margin-bottom:16px">Escolha uma pasta sincronizada com a nuvem.</p>
      <div class="opcoes" id="m-op">
        ${c.nuvens.map(n => `<button class="opcao" data-pasta="${esc(n.caminho)}">${icone('nuvem')}<span><b>${esc(n.nome)}</b><small>${esc(n.caminho)}</small></span></button>`).join('')}
        <button class="opcao" data-escolher>${icone('pasta')}<span><b>Escolher outra pasta…</b><small id="m-outra">${escolhida && !c.nuvens.some(n => n.caminho === escolhida) ? esc(escolhida) : 'Google Drive, pendrive ou outra pasta'}</small></span></button>
        <button class="opcao" data-pasta="">${icone('alerta')}<span><b>Só neste computador</b><small>Não recomendado</small></span></button>
      </div>
      <div class="campo" style="margin-top:18px"><label>Nome da subpasta</label>
        <input id="m-sub" value="${esc(c.backup.subpasta)}"><span class="ajuda">Criada dentro da pasta escolhida. Ex.: “Consultorio Backup”.</span></div>`,
    aoAbrir: mm => {
      const marcar = () => $$('#m-op .opcao', mm.el).forEach(o => o.classList.toggle('ativo',
        o.dataset.escolher !== undefined ? (escolhida && !c.nuvens.some(n => n.caminho === escolhida)) : o.dataset.pasta === (escolhida || '')));
      $$('#m-op [data-pasta]', mm.el).forEach(o => o.onclick = () => { escolhida = o.dataset.pasta; marcar(); });
      $('#m-op [data-escolher]', mm.el).onclick = async () => {
        const p = await chamar('escolher_pasta');
        if (p) { escolhida = p; $('#m-outra', mm.el).textContent = p; marcar(); }
      };
      marcar();
    },
    botoes: [{ texto: 'Cancelar' }, {
      texto: 'Salvar', classe: 'btn', principal: true, acao: async () => {
        const s = await chamar('backup_pasta', escolhida || '', $('#m-sub', m.el).value);
        aviso(escolhida ? 'Pasta salva e backup enviado' : 'Backup só neste computador');
        atualizarStatusBackup(s);
        paginaConfig('backup');
      },
    }],
  });
  return m;
}

function modalRestaurar() {
  let arquivo = '';
  abrirModal({
    titulo: 'Restaurar um backup',
    corpo: `<div class="faixa alerta" style="margin-bottom:16px">${icone('alerta')}<span>Os dados atuais serão substituídos pelos do backup. Uma cópia de segurança dos dados atuais é guardada antes.</span></div>
      <div class="pilha" style="gap:14px">
        <div class="campo"><label>Arquivo de backup</label>
          <div style="display:flex;gap:8px"><input id="r-arq" placeholder="Nenhum arquivo escolhido" readonly><button class="btn-sec" id="r-escolher">${icone('pasta')} Escolher</button></div></div>
        <div class="campo" id="r-chave-campo" hidden><label>Chave de recuperação</label>
          <input id="r-chave" placeholder="XXXX-XXXX-XXXX-XXXX-XXXX" style="font-family:Consolas,monospace;letter-spacing:1px">
          <span class="ajuda">Este backup veio de outro computador.</span></div>
      </div>`,
    aoAbrir: m => {
      mascarar($('#r-chave', m.el), 'chave');
      const verificar = async () => {
        try { $('#r-chave-campo', m.el).hidden = !(await chamar('precisa_chave', arquivo)); m.erro(''); }
        catch (e) { m.erro(e.message); }
      };
      $('#r-escolher', m.el).onclick = async () => {
        const a = await chamar('escolher_backup');
        if (a) { arquivo = a; $('#r-arq', m.el).value = a; verificar(); }
      };
      if (DEV) { $('#r-arq', m.el).readOnly = false; $('#r-arq', m.el).onchange = e => { arquivo = e.target.value; verificar(); }; }
    },
    botoes: [{ texto: 'Cancelar' }, {
      texto: 'Restaurar', classe: 'btn-perigo', principal: true, acao: async m => {
        if (!arquivo) throw new Error('Escolha o arquivo de backup.');
        const res = await chamar('backup_restaurar', arquivo, $('#r-chave', m.el).value);
        estado = await chamar('estado');
        m.fechar();
        entrar();
        location.hash = '#/inicio';
        aviso(`Backup restaurado: ${res.pacientes} pacientes`);
        res.avisos.forEach(a => aviso(a, { erro: true, tempo: 12000 }));
      },
    }],
  });
}

function modalTaxas(atual) {
  abrirModal({
    titulo: 'Atualizar taxas da maquininha', largo: true,
    corpo: `<p class="mudo" style="margin-bottom:16px">Informe as novas taxas e a partir de quando valem. Atendimentos anteriores a essa data continuam com as taxas antigas.</p>
      <div class="campo" style="max-width:220px;margin-bottom:18px"><label>Valem a partir de</label><input id="t-data" type="date" value="${hojeISO()}"></div>
      <div class="taxas">${atual.taxas.map(x => `<div class="taxa"><span>${esc(x.forma)}</span>
        <div class="sufixo"><input data-forma="${esc(x.forma)}" value="${pct(x.percentual)}" inputmode="decimal"><span>%</span></div></div>`).join('')}</div>`,
    botoes: [{ texto: 'Cancelar' }, {
      texto: 'Salvar novas taxas', classe: 'btn', principal: true, acao: async m => {
        const taxas = {};
        $$('[data-forma]', m.el).forEach(i => {
          const n = lerNumero(i.value);
          if (n == null || n < 0 || n >= 100) throw new Error(`Taxa inválida em ${i.dataset.forma}.`);
          taxas[i.dataset.forma] = n;
        });
        await chamar('taxas_salvar', $('#t-data', m.el).value, taxas);
        aviso('Taxas atualizadas');
        paginaConfig();
      },
    }],
  });
}

function modalHistoricoTaxas(hist) {
  const formas = hist[0].taxas.map(t => t.forma);
  const m = abrirModal({
    titulo: 'Histórico de taxas', largo: true,
    corpo: `<div style="overflow-x:auto"><table class="simples"><thead><tr><th>Forma</th>${hist.map(h => `<th class="num">${h.vigencia > '2000-01-01' ? 'desde ' + dataBR(h.vigencia) : 'Início'}</th>`).join('')}</tr></thead>
      <tbody>${formas.map((f, i) => `<tr><td>${esc(f)}</td>${hist.map(h => `<td class="num">${pct(h.taxas[i].percentual)}%</td>`).join('')}</tr>`).join('')}
      <tr><td></td>${hist.map(h => `<td class="num">${hist.length > 1 ? `<button class="btn-fantasma" style="height:30px;color:var(--perigo)" data-v="${h.vigencia}">Excluir</button>` : ''}</td>`).join('')}</tr></tbody></table></div>`,
    botoes: [{ texto: 'Fechar', classe: 'btn', principal: true }],
  });
  $$('[data-v]', m.el).forEach(b => b.onclick = async () => {
    if (!await confirmar('Excluir tabela de taxas?', 'Use só se ela foi cadastrada por engano.', { ok: 'Excluir', perigo: true })) return;
    try { await chamar('taxas_excluir', b.dataset.v); m.fechar(); aviso('Tabela excluída'); paginaConfig(); }
    catch (e) { erroAviso(e); }
  });
}

function modalNovaAliquota() {
  abrirModal({
    titulo: 'Nova alíquota de ISS',
    corpo: `<p class="mudo" style="margin-bottom:16px">Atendimentos anteriores à data continuam com a alíquota antiga.</p>
      <div class="form"><div class="campo"><label>Nova alíquota</label><div class="sufixo"><input id="i-aliq" inputmode="decimal"><span>%</span></div></div>
      <div class="campo"><label>Vale a partir de</label><input id="i-data" type="date" value="${hojeISO()}"></div></div>`,
    botoes: [{ texto: 'Cancelar' }, {
      texto: 'Salvar', classe: 'btn', principal: true, acao: async m => {
        const n = lerNumero($('#i-aliq', m.el).value);
        if (n == null || n < 0 || n > 20) throw new Error('Alíquota inválida.');
        await chamar('iss_adicionar', n, $('#i-data', m.el).value);
        aviso('Alíquota salva');
        paginaConfig();
      },
    }],
  });
}

function desenharListas(listas) {
  const mods = listas.modalidade;
  const ativos = mods.filter(m => m.ativo);
  // tipos de consulta
  const tab = $('#c-lista-modalidade');
  tab.innerHTML = mods.length ? mods.map((x, i) => `<tr class="${x.ativo ? '' : 'inativo'}">
      <td><b style="font-weight:500">${esc(x.nome)}</b>${x.ativo ? '' : ' <span class="etiqueta cinza">oculto</span>'}</td>
      <td class="acoes">
        <button class="btn-fantasma" data-mover="${x.id}" data-d="-1" title="Subir" ${i ? '' : 'disabled'}>${icone('subir')}</button>
        <button class="btn-fantasma" data-mover="${x.id}" data-d="1" title="Descer" ${i < mods.length - 1 ? '' : 'disabled'}>${icone('descer')}</button>
        <button class="btn-fantasma" data-editar="${x.id}" title="Renomear">${icone('lapis')}</button>
        <button class="btn-fantasma" data-alternar="${x.id}" title="${x.ativo ? 'Ocultar das opções' : 'Mostrar nas opções'}">${icone(x.ativo ? 'olhoFechado' : 'olho')}</button>
      </td></tr>`).join('') : `<tr><td class="mudo">Nenhum tipo de consulta.</td></tr>`;
  $$('[data-editar]', tab).forEach(b => b.onclick = () => modalItemLista('modalidade', mods.find(x => x.id == b.dataset.editar)));

  // convênios × valores
  const convs = listas.convenio;
  const box = $('#c-convenios');
  box.innerHTML = `<div class="tabela-rolagem"><table class="tabela-precos">
    <thead><tr><th>Convênio</th>${ativos.map(m => `<th class="num">${esc(m.nome)}</th>`).join('')}<th></th></tr></thead>
    <tbody>${convs.map((cv, i) => `<tr class="${cv.ativo ? '' : 'inativo'}" data-conv="${cv.id}">
      <td><b style="font-weight:500">${esc(cv.nome)}</b>${cv.fixo ? ' <span class="etiqueta verde">padrão</span>' : ''}${cv.ativo ? '' : ' <span class="etiqueta cinza">oculto</span>'}</td>
      ${ativos.map(m => `<td class="num">${cv.precos[m.nome] != null ? moeda(cv.precos[m.nome]) : '<span class="fraco">—</span>'}</td>`).join('')}
      <td class="acoes">
        ${cv.fixo ? '' : `
        <button class="btn-fantasma" data-mover="${cv.id}" data-d="-1" title="Subir" ${i > 1 ? '' : 'disabled'}>${icone('subir')}</button>
        <button class="btn-fantasma" data-mover="${cv.id}" data-d="1" title="Descer" ${i < convs.length - 1 ? '' : 'disabled'}>${icone('descer')}</button>`}
        <button class="btn-fantasma" data-editar-conv="${cv.id}" title="Editar valores">${icone('lapis')}</button>
        ${cv.fixo ? '' : `
        <button class="btn-fantasma" data-alternar="${cv.id}" title="${cv.ativo ? 'Ocultar das opções' : 'Mostrar nas opções'}">${icone(cv.ativo ? 'olhoFechado' : 'olho')}</button>
        <button class="btn-fantasma perigo" data-excluir-conv="${cv.id}" title="Excluir convênio">${icone('lixo')}</button>`}
      </td></tr>`).join('')}</tbody></table></div>
    <p class="mudo pequeno" style="margin-top:10px">“—” = sem valor configurado: o campo valor fica vazio para você digitar.</p>`;
  $$('[data-editar-conv]', box).forEach(b => b.onclick = () => modalConvenio(convs.find(x => x.id == b.dataset.editarConv), ativos));
  $$('[data-excluir-conv]', box).forEach(b => b.onclick = async () => {
    const cv = convs.find(x => x.id == b.dataset.excluirConv);
    const n = await chamar('convenio_pacientes', cv.nome);
    if (!await confirmar(`Excluir ${cv.nome}?`, `O convênio e seus valores saem das opções.${n ? ` <b>${n} paciente(s)</b> cadastrado(s) com ele passam para <b>Particular</b>.` : ''} Atendimentos já registrados mantêm o nome do convênio.<br><br>Se for só deixar de usar por um tempo, prefira <b>ocultar</b>.`, { ok: 'Excluir', perigo: true })) return;
    try { await chamar('convenio_excluir', cv.id); aviso('Convênio excluído'); recarregar(); } catch (e) { erroAviso(e); }
  });

  $$('#c-convenios [data-mover], #c-lista-modalidade [data-mover]').forEach(b => b.onclick = async () => { await chamar('lista_mover', b.dataset.mover, Number(b.dataset.d)); recarregar(); });
  $$('#c-convenios [data-alternar], #c-lista-modalidade [data-alternar]').forEach(b => b.onclick = async () => {
    try { await chamar('lista_alternar', b.dataset.alternar); recarregar(); } catch (e) { erroAviso(e); }
  });
  $$('[data-add=modalidade]').forEach(b => b.onclick = () => modalItemLista('modalidade'));
  $$('[data-add-conv]').forEach(b => b.onclick = () => modalConvenio(null, ativos));
}
async function recarregarListas() { desenharListas((await chamar('config_obter')).listas); }
const recarregar = recarregarListas;

function modalConvenio(cv, mods) {
  const fixo = cv?.fixo;
  const campos = {};
  abrirModal({
    titulo: cv ? (fixo ? 'Valores do Particular' : `Editar ${cv.nome}`) : 'Novo convênio',
    corpo: `<div class="pilha" style="gap:16px">
      ${fixo ? `<p class="mudo">Particular é o padrão do sistema: não pode ser renomeado nem excluído.</p>`
        : `<div class="campo"><label>Nome do convênio</label><input id="cv-nome" value="${esc(cv?.nome || '')}" placeholder="Ex.: Unimed"></div>`}
      <div><div class="rotulo-secao" style="margin-bottom:8px">Valor de cada consulta</div>
        ${mods.length ? `<div class="precos-grade">${mods.map(m => `<div class="campo"><label>${esc(m.nome)}</label><input data-mod="${m.id}" class="moeda" style="height:44px;font-size:16px"></div>`).join('')}</div>
        <span class="ajuda">Deixe R$ 0,00 quando não houver valor fixo.</span>` : '<p class="mudo">Cadastre os tipos de consulta primeiro.</p>'}</div>
      ${cv && !fixo ? `<p class="mudo pequeno">Renomear também atualiza os pacientes e atendimentos com este convênio.</p>` : ''}</div>`,
    aoAbrir: m => {
      $$('[data-mod]', m.el).forEach(i => { campos[i.dataset.mod] = campoMoeda(i, cv?.precos[mods.find(x => x.id == i.dataset.mod).nome] || 0); });
      setTimeout(() => (fixo ? $('[data-mod]', m.el) : $('#cv-nome', m.el))?.focus(), 50);
    },
    botoes: [{ texto: 'Cancelar' }, {
      texto: 'Salvar', classe: 'btn', principal: true, acao: async m => {
        const precos = {};
        for (const [id, c] of Object.entries(campos)) precos[id] = c.obter() || null;
        await chamar('convenio_salvar', fixo ? cv.nome : $('#cv-nome', m.el).value, precos, cv?.id || null);
        await recarregarListas();
        aviso(cv ? 'Valores salvos' : 'Convênio cadastrado');
      },
    }],
  });
}

function modalItemLista(tipo, item = null) {
  abrirModal({
    titulo: item ? 'Renomear tipo de consulta' : 'Novo tipo de consulta',
    corpo: `<div class="pilha" style="gap:14px">
      <div class="campo"><label>Nome</label><input id="l-nome" value="${esc(item?.nome || '')}" placeholder="Ex.: Retorno"></div>
      <p class="mudo pequeno">${item ? 'Renomear também atualiza os atendimentos já registrados com este nome.' : 'Depois, defina o valor deste tipo no Particular e em cada convênio.'}</p></div>`,
    aoAbrir: m => setTimeout(() => $('#l-nome', m.el).focus(), 50),
    botoes: [{ texto: 'Cancelar' }, {
      texto: 'Salvar', classe: 'btn', principal: true, acao: async m => {
        await chamar('lista_salvar', tipo, $('#l-nome', m.el).value, null, item?.id || null);
        await recarregarListas();
        aviso('Salvo');
      },
    }],
  });
}

/* =====================================================================
   Atualização do sistema
   ===================================================================== */
let novaVersao = null, podeInstalar = false;

async function verificarAtualizacao(forcar) {
  let r;
  try { r = await chamar('atualizacao_verificar', !!forcar); }
  catch (e) { if (forcar) throw e; return null; }
  novaVersao = r.nova; podeInstalar = r.pode_instalar;
  const b = $('#btn-atualizacao');
  if (novaVersao) {
    b.innerHTML = `${icone('estrela')}<span>Nova versão ${esc(novaVersao.versao)}${novaVersao.teste ? ' (teste)' : ''}</span>`;
    b.hidden = false;
    b.onclick = modalAtualizacao;
    if (location.hash === '#/inicio' && !$('#i-atualizar') && !$('#modais').children.length) rota();
  } else b.hidden = true;
  return r;
}

function notasHtml(texto) {
  const linhas = (texto || '').split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  if (!linhas.length) return '<p class="mudo">Melhorias e correções.</p>';
  return `<ul class="novidades">${linhas.map(l => `<li>${esc(l.replace(/^[-*•]\s*/, '').replace(/\*\*/g, ''))}</li>`).join('')}</ul>`;
}

function modalAtualizacao() {
  const n = novaVersao;
  if (!n) return;
  const m = abrirModal({
    titulo: `Nova versão ${n.versao}`,
    corpo: `
      ${n.teste ? `<div class="faixa alerta" style="margin-bottom:12px">${icone('ajustes')}<span><b>Versão de teste</b> (pré-release) — aparece só porque o modo desenvolvedor está ativo.</span></div>` : ''}
      <p class="mudo" style="margin-bottom:12px">Você está na versão ${esc(estado.versao)}${n.publicada ? ` · publicada em ${dataBR(n.publicada)}` : ''}. O que há de novo:</p>
      ${notasHtml(n.notas)}
      <div id="atu-passos" style="margin-top:18px">
        <div class="faixa info">${icone('escudo')}<span>Antes de atualizar é feito um backup. O sistema fecha e abre de novo sozinho em alguns segundos — seus dados continuam os mesmos.</span></div>
      </div>`,
    botoes: [
      { texto: 'Agora não' },
      { texto: `${icone('baixar')} Atualizar agora`, classe: 'btn', principal: true, acao: async mm => { await instalar(mm); return false; } },
    ],
  });
  async function instalar(mm) {
    if (!podeInstalar) throw new Error('A instalação automática só funciona no programa instalado (executável do Windows).');
    $$('.modal-rodape button', mm.el).forEach(b => { b.disabled = true; });
    const passos = $('#atu-passos', mm.el);
    passos.innerHTML = `<p style="margin-bottom:8px" id="atu-txt">Baixando a versão ${esc(n.versao)}…</p><div class="barra-progresso"><div id="atu-barra"></div></div>`;
    try {
      await chamar('atualizacao_baixar');
      for (; ;) {
        await new Promise(r => setTimeout(r, 400));
        const st = await chamar('atualizacao_status');
        if (st.total) $('#atu-barra', mm.el).style.width = Math.min(100, st.feito / st.total * 100) + '%';
        if (st.estado === 'erro') throw new Error(st.erro);
        if (st.estado === 'pronto') break;
      }
      $('#atu-txt', mm.el).textContent = 'Fazendo backup e reiniciando…';
      await chamar('atualizacao_instalar');
      document.body.innerHTML = `<div style="height:100vh;display:grid;place-items:center;font-family:var(--fonte);color:var(--texto-2)">
        <div style="text-align:center">${icone('restaurar')}<h2 style="margin-top:12px;color:var(--texto)">Atualizando…</h2><p>O sistema vai abrir de novo em alguns segundos.</p></div></div>`;
    } catch (e) {
      $$('.modal-rodape button', mm.el).forEach(b => { b.disabled = false; });
      passos.innerHTML = '';
      throw e;
    }
  }
}
