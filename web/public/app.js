// Painel da carteira Campanhas. Só lê /api/painel (results/painel.json do repositório de dados) e desenha.
// Nenhuma chamada daqui grava nada: o site não tem como enviar ordens.
'use strict';
const LOCAL = ['localhost', '127.0.0.1'].includes(location.hostname);
const FONTE = LOCAL ? 'painel.local.json' : '/api/painel';
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const nf = (x, d = 2) => x == null || isNaN(x) ? '—' : Number(x).toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d });
const usd = (x, d = 2) => x == null ? '—' : nf(x, d);
const sgn = (x, d = 2) => x == null ? '—' : (x > 0 ? '+' : x < 0 ? '−' : '') + nf(Math.abs(x), d);
const pct = (x, d = 1) => x == null ? '—' : sgn(100 * x, d) + '%';
const cls = x => x > 0 ? 'up' : x < 0 ? 'dn' : '';
const dm = s => s ? `${s.slice(8, 10)}/${s.slice(5, 7)}` : '—';
const dmy = s => s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : '—';
const MOM = { pre: 'Pré', fim: 'Fim', pos: 'Pós' };
const sig = s => s.replace('.', '').slice(0, 4);
let D = null, aba = 'geral';
// A CSP do site bloqueia style="..." no HTML; aqui ele vira data-s e é aplicado pelo JS, que a CSP permite.
function poe(el, html) {
  el.innerHTML = html.replace(/ style="/g, ' data-s="');
  el.querySelectorAll('[data-s]').forEach(e => { e.style.cssText = e.dataset.s; e.removeAttribute('data-s'); });
}
const estado = { faixa: '1M', btModo: 'lin', filtroG: 'Todos', ordAcoes: ['pool', -1] };

// ---------- gráfico de linha com tooltip ----------
function linha(el, series, { log = false, h = 260, area = true, fmtY = v => nf(v, 0) } = {}) {
  const W = Math.max(320, el.clientWidth || 600), H = h, pl = 44, pr = 10, pt = 10, pb = 22;
  const all = series.flatMap(s => s.pts).filter(p => p[1] != null);
  if (!all.length) { poe(el, '<div class="vazio">Sem dados.</div>'); return; }
  const ts = all.map(p => +new Date(p[0])), t0 = Math.min(...ts), t1 = Math.max(...ts);
  const f = v => log ? Math.log(Math.max(v, 1)) : v;
  let y0 = Math.min(...all.map(p => f(p[1]))), y1 = Math.max(...all.map(p => f(p[1])));
  if (y0 === y1) { y0 -= 1; y1 += 1; } const pad = (y1 - y0) * .08; y0 -= pad; y1 += pad;
  const X = t => pl + (t1 === t0 ? (W - pl - pr) / 2 : (t - t0) / (t1 - t0) * (W - pl - pr));
  const Y = v => pt + (1 - (f(v) - y0) / (y1 - y0)) * (H - pt - pb);
  let g = '', defs = '';
  for (let i = 0; i <= 3; i++) {
    const yv = y0 + (y1 - y0) * i / 3, val = log ? Math.exp(yv) : yv, y = Y(val);
    g += `<line x1="${pl}" x2="${W - pr}" y1="${y}" y2="${y}" stroke="rgba(255,255,255,.06)"/><text x="${pl - 6}" y="${y + 3}" text-anchor="end">${esc(fmtY(val))}</text>`;
  }
  const anos = t1 - t0 > 400 * 864e5;
  for (let i = 0; i <= 4; i++) {
    const t = t0 + (t1 - t0) * i / 4, d = new Date(t).toISOString().slice(0, 10);
    g += `<text x="${X(t)}" y="${H - 4}" text-anchor="${i === 0 ? 'start' : i === 4 ? 'end' : 'middle'}">${anos ? d.slice(0, 4) : dm(d)}</text>`;
  }
  series.forEach((s, k) => {
    const pts = s.pts.filter(p => p[1] != null).map(p => [X(+new Date(p[0])), Y(p[1])]);
    if (!pts.length) return;
    const l = pts.map(p => p.join(',')).join(' ');
    if (area && s.area) {
      defs += `<linearGradient id="ga${k}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${s.cor}" stop-opacity=".45"/><stop offset="1" stop-color="${s.cor}" stop-opacity="0"/></linearGradient>`;
      g += `<path d="M${pts[0][0]},${H - pb} L${l} L${pts[pts.length - 1][0]},${H - pb}Z" fill="url(#ga${k})"/>`;
    }
    g += `<polyline points="${l}" fill="none" stroke="${s.cor}" stroke-width="${s.w || 2}" ${s.dash ? 'stroke-dasharray="5 5"' : ''} stroke-linejoin="round"/>`;
    if (s.ponto) { const p = pts[pts.length - 1]; g += `<circle cx="${p[0]}" cy="${p[1]}" r="5" fill="#050505" stroke="${s.cor}" stroke-width="2"/>`; }
  });
  poe(el, `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}"><defs>${defs}</defs>${g}<line class="cx" y1="${pt}" y2="${H - pb}" stroke="rgba(255,255,255,.25)" style="display:none"/></svg>`);
  const svg = el.firstChild, cx = svg.querySelector('.cx'), tip = $('#tip');
  svg.onmousemove = e => {
    const r = svg.getBoundingClientRect(), x = (e.clientX - r.left) * W / r.width;
    const t = t0 + (x - pl) / (W - pl - pr) * (t1 - t0);
    const linhas = series.map(s => {
      let best = null; for (const p of s.pts) if (p[1] != null && (!best || Math.abs(+new Date(p[0]) - t) < Math.abs(+new Date(best[0]) - t))) best = p;
      return best && `<div><span style="color:${s.cor}">●</span> ${esc(s.nome)}: <b>${usd(best[1])}</b> <span class="m">${dmy(best[0])}</span></div>`;
    }).filter(Boolean);
    cx.setAttribute('x1', x); cx.setAttribute('x2', x); cx.style.display = '';
    poe(tip, linhas.join('')); tip.style.display = 'block';
    tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 10) + 'px'; tip.style.top = (e.clientY + 14) + 'px';
  };
  svg.onmouseleave = () => { cx.style.display = 'none'; tip.style.display = 'none'; };
}

function spark(v, w = 64, h = 22, cor = '#fff') {
  const s = (v || []).filter(x => x != null); if (s.length < 2) return '';
  const a = Math.min(...s), b = Math.max(...s) || 1;
  const pts = s.map((x, i) => `${(i / (s.length - 1) * w).toFixed(1)},${(h - 2 - (x - a) / ((b - a) || 1) * (h - 4)).toFixed(1)}`).join(' ');
  return `<svg width="${w}" height="${h}"><polyline fill="none" stroke="${cor}" stroke-width="1.4" points="${pts}"/></svg>`;
}

const corte = (pts, faixa) => {
  if (faixa === 'Tudo' || !pts.length) return pts;
  const dias = { '1S': 7, '1M': 31, '3M': 92, '1A': 366 }[faixa];
  const fim = +new Date(pts[pts.length - 1][0]);
  const r = pts.filter(p => +new Date(p[0]) >= fim - dias * 864e5);
  return r.length >= 2 ? r : pts.slice(-2);
};
const seg = (nome, opcoes, atual) => `<div class="seg" data-seg="${nome}">${opcoes.map(o => `<b class="${o[0] === atual ? 'on' : ''}" data-v="${o[0]}">${o[1]}</b>`).join('')}</div>`;

// ---------- blocos ----------
function venda(p) {   // venda que vale: no pre e no pos vem em p.venda (próximo pregão); no fim, em p.nivel (a que valeu hoje)
  const v = p.venda, dia = D.momento === 'pos' ? 'no próximo pregão' : 'hoje';
  if (v && v.preco) return { preco: v.preco, sinal: true, txt: `venda stop ${dia}: ${usd(v.preco)} (sinal: ${(v.sinais || []).join(', ')})`, v };
  if (!v && p.nivel && p.por === 'sinal') return { preco: p.nivel, sinal: true, txt: `venda stop de hoje: ${usd(p.nivel)} (sinal de venda)` };
  return { preco: p.stop, sinal: false, txt: `sem sinal de venda: vale o stop, ${usd(p.stop)}`, v };
}

function regua(p) {   // linha de preço: do stop (esquerda) até 3x o risco acima da entrada, ou mais se o preço passar disso; a bolinha é o preço atual
  const st = p.stop, c = p.ultimo, en = p.entrada, vd = venda(p), pnl = p.qtd * (c - en), sai = p.qtd * (vd.preco - en);
  const lo = Math.min(st, c), hi = Math.max(en + 3 * (en - st), c + 0.4 * (en - st), vd.preco), X = v => (2 + (v - lo) / ((hi - lo) || 1) * 95).toFixed(2);
  const a = Math.min(X(en), X(c)), b = Math.max(X(en), X(c));
  return `<div class="pos">
    <div class="lab"><b>${esc(p.sym)} · ${esc(p.setup)}</b><span class="${cls(pnl)}">${sgn(pnl)} USD · ${pct(c / en - 1)}</span></div>
    <div class="m" style="margin-top:4px">${p.qtd} ações · ${dm(p.data)} · risco ${usd(p.qtd * (en - st))} USD · ${p.pregoes} ${p.pregoes === 1 ? 'pregão' : 'pregões'}</div>
    <div class="rule"><u class="${c >= en ? 'g' : 'p'}" style="left:${a}%;width:${b - a}%"></u><i class="st" style="left:${X(st)}%"></i><i style="left:${X(en)}%"></i>${vd.sinal ? `<i class="v" style="left:${X(vd.preco)}%"></i>` : ''}<em style="left:${X(c)}%"></em></div>
    <div class="marcas"><span><i class="st"></i>stop ${usd(st)}</span><span><i></i>entrada ${usd(en)}</span>${vd.sinal ? `<span><i class="v"></i>venda ${usd(vd.preco)}</span>` : ''}<span><i class="ag"></i>agora ${usd(c)}</span></div>
    <div class="m vd ${vd.sinal ? 'orx' : ''}">${esc(vd.txt)}</div>
    <div class="m">${c > vd.preco ? `Se cair ${pct(1 - vd.preco / c).replace('+', '')} até lá, sai com ${sgn(sai)} USD.` : 'O preço já está nesse nível ou abaixo.'}${vd.v && vd.v.gap ? ` Se abrir acima de ${usd(vd.v.maxima)}, a venda stop sobe para ${usd(vd.v.gap)}.` : ''}</div>
    ${p.alerta ? `<div class="m orx" style="margin-top:8px">Alerta do scan: ${esc({ vender: 'vender no fechamento', saida: 'saída no fechamento', stop: 'chegou ao stop / venda stop' }[p.alerta] || p.alerta)}</div>` : ''}
  </div>`;
}

function tabelaTrades(ts, lim) {
  if (!ts.length) return '<div class="vazio">Nenhum trade encerrado ainda.</div>';
  const l = lim ? ts.slice(0, lim) : ts;
  return `<div class="tbl"><table><thead><tr><th>Ação</th><th>Gatilho</th><th>Entrada</th><th>Saída</th><th>Qtd</th><th>Motivo</th><th>Dias</th><th class="r">Resultado</th><th class="r">% banca</th></tr></thead><tbody>
  ${l.map(t => `<tr><td><b>${esc(t.sym)}</b></td><td>${esc(t.gatilho)}</td><td>${dm(t.data)} · ${usd(t.entrada)}</td><td>${dm(t.data_saida)} · ${usd(t.saida)}</td><td>${t.qtd}</td><td>${esc(t.motivo || '—')}</td><td>${t.dias ?? '—'}</td><td class="r ${cls(t.pnl)}">${sgn(t.pnl)}</td><td class="r ${cls(t.pnl)}">${pct(t.pnl / D.config.banca, 2)}</td></tr>`).join('')}
  </tbody></table></div>`;
}

function tabelaOrdens() {
  if (!D.ordens.length) return '<div class="vazio">Nenhuma ordem de compra para o próximo pregão.</div>';
  return `<div class="tbl"><table><thead><tr><th>Ação</th><th>Gatilho</th><th>Compra stop</th><th>Stop</th><th>Qtd</th><th>Caixa paga</th><th>Condição</th></tr></thead><tbody>
  ${D.ordens.map(o => `<tr><td><b>${esc(o.sym)}</b></td><td>${esc(o.setup)}</td><td>${usd(o.preco)}</td><td>${usd(o.stop)}</td><td>${o.qtd}</td><td class="${o.qtd_caixa < o.qtd ? 'dn' : ''}">${o.qtd_caixa}</td><td class="m">${esc(o.condicao || (o.cancela ? 'cancela se perder ' + usd(o.cancela) : '—'))}${o.estado ? ' · ' + esc(o.estado) : ''}</td></tr>`).join('')}
  </tbody></table></div><p class="m" style="margin-top:10px">Informativo: são as ordens que o scan calculou. Este site não envia nada.</p>`;
}

function statsCards(s, b) {
  const it = [['Trades encerrados', s.n, b && b.n, x => x ?? 0], ['Acerto', s.acerto, b && b.acerto, x => pct(x, 0).replace('+', '')],
    ['Profit factor', s.pf, b && b.pf, x => nf(x, 2)], ['Ganho ÷ perda média', s.rr, b && b.rr, x => nf(x, 2)],
    ['Resultado', s.total, b && b.total, x => sgn(x, 0) + ' USD'], ['Retorno sobre a banca', s.retorno, b && b.retorno, x => pct(x, 1)],
    ['Ganho médio', s.ganho_medio, b && b.ganho_medio, x => usd(x)], ['Perda média', s.perda_media, b && b.perda_media, x => usd(x)],
    ['Drawdown máx.', s.dd, b && b.dd, x => pct(x, 1).replace('+', '')], ['Média por trade', s.medio, b && b.medio, x => sgn(x)],
    ['Melhor trade', s.melhor, b && b.melhor, x => sgn(x)], ['Pior trade', s.pior, b && b.pior, x => sgn(x)]];
  return `<div class="stats">${it.map(([n, v, bv, f]) => `<div class="card"><small>${n}</small><b>${s.n ? f(v) : '—'}</b><span class="m">backtest: ${bv == null ? '—' : f(bv)}</span></div>`).join('')}</div>`;
}

function proximoScan() {
  const ny = new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' }));
  const H = [[7, 50, 'Pré'], [15, 30, 'Fim'], [16, 30, 'Pós']];
  for (let k = 0; k < 8; k++) {
    const d = new Date(ny); d.setDate(d.getDate() + k);
    if (d.getDay() === 0 || d.getDay() === 6) continue;
    for (const [h, m, n] of H) { const x = new Date(d); x.setHours(h, m, 0, 0); if (x > ny) return `${n} ${k === 0 ? '' : k === 1 ? 'amanhã ' : dm(x.toISOString().slice(0, 10)) + ' '}${h}:${String(m).padStart(2, '0')}`; }
  }
  return '—';
}

// ---------- abas ----------
const V = {};
V.geral = () => {
  const c = D.caixa, cfg = D.config, abertas = new Set(D.posicoes.map(p => p.sym)), comOrdem = {};
  D.ordens.forEach(o => (comOrdem[o.sym] = comOrdem[o.sym] || []).push(o.setup));
  const ac = Object.fromEntries(D.acoes.map(a => [a.sym, a]));
  const poolRows = D.pool.atual.map(p => {
    const a = ac[p.sym] || {}, ab = abertas.has(p.sym);
    return `<div class="row ${ab ? 'hl' : ''}"><div class="ic ${ab ? 'o' : ''}">${esc(sig(p.sym))}</div><div class="grow">${esc(p.sym)}<div class="m">${ab ? 'posição aberta' : comOrdem[p.sym] ? esc(comOrdem[p.sym].join(' + ').toLowerCase()) + ' armado' : 'sem ordem'}</div></div>${spark(a.serie, 58, 20, ab ? '#fff' : '#888')}<div class="r">${usd(a.ultimo)}<div class="m ${cls(a.dia)}">${pct((a.dia || 0) / 100, 1)}</div></div></div>`;
  }).join('');
  return `
  <div class="heroW">
    <div class="floats">
      <div class="float">Pool <b>${D.pool.atual.length}/${cfg.universo}</b></div>
      <div class="float">Risco/trade <b>${cfg.risco} USD</b></div>
      <div class="float">Último scan <b>${MOM[D.momento] || ''} ${dm(D.scan.slice(0, 10))} ${D.scan.slice(11, 16)}</b></div>
      <div class="float">Próximo scan <b>${proximoScan()}</b></div>
    </div>
    <div class="hero">
      <small>Carteira real · ${esc(cfg.setup)} · desde ${dmy(cfg.inicio)}</small>
      <h1>${usd(c.patrimonio)} <span>USD</span></h1>
      <div class="sub">Banca de ${usd(c.banca, 0)} USD · realizado ${sgn(c.realizado)} · aberto ${sgn(c.aberto)}</div>
      <div class="chg"><span class="tag">Retorno <b class="${cls(c.retorno)}">${pct(c.retorno)}</b></span><span class="tag">Drawdown <b>${pct(c.dd).replace('+', '')}</b></span><span class="tag or">${D.posicoes.length} ${D.posicoes.length === 1 ? 'posição aberta' : 'posições abertas'}</span></div>
    </div>
  </div>
  <div class="trio">
    <div class="col">
    <div class="card"><h3>Pool atual <span>${cfg.universo} ações</span></h3>${poolRows || '<div class="vazio">Pool vazio.</div>'}</div>
    <div class="card"><h3>Caixa <span>regra do backtest</span></h3>
      <div class="row hl"><div class="grow">Banca inicial</div><div class="r">${usd(c.banca)}</div></div>
      <div class="row"><div class="grow">Realizado</div><div class="r ${cls(c.realizado)}">${sgn(c.realizado)}</div></div>
      <div class="row"><div class="grow">Em posições (preço de entrada)</div><div class="r">${sgn(-c.em_posicoes)}</div></div>
      <div class="row"><div class="grow">Risco aberto até os stops</div><div class="r">${usd(c.risco_aberto)}</div></div>
      <div class="row hl"><div class="grow"><b>Livre</b><div class="m">${c.livre < 0 ? 'ordens novas ficam sem caixa' : 'disponível para ordens novas'}</div></div><div class="r ${cls(c.livre)}"><b>${usd(c.livre)}</b></div></div>
    </div>
    </div>
    <div class="card graf">${seg('faixa', [['1S', '1S'], ['1M', '1M'], ['3M', '3M'], ['1A', '1A'], ['Tudo', 'Tudo']], estado.faixa)}
      <div class="big">${usd(c.patrimonio)} <span>USD</span></div><div class="m">Patrimônio (caixa + posições a mercado)</div>
      <div class="chartbox" id="chMini" style="margin-top:12px"></div></div>
  </div>
  <section class="sec"><h2>Posições e ordens</h2><p class="lead">O que está aberto e o que o scan calculou para o próximo pregão</p>
    <div class="two"><div class="card"><h3>Abertas <span>${D.posicoes.length}</span></h3>${D.posicoes.map(regua).join('') || '<div class="vazio">Nenhuma posição aberta.</div>'}</div>
    <div class="card"><h3>Ordens do scan <span>${MOM[D.momento] || ''} ${dm(D.scan.slice(0, 10))}</span></h3>${tabelaOrdens()}</div></div>
    <div class="card gap18"><h3>Últimos trades encerrados <span data-ir="trades" style="cursor:pointer">ver todos</span></h3>${tabelaTrades(D.trades, 5)}</div>
  </section>`;
};
V.geral.depois = () => { const el = $('#chMini'); linha(el, [{ nome: 'Patrimônio', pts: corte(D.curva, estado.faixa), cor: '#ffffff', area: true, ponto: true }], { h: Math.max(220, el.clientHeight - 4), fmtY: v => nf(v / 1000, 1) + 'k' }); };

V.trades = () => {
  const gs = ['Todos', ...new Set(D.trades.map(t => t.gatilho))];
  const ts = D.trades.filter(t => estado.filtroG === 'Todos' || t.gatilho === estado.filtroG);
  const tot = ts.reduce((a, t) => a + t.pnl, 0);
  return `<section class="sec page-top"><h2>Trades</h2><p class="lead">Cada execução registrada na carteira real desde ${dmy(D.config.inicio)}</p>
    <div class="card"><h3>Posições abertas <span>${D.posicoes.length}</span></h3><div class="two">${D.posicoes.map(regua).join('') || '<div class="vazio">Nenhuma posição aberta.</div>'}</div></div>
    <div class="card gap18"><h3>Encerrados <span>${ts.length} · ${sgn(tot)} USD</span></h3>
      <div class="filtro">${seg('filtroG', gs.map(g => [g, g]), estado.filtroG)}</div>${tabelaTrades(ts)}</div>
    <div class="card gap18"><h3>Patrimônio diário</h3><div id="chTr"></div></div></section>`;
};
V.trades.depois = () => linha($('#chTr'), [{ nome: 'Patrimônio', pts: D.curva, cor: '#ff6a2a', area: true, ponto: true }], { h: 240 });

V.robo = () => {
  const x = D.robo;
  if (!x) return `<section class="sec page-top"><h2>Você × robô</h2><p class="lead">O robô ainda não rodou. O primeiro pregão aparece aqui depois do scan Pós.</p></section>`;
  const k = (n, v) => `<div class="card"><small>${n}</small><b class="${cls(v)}">${sgn(v, 0)} USD</b><span class="m">${pct(v / D.config.banca)} da banca</span></div>`;
  const l = t => t ? `${t.qtd} × ${usd(t.entrada)}${t.saida ? ` → ${usd(t.saida)}` : ''}<div class="m">${esc(t.gatilho)} · ${esc(t.motivo || '—')}</div>` : '—';
  const r = t => `<td class="r ${t ? cls(t.pnl) : ''}">${t ? sgn(t.pnl) : '—'}</td>`;
  return `<section class="sec page-top"><h2>Você × robô</h2><p class="lead">O robô segue o scan à risca com a mesma banca. O dia é refeito depois do fechamento com as barras de 5 min · ${dmy(x.inicio)} a ${dmy(x.ate)}</p>
    <div class="stats">${k('Você', x.voce)}${k('Robô', x.robo)}${k('34 ações compradas e mantidas', x.benchmark)}</div>
    <div class="card gap18"><h3>Resultado acumulado <span>USD, com as abertas a mercado</span></h3><div id="chRobo"></div>
      <div class="legend"><span><i style="background:#ffffff"></i>Você</span><span><i style="background:#ff6a2a"></i>Robô</span></div>
      <p class="m" style="margin-top:10px">Simulação sem corretagem: preços do diário, ordem dos acontecimentos pelo 5 min.${x.atrasado ? ' <b class="orx">Falta o 5 min do último pregão: a comparação para em ' + dmy(x.ate) + '.</b>' : ''}</p></div>
    <div class="card gap18"><h3>Trade a trade <span>${x.trades.length}</span></h3>${x.trades.length ? `<div class="tbl"><table><thead><tr><th>Ação</th><th>Compra</th><th>Diferença</th><th>Você</th><th class="r">USD</th><th>Robô</th><th class="r">USD</th></tr></thead><tbody>
      ${x.trades.map(t => `<tr><td><b>${esc(t.sym)}</b></td><td>${dm(t.data)}</td><td class="${t.dif === 'igual' ? 'm' : 'orx'}">${esc(t.dif)}</td><td>${l(t.voce)}</td>${r(t.voce)}<td>${t.robo ? l(t.robo) : t.porque ? 'não entrou' : '—'}${t.porque ? `<div class="pq">${esc(t.porque)}</div>` : ''}</td>${r(t.robo)}</tr>`).join('')}
    </tbody></table></div>` : '<div class="vazio">Nenhuma compra desde o início.</div>'}</div>
    ${x.avisos.length ? `<div class="card gap18"><h3>Avisos do robô <span>últimos ${x.avisos.length}</span></h3><div class="tbl"><table><tbody>${x.avisos.map(([q, a]) => `<tr><td>${dm(q)} ${esc(q.slice(11, 16))}</td><td style="white-space:normal">${esc(a)}</td></tr>`).join('')}</tbody></table></div></div>` : ''}</section>`;
};
V.robo.depois = () => { const x = D.robo; if (x) linha($('#chRobo'), [{ nome: 'Você', pts: x.curva_voce, cor: '#ffffff', ponto: true }, { nome: 'Robô', pts: x.curva_robo, cor: '#ff6a2a', ponto: true }], { h: 260 }); };

V.pool = () => {
  const [k, dir] = estado.ordAcoes;
  const val = a => k === 'pool' ? (a.aberta ? 2 : a.pool ? 1 : 0) : a[k];
  const acoes = [...D.acoes].sort((a, b) => { const x = val(a), y = val(b); return (x > y ? 1 : x < y ? -1 : a.sym.localeCompare(b.sym)) * (x === y ? 1 : dir); });
  const ac = Object.fromEntries(D.acoes.map(a => [a.sym, a]));
  const th = (c, n) => `<th class="s" data-ord="${c}">${n}${k === c ? (dir > 0 ? ' ↑' : ' ↓') : ''}</th>`;
  return `<section class="sec page-top"><h2>Pool</h2><p class="lead">${D.pool.atual.length} ações recebem entradas entre as ${D.config.universo} da lista · fechamento de ${dmy(D.fech)}</p>
    ${D.pool.provisorio ? `<div class="card" style="margin-bottom:18px"><h3>Pool provisório <span>se fechar como está</span></h3><div class="chips">${D.pool.provisorio.map(s => `<span>${esc(s)}</span>`).join('')}</div></div>` : ''}
    <div class="three">${D.pool.atual.map(p => { const a = ac[p.sym] || {}; return `<div class="card"><h3>${esc(p.sym)} <span class="badge ${a.lens === 'alta' ? 'alta' : a.lens === 'baixa' ? 'baixa' : ''}">LENS ${esc(a.lens || '?')}</span></h3>
      <div class="lab"><div class="big" style="margin:0">${usd(a.ultimo)}</div><div class="${cls(a.dia)}">${pct((a.dia || 0) / 100)}</div></div>
      <div style="margin:12px 0">${spark(a.serie, 300, 60, '#ff6a2a').replace('width="300"', 'width="100%" viewBox="0 0 300 60" preserveAspectRatio="none"')}</div>
      <div class="m">No pool desde ${dmy(p.desde)} · ${esc(p.motivo)}</div>
      <div class="m" style="margin-top:4px">MM50 ${usd(a.mm50)} · ${pct(a.mm50_4s)} em 4 semanas · preço ${a.acima ? 'acima' : 'abaixo'}${a.aberta ? ' · <span class="orx">posição aberta</span>' : ''}</div></div>`; }).join('')}</div>
    <div class="two gap18"><div class="card"><h3>As ${D.acoes.length} ações</h3><div class="tbl"><table><thead><tr>${th('sym', 'Ação')}${th('pool', 'Pool')}${th('lens', 'LENS')}${th('ultimo', 'Último')}${th('dia', 'Dia')}${th('mm50_4s', 'MM50 4s')}<th>40 pregões</th></tr></thead><tbody>
      ${acoes.map(a => `<tr><td><b>${esc(a.sym)}</b></td><td>${a.aberta ? '<span class="badge or">aberta</span>' : a.pool ? '<span class="badge alta">pool</span>' : ''}</td><td>${esc(a.lens)}</td><td>${usd(a.ultimo)}</td><td class="${cls(a.dia)}">${pct((a.dia || 0) / 100)}</td><td class="${cls(a.mm50_4s)}">${pct(a.mm50_4s)}</td><td>${spark(a.serie, 70, 18, a.pool ? '#ff8a3d' : '#777')}</td></tr>`).join('')}
    </tbody></table></div></div>
    <div class="card"><h3>Trocas do pool <span>últimas ${D.pool.eventos.length}</span></h3><div class="tbl"><table><tbody>
      ${D.pool.eventos.map(e => `<tr><td>${dmy(e.data)}</td><td><span class="${e.evento === 'entra' ? 'up' : 'dn'}">${e.evento === 'entra' ? 'entra' : 'sai'}</span> <b>${esc(e.sym)}</b></td><td class="m" style="white-space:normal">${esc(e.motivo)}</td></tr>`).join('')}
    </tbody></table></div></div></div></section>`;
};

V.stats = () => {
  const b = D.backtest, gs = [...new Set([...Object.keys(D.por_gatilho), ...Object.keys(b ? b.por_gatilho : {})])];
  return `<section class="sec page-top"><h2>Estatísticas</h2><p class="lead">Carteira real e backtest do mesmo setup, em USD e % da banca de ${usd(D.config.banca, 0)} USD</p>
    ${statsCards(D.stats, b && b.stats)}
    <div class="card gap18"><h3>Por gatilho</h3><div class="tbl"><table><thead><tr><th>Gatilho</th><th>Real: trades</th><th>Real: acerto</th><th>Real: resultado</th><th>Backtest: trades</th><th>Backtest: acerto</th><th>Backtest: PF</th><th class="r">Backtest: % banca</th></tr></thead><tbody>
      ${gs.map(g => { const r = D.por_gatilho[g] || { n: 0 }, x = (b && b.por_gatilho[g]) || {}; return `<tr><td><b>${esc(g)}</b></td><td>${r.n}</td><td>${r.n ? pct(r.acerto, 0).replace('+', '') : '—'}</td><td class="${cls(r.total)}">${r.n ? sgn(r.total) : '—'}</td><td>${x.n ?? '—'}</td><td>${pct(x.acerto, 0).replace('+', '')}</td><td>${nf(x.pf)}</td><td class="r ${cls(x.retorno)}">${pct(x.retorno, 0)}</td></tr>`; }).join('')}
    </tbody></table></div></div>
    ${b ? `<div class="card gap18"><h3>Backtest por ano <span>% da banca</span></h3>${barras(b.anos)}</div>` : ''}</section>`;
};

function barras(anos) {
  const m = Math.max(...anos.map(a => Math.abs(a.pct))) || 1;
  return `<div class="bars">${anos.map(a => `<div title="${a.ano}: ${pct(a.pct)} · ${a.n} trades"><small class="${cls(a.pct)}">${pct(a.pct, 0)}</small><i class="${a.pct < 0 ? 'neg' : ''}" style="height:${Math.max(2, Math.abs(a.pct) / m * 130)}px"></i><small>${String(a.ano).slice(2)}</small></div>`).join('')}</div>`;
}

V.estrategia = () => `<section class="sec page-top"><h2>Estratégia</h2><p class="lead">${esc(D.config.setup)} · risco ${D.config.risco} USD (${nf(D.config.risco_faixa[0], 1)}–${nf(D.config.risco_faixa[1], 1)}) · saída por ${esc(D.config.saida)} · banca ${usd(D.config.banca, 0)} USD</p>
  <div class="rules">${D.config.regras.map(([t, x]) => `<div class="card"><h3>${esc(t)}</h3><p>${esc(x)}</p></div>`).join('')}</div>
  <div class="card gap18"><h3>Histórico da configuração</h3><div class="tl">${D.config.historico.map(([d, x]) => `<div><b>${dmy(d)}</b>${esc(x)}</div>`).join('')}</div></div></section>`;

V.backtest = () => {
  const b = D.backtest;
  if (!b) return `<section class="sec page-top"><h2>Backtest</h2><p class="lead">Ainda não há backtest gerado (src/painel.py backtest).</p></section>`;
  const s = b.stats, bm = b.benchmark;
  return `<section class="sec page-top"><h2>Backtest</h2><p class="lead">${esc(b.setup)} desde ${dmy(b.desde)} · gerado em ${dmy(b.gerado.slice(0, 10))}${b.intra ? '' : ' · sem as barras de 5 min'}</p>
    <div class="card eq"><div><h4>${pct(s.retorno, 0)}<br><span class="m" style="font-size:14px;font-weight:500">sobre a banca de ${usd(b.banca, 0)} USD</span></h4>
      <div class="kp"><div><small>Drawdown máx.</small><b>${pct(s.dd, 0).replace('+', '')}</b></div><div><small>Trades</small><b>${s.n}</b></div>
      <div><small>Acerto</small><b>${pct(s.acerto, 0).replace('+', '')}</b></div><div><small>Profit factor</small><b>${nf(s.pf)}</b></div>
      <div><small>34 ações compradas e mantidas</small><b>${bm ? pct(bm.soma, 0) : '—'}</b></div><div><small>Anos negativos</small><b>${b.anos.filter(a => a.pnl < 0).length}</b></div></div>
      <p class="m" style="margin-top:14px">Sem juros compostos: a curva é a banca mais o lucro realizado, na data de saída. Benchmark: as 34 ações com peso igual, soma dos retornos mensais.</p></div>
      <div><div style="text-align:right">${seg('btModo', [['lin', 'Linear'], ['log', 'Log']], estado.btModo)}</div><div id="chBt" style="margin-top:12px"></div>
      <div class="legend"><span><i style="background:#ff6a2a"></i>Backtest</span><span><i style="background:#8a8a92"></i>34 ações compradas e mantidas</span></div></div></div>
    <div class="card gap18"><h3>Por ano <span>% da banca</span></h3>${barras(b.anos)}</div>
    <div class="two gap18"><div class="card"><h3>Por ação</h3><div class="tbl"><table><thead><tr><th>Ação</th><th>Trades</th><th class="r">Resultado</th><th class="r">% banca</th></tr></thead><tbody>
      ${Object.entries(b.por_acao).sort((x, y) => y[1].total - x[1].total).map(([k, v]) => `<tr><td><b>${esc(k)}</b></td><td>${v.n}</td><td class="r ${cls(v.total)}">${sgn(v.total, 0)}</td><td class="r ${cls(v.total)}">${pct(v.total / b.banca, 0)}</td></tr>`).join('')}
    </tbody></table></div></div>
    <div class="card"><h3>Últimos trades do backtest</h3><div class="tbl"><table><thead><tr><th>Ação</th><th>Gatilho</th><th>Entrada</th><th>Saída</th><th class="r">Resultado</th></tr></thead><tbody>
      ${b.ultimos.slice().reverse().slice(0, 30).map(t => `<tr><td><b>${esc(t.sym)}</b></td><td>${esc(t.gatilho)}</td><td>${dmy(t.entrada_data)}</td><td>${dmy(t.saida_data)}</td><td class="r ${cls(t.pnl)}">${sgn(t.pnl)}</td></tr>`).join('')}
    </tbody></table></div></div></div></section>`;
};
V.backtest.depois = () => {
  const b = D.backtest; if (!b) return;
  const ser = [{ nome: 'Backtest', pts: [[b.desde, b.banca], ...b.curva], cor: '#ff6a2a', area: true, ponto: true, w: 2.2 }];
  if (b.benchmark) ser.push({ nome: '34 ações', pts: [[b.desde, b.banca], ...b.benchmark.curva], cor: '#8a8a92', dash: true, w: 1.4 });
  linha($('#chBt'), ser, { log: estado.btModo === 'log', h: 300, fmtY: v => nf(v / 1000, 0) + 'k' });
};

// ---------- montagem ----------
function desenha() {
  document.querySelectorAll('#tabs a').forEach(a => a.classList.toggle('on', a.dataset.tab === aba));
  poe($('#app'), V[aba]());
  if (V[aba].depois) V[aba].depois();
}

document.addEventListener('click', e => {
  const t = e.target.closest('[data-tab]'); if (t) { aba = t.dataset.tab; history.replaceState(null, '', '#' + aba); desenha(); scrollTo(0, 0); return; }
  const ir = e.target.closest('[data-ir]'); if (ir) { aba = ir.dataset.ir; history.replaceState(null, '', '#' + aba); desenha(); scrollTo(0, 0); return; }
  const b = e.target.closest('.seg b'); if (b) { estado[b.parentNode.dataset.seg] = b.dataset.v; desenha(); return; }
  const o = e.target.closest('th[data-ord]'); if (o) { const k = o.dataset.ord; estado.ordAcoes = [k, estado.ordAcoes[0] === k ? -estado.ordAcoes[1] : -1]; desenha(); }
});
let rz; addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(() => V[aba].depois && V[aba].depois(), 150); });

async function carrega() {
  try {
    if (window.__PAINEL) D = window.__PAINEL;   // só no teste local aberto do disco (a CSP do site bloqueia script inline)
    else {
      const r = await fetch(FONTE, { cache: 'no-store', credentials: 'same-origin' });
      if (r.status === 401) { location.href = '/login'; return; }
      if (!r.ok) { let m = `erro ${r.status}`; try { m = (await r.json()).erro || m; } catch (e) {} throw new Error(m); }
      D = await r.json();
    }
    const idade = (Date.now() - new Date(D.gerado)) / 36e5;
    poe($('#ro'), `<span class="dot ${idade > 30 ? 'velho' : ''}"></span>Somente leitura · scan ${esc(MOM[D.momento] || '')} ${dm(D.scan.slice(0, 10))} ${esc(D.scan.slice(11, 16))}`);
    const h = location.hash.slice(1); if (V[h]) aba = h;
    desenha();
  } catch (e) {
    poe($('#app'), `<div class="erro"><b>Não foi possível carregar os dados</b><br>${esc(e.message)}</div>`);
  }
}
carrega();
setInterval(() => document.visibilityState === 'visible' && carrega(), 5 * 60e3);   // pega o scan novo sem recarregar a página
