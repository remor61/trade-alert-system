"""Editor interativo de trades da Campanhas: vários setups x vários ativos num só arquivo HTML.
Clique num trade para remover/restaurar ou mudar a saída; "Novo trade" cria um trade (clique na entrada e na saída).
O resultado do ativo, o total dos ativos e a tabela por ano são recalculados na hora com o mesmo sizing do backtest
(risco mais perto de 100 USD dentro de 85–115, banca 10.000 por ativo). As edições ficam no navegador (localStorage).
Faixa colorida embaixo do preço: estado do LENS em cada dia (src/lens_estados.py, sem olhar o futuro).
Os trades vêm do backtest com os meses de MONTHS (padrão do editor: ALL, o período todo; o fundo marca os meses D), desde 11/11/2011 (15 anos, como a varredura de risco). Benchmark por ativo: src/benchmark.py.
Setups "carteira<banca>-r<risco>:gatilhos:saida" mostram os trades da carteira com banca única (src/carteira.py, com
redução): quantidade fixa vinda da simulação (pode ser reduzida pelo caixa), risco alvo na faixa 0,85R–1,15R.
uso: python vis/campanhas_editor.py [--desde AAAA-MM-DD] [--setups "bvi+ssi+gap:stoch,..."] [TICKER ...]
     -> results/campanhas_editor.html"""
import os, sys, json
os.environ.setdefault('MONTHS', 'ALL')   # o editor mostra o período todo (validação final de 07/12/2026); MONTHS=D para ver só os meses D
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(here), 'src'))
import numpy as np, pandas as pd
from config import DATA_ROOT, RESULTS, MONTHS
import campanhas as C, benchmark as BM
from split import is_dev
from lens_estados import carrega as lens_carrega

# carteira 5k com redução e pool de 5 ações entre as 34 da lista US Stocks (sem RDVT, KO, PM e DELL desde 12/12/2026), filtro MM50 + LENS fora de baixa, gap pelo 5 min
# (17/12/2026: 5 min em todos os gatilhos e ordem cancelada se perde a mínima do sinal antes do gatilho, padrões de campanhas.py)
# (14/12/2026: setups escolhidos pelo usuário, banca de 5k; antes, 12/12: ssi+trapmm+gap r90, inside+trapmm+gap r80 e gap r80 em 10k)
CART = ('carteira5k-r70:inside+trapmm+gap:sinal,carteira5k-r40:bvi+ssi+trapmm+gap:stoch95_14,carteira5k-r70:inside+ssi+gap:sinal,'
        'carteira5k-r70:inside+gap:sinal')
os.environ.setdefault('CARTEIRA_POOL', '5')
import pool as PL
SYMS = PL.SYMS
a = sys.argv[1:]; since = '2011-11-11'; setups = CART   # 15 anos, como a varredura
if '--desde' in a: k = a.index('--desde'); since = a[k + 1]; del a[k:k + 2]
if '--setups' in a: k = a.index('--setups'); setups = a[k + 1]; del a[k:k + 2]
since = pd.Timestamp(since).date()
SET = []
for x in setups.split(','):
    p_ = x.split(':')
    if len(p_) == 3:   # carteira<banca>k-r<risco>:gatilhos:saída
        b_, r_ = p_[0][len('carteira'):].split('-r'); SET.append((p_[1].split('+'), p_[2], (int(b_.rstrip('k')) * 1000, int(r_))))
    else: SET.append((p_[0].split('+'), p_[1], None))
syms = a or SYMS.split()

# trades das carteiras: {i_setup: {(sym, edate, kind): (qtd, reduzido)}}
CT, CL = {}, {}
if any(c for *_, c in SET):
    import carteira as K
    K.SIZING = {f'{c[0]}-{c[1]}': (c[1], 0.85 * c[1], 1.15 * c[1]) for *_, c in SET if c}
    ex0 = C.EXITS; C.EXITS = sorted({e for _, e, c in SET if c})
    P = [K.prep((x.replace('.', '_'), since)) for x in syms]; C.EXITS = ex0
    P = [(x.replace('_', '.'), st, dt, out) for x, st, dt, out in P]
    for i, (kinds, ex, c) in enumerate(SET):
        if not c: continue
        K.BANK = c[0]; T, cnt = K.carteira(tuple(kinds), ex, f'{c[0]}-{c[1]}', P)
        CT[i] = {(t[0], t[2], t[1]): (int(t[7]), int(t[10])) for t in T}
        CL[i] = {(x[0], x[2], x[1]): int(x[6]) for x in K.PERDIDOS}   # sinais perdidos por falta de caixa
        print('carteira', c, '+'.join(kinds), ex, len(T), 'trades', f'{100 * sum(t[8] for t in T) / c[0]:+.1f}%', cnt)

PMAP = PL.calcula(syms)[0]   # pool no fechamento de cada dia (vale para as entradas do dia seguinte)
assets = {}
for sym in syms:
    key = sym.replace('.', '_')
    df = pd.read_csv(os.path.join(DATA_ROOT, key, 'd.csv')); df.attrs['sym'] = key; d = C.prep(df)
    buys = C.signals(d, 1); sells = {}
    for _, s, g, _, win in C.signals(d, -1):
        for j in win: sells.setdefault(j, []).append((s, g))
    i0 = max(0, int(np.searchsorted(d['date'], since)) - 60); n = len(d['date'])
    start = max(since, d['date'][60])
    sig = {}
    for kind, s, trig, stop, win in buys:
        if not d['trend'][s]: continue
        if not any(d['h'][e] >= trig for e in win): continue   # só sinais cujo gatilho foi atingido
        if kind == 'gap': marks = [s + 1]
        elif kind == '123': marks = [s - 2, s - 1, s]
        else: marks = [s]
        for j in marks:
            if i0 <= j < n: sig.setdefault(j - i0, set()).add(C.KINDS.index(kind))
    tr, lost = [], []
    for si, (kinds, ex, cart) in enumerate(SET):
        idx = {dt: k - i0 for k, dt in enumerate(d['date'])}
        if cart:   # trades da carteira: candidatos simulados, só os que a carteira executou, com a quantidade dela
            T = []
            for cand in C.candidates(d, buys, kinds, start):
                q = CT[si].get((sym, d['date'][cand[0]], cand[3]))
                if q is None: continue
                t = C.trade(d, cand, ex, sells); t['q'] = q; T.append(t)
            assert len(T) == sum(1 for k in CT[si] if k[0] == sym), sym
            Lp = []   # perdidos por falta de caixa: [entrada, saída, gatilho, preço entrada, stop, preço saída, motivo, qtd do sizing]
            for cand in C.candidates(d, buys, kinds, start):
                q = CL[si].get((sym, d['date'][cand[0]], cand[3]))
                if q is None: continue
                t = C.trade(d, cand, ex, sells)
                if t is None: continue
                Lp.append([idx[t['edate']], idx[t['xdate']], C.KINDS.index(t['trig']), round(t['entry'], 4), round(t['stop_px'], 4),
                           round(t['exit'], 4), t['reason'], q])
            lost.append(Lp)
        else: T = C.backtest(d, buys, sells, kinds, ex, start); lost.append([])
        tr.append([[idx[t['edate']], idx[t['xdate']], C.KINDS.index(t['trig']), round(t['entry'], 4), round(t['stop_px'], 4),
                    None if t['tgt_px'] is None or t['tgt_px'] != t['tgt_px'] else round(t['tgt_px'], 4), round(t['exit'], 4), t['reason'], t['sbar'] - i0] + (list(t['q']) if 'q' in t else []) for t in T])
    sl = slice(i0, n); LE = lens_carrega(key) or {}
    assets[sym] = dict(t=[str(x) for x in d['date'][sl]], o=d['o'][sl].round(4).tolist(), h=d['h'][sl].round(4).tolist(),
                       l=d['l'][sl].round(4).tolist(), c=d['c'][sl].round(4).tolist(),
                       ma=[None if v != v else round(v, 4) for v in d['sma'][sl]], start=str(start),
                       ema=[round(float(v), 4) for v in d['ema'][sl]],
                       k=[None if v != v else round(float(v), 1) for v in d['k'][sl]],
                       kd=[None if v != v else round(float(v), 1) for v in pd.Series(d['k']).rolling(3).mean().values[sl]],
                       k8=[None if v != v else round(float(v), 1) for v in d['k8'][sl]],
                       kd8=[None if v != v else round(float(v), 1) for v in pd.Series(d['k8']).rolling(3).mean().values[sl]],
                       lens=[LE.get(x) for x in d['date'][sl]], filt=[int(x) for x in d['trend'][sl]],
                       pool=[int(sym in PMAP.get(x, ())) for x in d['date'][sl]],
                       sig={str(k): sorted(v) for k, v in sig.items()}, trades=tr, lost=lost)
    print(sym, [len(x) for x in tr])

nm = {'123': '123', 'inside': 'Inside', 'trap': 'Trap', 'bvi': 'BVI', 'ssi': 'SSI', 'trapmm': 'Trap MM50', 'gap': 'Gap'}
sx = {'topo': 'topo anterior', '2R': '2R', '3R': '3R', 'sinal': 'sinal de venda', 'stoch': 'Stoch 14/3 > 80', 'stoch_8': 'Stoch 8/3 > 80'}
for p_ in ('14', '8'):
    sx |= {f'stoch85_{p_}': f'Stoch {p_}/3 ≥ 85', f'stoch90_{p_}': f'Stoch {p_}/3 ≥ 90',
           f'stoch95_{p_}': f'Stoch {p_}/3 ≥ 95 (entrada ≥ 70; senão ≥ 80)', f'stochcx_{p_}': f'Stoch {p_}/3 perde 80 (entrada ≥ 70; senão ≥ 80)'}
def lv(e):   # níveis extras tracejados no painel do Slow Stoch
    return {'stoch85': [85], 'stoch90': [90], 'stoch95': [70, 95], 'stochcx': [70]}.get(e.split('_')[0], [])
bk = lambda b: f'{b:,}'.replace(',', '.')
data = dict(kinds=C.KINDS, setups=[dict(id=(f'carteira{c[0] // 1000}k-r{c[1]}:' if c else '') + f"{'+'.join(k)}:{e}",
                                        nome=(f'Carteira {c[0] // 1000}k risco {c[1]} · ' if c else '') + ' + '.join(nm[x] for x in k) + ' · ' + sx[e],
                                        kinds=[C.KINDS.index(x) for x in k], k8=e.endswith('_8'), lv=lv(e),
                                        cart=dict(bank=c[0], risk=c[1], lo=0.85 * c[1], hi=1.15 * c[1]) if c else None)
                                    for k, e, c in SET], syms=syms, assets=assets, months=MONTHS, since=str(since),
            dmonths=sorted({str(m)[:7] for m in pd.period_range('2000-01', pd.Timestamp.today(), freq='M') if is_dev(np.array([m.start_time.date()]))[0]}),
            bench={r.ativo: round(100 * r.soma, 1) for r in BM.tabela(syms, since)[0].itertuples()})

HTML = r"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Campanhas · editor de trades</title>
<style>
:root{--surface:#fcfcfb;--panel:#fff;--ink:#0b0b0b;--ink2:#52514b;--muted:#6f6e66;--grid:#e1e0d9;--axis:#c3c2b7;--candle:#8f8e86;
 --win:#006300;--loss:#d03b3b;--ma:#d9a400;--ma30:#2f6fdb;--ema:#1e9e4a;--sel:#0b0b0b;--man:#52514b;--lost:#9b9a92;--red:#c76a00;
 --k0:#2a78d6;--k1:#eb6834;--k2:#1baf7a;--k3:#eda100;--k4:#e87ba4;--k5:#008300;--k6:#6250d6;--dbg:#eef3fb}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--surface:#1a1a19;--panel:#222220;--ink:#f0efec;--ink2:#c3c2b7;--muted:#9b9a92;
 --grid:#2c2c2a;--axis:#383835;--candle:#77766f;--win:#0ca30c;--loss:#e66767;--ma:#e6b422;--ma30:#5b9cf6;--ema:#3fbf6a;--sel:#f0efec;--man:#c3c2b7;--lost:#8a8983;--red:#f0a040;
 --k0:#3987e5;--k1:#d95926;--k2:#199e70;--k3:#c98500;--k4:#d55181;--k5:#008300;--k6:#9085e9;--dbg:#27303b}}
:root[data-theme="dark"]{color-scheme:dark;--surface:#1a1a19;--panel:#222220;--ink:#f0efec;--ink2:#c3c2b7;--muted:#9b9a92;--grid:#2c2c2a;--axis:#383835;
 --candle:#77766f;--win:#0ca30c;--loss:#e66767;--ma:#e6b422;--ma30:#5b9cf6;--ema:#3fbf6a;--sel:#f0efec;--man:#c3c2b7;--lost:#8a8983;--red:#f0a040;
 --k0:#3987e5;--k1:#d95926;--k2:#199e70;--k3:#c98500;--k4:#d55181;--k5:#008300;--k6:#9085e9;--dbg:#27303b}
*{box-sizing:border-box}
body{margin:0;background:var(--surface);color:var(--ink);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{padding:16px;display:flex;flex-direction:column;gap:12px}
h1{margin:0;font-size:22px;font-weight:600}.sub{margin:0;color:var(--ink2);max-width:100ch}
.bar{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}
select,button,input{font:inherit;color:var(--ink);background:var(--panel);border:1px solid var(--axis);border-radius:6px;padding:4px 8px}
input{width:110px;font-variant-numeric:tabular-nums}
button{cursor:pointer}button.on{background:var(--ink);color:var(--panel)}button:disabled{opacity:.45;cursor:default}
label{display:inline-flex;gap:6px;align-items:center;color:var(--ink2)}
.cols{display:grid;grid-template-columns:minmax(0,1fr) 390px;gap:12px;align-items:start}
@media (max-width:980px){.cols{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--grid);border-radius:8px;padding:10px 12px}
.card h2{margin:0 0 6px;font-size:13px;font-weight:600;color:var(--ink2);letter-spacing:.02em}
.tiles{display:flex;flex-wrap:wrap;gap:8px}
.tile{min-width:92px}.tile b{display:block;font-size:17px;font-weight:600;font-variant-numeric:tabular-nums}.tile span{font-size:12px;color:var(--muted)}
.legend{display:flex;flex-wrap:wrap;gap:6px}
.chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--grid);background:var(--panel);border-radius:999px;padding:2px 9px;font-size:12px}
.chip i{width:11px;height:11px;border-radius:3px;display:inline-block}.chip.off{opacity:.35}
#box{position:relative;background:var(--panel);border:1px solid var(--grid);border-radius:8px;touch-action:none}
canvas{display:block;width:100%}
#tip{position:absolute;pointer-events:none;background:var(--panel);border:1px solid var(--axis);border-radius:6px;padding:6px 9px;font-size:12px;
 box-shadow:0 2px 8px rgba(0,0,0,.12);display:none;white-space:nowrap;font-variant-numeric:tabular-nums}
#mode{font-size:13px;color:var(--ink);min-height:1.4em}
table{border-collapse:collapse;font-size:12px;font-variant-numeric:tabular-nums;width:100%}
th,td{padding:3px 6px;border-bottom:1px solid var(--grid);text-align:right}
#perAsset th,#perAsset td{padding:3px 3px}#perAsset{overflow-x:auto}th{color:var(--muted);font-weight:500}td:first-child,th:first-child{text-align:left}
.pos{color:var(--win)}.neg{color:var(--loss)}
.form{display:grid;grid-template-columns:auto 1fr;gap:6px 10px;align-items:center;font-size:13px}
.form span{color:var(--muted)}
.row{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.hint{color:var(--muted);font-size:12px}
.tag{display:inline-block;font-size:11px;border:1px solid var(--axis);border-radius:4px;padding:0 5px;margin-left:4px;color:var(--ink2)}
</style></head><body><div class="wrap">
<h1>Campanhas · editor de trades</h1>
<p class="sub">Arraste a bolinha ● de saída até o candle e o preço em que você saiu. Ou clique num trade (▲, ● ou a linha) e depois num candle: a saída vai para ali, no preço do clique. No painel do trade dá para remover, restaurar e ajustar stop e preço. “Novo trade”: clique no candle de entrada e depois no de saída. Tudo é recalculado na hora: ativo, total dos ativos e tabela por ano. Candle colorido (cor = gatilho): em “Cores”, só os sinais que viraram trade no setup (123 = 3 candles) ou todos os sinais do setup cujo gatilho foi atingido. Roda do mouse = zoom; arrastar = mover. As edições ficam salvas neste navegador.</p>
<div class="bar">
 <label>Setup <select id="setup"></select></label>
 <label>Ativo <select id="sym"></select></label>
 <button id="bNew">Novo trade</button>
 <button id="bReset">Desfazer edições deste ativo</button>
 <button id="bResetAll">Desfazer todas (este setup)</button>
 <button id="bCsv">Exportar trades (CSV)</button>
 <button id="bAll">Ver tudo</button>
 <label><input id="mmV" type="checkbox" checked style="width:auto"> MM</label> <input id="mmP" type="number" min="2" max="400" step="1" value="30" style="width:64px" title="Período da média simples desenhada em azul">
 <label>Painel <select id="pnl"><option value="st">Slow Stoch</option><option value="atr">ATR 14</option></select></label>
 <label>Cores <select id="cmode"><option value="t">sinais dos trades</option><option value="s">todos os sinais disparados</option></select></label>
</div>
<div class="legend" id="legend"></div>
<div class="cols">
 <div style="display:flex;flex-direction:column;gap:12px;min-width:0">
  <div class="card"><h2 id="tA">Ativo</h2><div class="tiles" id="tilesA"></div></div>
  <div id="mode"></div>
  <div id="box"><canvas id="cv"></canvas><div id="tip"></div></div>
  <div class="card"><h2>Por ano (ano de saída do trade): retorno % / DD % / trades</h2><div id="years"></div></div>
 </div>
 <div style="display:flex;flex-direction:column;gap:12px">
  <div class="card"><h2 id="tT">Total dos ativos</h2><div class="tiles" id="tilesT"></div><div class="hint" id="edits" style="margin-top:6px"></div></div>
  <div class="card" id="panel"><h2>Trade</h2><div class="hint">Clique num trade no gráfico.</div></div>
  <div class="card"><h2>Por ativo (setup atual)</h2><div id="perAsset"></div></div>
 </div>
</div>
</div>
<script>window.__D=__DATA__;</script>
<script>
(function(){
const D=window.__D,$=id=>document.getElementById(id),cv=$('cv'),ctx=cv.getContext('2d'),box=$('box'),tip=$('tip');
const KN=['123','Inside','Trap','BVI','SSI','Trap MM50','Gap'];const CAP=10000;let BANK=10000,RISK=100,RLO=85,RHI=115,CART=null;
function setSizing(){CART=D.setups[setupI].cart;if(CART){BANK=CART.bank;RISK=CART.risk;RLO=CART.lo;RHI=CART.hi}else{BANK=10000;RISK=100;RLO=85;RHI=115}}
let setupI=0,sym=D.syms[0],sel=null,mode=null,draft=null,hover=null,hoverY=null,css={};
const view={start:0,n:260};setSizing();
// ---------- estado das edições (por setup e ativo) ----------
const DM=new Set(D.dmonths||[]),ML=D.months==='ALL'?'no período todo':'nos meses '+D.months;
const LC={1:'#1e9e4a',2:'#8fd3a4','-1':'#d03b3b','-2':'#e8a0a0',0:'#e6b422',9:'#9b9a92'},LN={1:'ALTA',2:'ALTA SUAVE','-1':'BAIXA','-2':'BAIXA SUAVE',0:'LATERAL',9:'RUÍDO'};
const KEY='campanhas-editor:'+D.since+':'+D.months;
let ED={},CANSAVE=true;try{ED=JSON.parse(localStorage.getItem(KEY)||'{}');localStorage.setItem(KEY+':t','1')}catch(e){ED={};CANSAVE=false}
function save(){try{localStorage.setItem(KEY,JSON.stringify(ED))}catch(e){}}
function ed(si,s){const k=D.setups[si].id+'|'+s;return ED[k]||(ED[k]={rm:{},mod:{},add:[]})}
// trades efetivos: [{id,ei,xi,ep,sp,xp,k,why,tg,orig:bool,removed,modified}]
// duração do trade: pregões da entrada até a saída (0 = sai no dia da entrada) e dias corridos
const fd=d=>d?d.slice(8,10)+'-'+d.slice(5,7)+'-'+d.slice(0,4):d;   // data na tela: dd-mm-aaaa
function dur(A,ei,xi){const p=xi-ei,c=Math.round((Date.parse(A.t[xi])-Date.parse(A.t[ei]))/864e5);return `${p} ${p===1?'pregão':'pregões'} (${c} ${c===1?'dia corrido':'dias corridos'})`}
function trades(si,s,includeRemoved){const A=D.assets[s],E=ed(si,s),out=[];
 A.trades[si].forEach((t,i)=>{const id='o'+i,m=E.mod[id]||{};const r={id,ei:t[0],xi:m.xi??t[1],k:t[2],ep:m.ep??t[3],sp:m.sp??t[4],tg:t[5],xp:m.xp??t[6],s:t[8],q:t[9]!=null&&m.sp==null?t[9]:null,red:!!t[10],why:m.xi!=null||m.xp!=null?'manual':t[7],orig:true,removed:!!E.rm[id],modified:!!E.mod[id]};
  if(includeRemoved||!r.removed)out.push(r)});
 E.add.forEach((t,i)=>out.push({id:'a'+i,ei:t.ei,xi:t.xi,k:-1,ep:t.ep,sp:t.sp,tg:null,xp:t.xp,why:'manual',orig:false,removed:false,modified:false}));
 return out}
// ---------- sizing e estatísticas (mesmas regras do backtest) ----------
function shares(e,s){const d=e-s;if(!(d>0))return 0;const cap=Math.max(Math.floor(CAP/e),1);const lo=Math.min(Math.floor(RISK/d),cap),hi=Math.min(Math.ceil(RISK/d),cap);
 const ok=q=>q>=1&&q*d>=RLO&&q*d<=RHI;let sh=ok(lo)&&(!ok(hi)||(RISK-lo*d)<=(hi*d-RISK))?lo:(ok(hi)?hi:lo);return Math.max(sh,1)}
const qty=t=>t.q!=null?t.q:shares(t.ep,t.sp);
const pnl=t=>qty(t)*(t.xp-t.ep);
function ddOf(p){let c=0,pk=0,dd=0;for(const v of p){c+=v;pk=Math.max(pk,c);dd=Math.max(dd,pk-c)}return dd}
function stats(list,years){const L=list.slice().sort((a,b)=>a.xd<b.xd?-1:a.xd>b.xd?1:0);const p=L.map(t=>t.p);const w=p.filter(v=>v>0),l=p.filter(v=>v<=0);const sum=p.reduce((a,b)=>a+b,0);
 return{n:p.length,ret:100*sum/BANK,ano:100*sum/BANK/years,acerto:p.length?100*w.length/p.length:null,pf:l.length&&l.reduce((a,b)=>a+b,0)<0?w.reduce((a,b)=>a+b,0)/-l.reduce((a,b)=>a+b,0):null,dd:100*ddOf(p)/BANK}}
function yearsOf(s){const A=D.assets[s];return Math.max((new Date(A.t[A.t.length-1])-new Date(A.start))/864e5/365.25,.25)}
function flat(si,s){const A=D.assets[s];return trades(si,s).filter(t=>t.sp<t.ep).map(t=>({p:pnl(t),xd:A.t[t.xi],ed:A.t[t.ei],s}))}
// ---------- controles ----------
D.setups.forEach((s,i)=>{const o=document.createElement('option');o.value=i;o.textContent=(i+1)+'. '+s.nome;$('setup').appendChild(o)});
D.syms.forEach(s=>{const o=document.createElement('option');o.value=s;o.textContent=s;$('sym').appendChild(o)});
$('setup').onchange=e=>{setupI=+e.target.value;setSizing();sel=null;mode=null;refresh()};
$('sym').onchange=e=>{sym=e.target.value;sel=null;mode=null;fitView();refresh()};
$('bNew').onclick=()=>{mode=mode==='new1'||mode==='new2'?null:'new1';draft=null;sel=null;refresh()};
$('bReset').onclick=()=>{if(!confirm('Desfazer todas as edições de '+sym+' neste setup?'))return;delete ED[D.setups[setupI].id+'|'+sym];save();sel=null;refresh()};
$('bResetAll').onclick=()=>{if(!confirm('Desfazer as edições de todos os ativos neste setup?'))return;for(const s of D.syms)delete ED[D.setups[setupI].id+'|'+s];save();sel=null;refresh()};
let CM='t';try{CM=localStorage.getItem('campanhas-editor:cores')||'t'}catch(e){}$('cmode').value=CM;
let MMP=30;try{MMP=+localStorage.getItem('campanhas-editor:mm')||30}catch(e){}$('mmP').value=MMP;
const MMC={};function mmArr(s){const k=s+':'+MMP;if(MMC[k])return MMC[k];const c=D.assets[s].c,o=new Array(c.length).fill(null);let sm=0;
 for(let i=0;i<c.length;i++){sm+=c[i];if(i>=MMP)sm-=c[i-MMP];if(i>=MMP-1)o[i]=sm/MMP}return MMC[k]=o}
let MMV=true,PNL='st';try{MMV=localStorage.getItem('campanhas-editor:mmv')!=='0';PNL=localStorage.getItem('campanhas-editor:pnl')||'st'}catch(e){}
$('mmV').checked=MMV;$('pnl').value=PNL;
$('mmV').onchange=e=>{MMV=e.target.checked;try{localStorage.setItem('campanhas-editor:mmv',MMV?'1':'0')}catch(_){}draw()};
$('pnl').onchange=e=>{PNL=e.target.value;try{localStorage.setItem('campanhas-editor:pnl',PNL)}catch(_){}draw()};
const ATC={};function atrArr(s){if(ATC[s])return ATC[s];const A=D.assets[s],n=A.c.length,o=new Array(n).fill(null);let r=null,sm=0;   // ATR 14 de Wilder (RMA), como o TradingView
 for(let i=0;i<n;i++){const tr=i?Math.max(A.h[i]-A.l[i],Math.abs(A.h[i]-A.c[i-1]),Math.abs(A.l[i]-A.c[i-1])):A.h[i]-A.l[i];
  if(i<14){sm+=tr;if(i===13){r=sm/14;o[i]=r}}else{r=(r*13+tr)/14;o[i]=r}}return ATC[s]=o}
$('mmP').onchange=e=>{const v=Math.round(+e.target.value);if(!(v>=2&&v<=400)){e.target.value=MMP;return}MMP=v;e.target.value=v;try{localStorage.setItem('campanhas-editor:mm',v)}catch(_){}legend();draw()};
$('cmode').onchange=e=>{CM=e.target.value;try{localStorage.setItem('campanhas-editor:cores',CM)}catch(_){}draw()};
// candles coloridos: índice -> gatilhos (modo 't': só os sinais dos trades do setup; 's': todos os sinais disparados do setup)
function sigMap(si,s){const A=D.assets[s],ks=D.setups[si].kinds,M={};
 if(CM==='s'){for(const i in A.sig){const v=A.sig[i].filter(k=>ks.includes(k));if(v.length)M[i]=v}return M}
 for(const t of trades(si,s,false)){if(t.k<0||t.s==null)continue;const m=t.k===0?[t.s-2,t.s-1,t.s]:D.kinds[t.k]==='gap'?[t.s+1]:[t.s];
  for(const j of m){(M[j]||(M[j]=[])).includes(t.k)||M[j].push(t.k)}}
 return M}
$('bAll').onclick=()=>{const N=D.assets[sym].t.length;view.start=0;view.n=N+5;draw()};
$('bCsv').onclick=()=>{const rows=[['ativo','setup','gatilho','entrada','preco_entrada','stop','saida','preco_saida','motivo','qtd','pnl_usd','editado']];
 for(const s of D.syms){const A=D.assets[s];for(const t of trades(setupI,s,true)){const q=qty(t);rows.push([s,D.setups[setupI].nome,t.k<0?'manual':KN[t.k],fd(A.t[t.ei]),t.ep,t.sp,fd(A.t[t.xi]),t.xp,t.removed?'removido':t.why,q,(q*(t.xp-t.ep)).toFixed(2),t.removed?'removido':(!t.orig?'adicionado':(t.modified?'alterado':''))])}}
 const b=new Blob([rows.map(r=>r.join(';')).join('\n')],{type:'text/csv'});const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='campanhas_trades.csv';a.click()};
function legend(){const k=D.setups[setupI].kinds;$('legend').innerHTML=D.kinds.map((_,i)=>`<span class="chip${k.includes(i)?'':' off'}"><i style="background:var(--k${i})"></i>${KN[i]}</span>`).join('')+`<span class="chip"><i style="background:var(--man)"></i>trade manual</span>${D.setups[setupI].cart?'<span class="chip"><i style="background:var(--lost)"></i>perdido (sem caixa, tracejado cinza)</span><span class="chip"><i style="background:var(--red)"></i>reduzido (caixa parcial)</span>':''}<span class="chip"><i style="background:var(--ma);height:3px"></i>MM50</span><span class="chip"><i style="background:var(--ma30);height:3px"></i>MM${MMP}</span><span class="chip"><i style="background:var(--ema);height:3px"></i>MME8</span><span class="chip"><i style="background:var(--dbg);border:1px solid var(--axis)"></i>meses D (fundo)</span><span class="chip"><i style="background:#1e9e4a"></i><i style="background:#d03b3b"></i><i style="background:#e6b422"></i><i style="background:#9b9a92"></i>LENS (faixa): alta · baixa · lateral · ruído</span><span class="chip"><i style="background:#3b6fd4"></i>no pool (faixa azul)</span>`}
// ---------- números ----------
const f1=(v,suf='%',plus=true)=>v==null||!isFinite(v)?'–':((plus&&v>0?'+':'')+v.toFixed(1)+suf);
const cls=v=>v>0?'pos':v<0?'neg':'';
function tilesHTML(s,extra=''){return `<div class="tile"><b>${s.n}</b><span>trades</span></div><div class="tile"><b class="${cls(s.ret)}">${f1(s.ret)}</b><span>retorno total</span></div>
 <div class="tile"><b>${f1(s.ano)}</b><span>ao ano</span></div><div class="tile"><b>${f1(s.acerto,'%',false)}</b><span>acerto</span></div>
 <div class="tile"><b>${s.pf==null?'–':s.pf.toFixed(2)}</b><span>profit factor</span></div><div class="tile"><b>${f1(s.dd,'%',false)}</b><span>DD máx</span></div>`+extra}
function numbers(){const si=setupI;const mine=flat(si,sym);const sA=stats(mine,yearsOf(sym));
 $('tA').textContent=sym+' · '+D.setups[si].nome;$('tilesA').innerHTML=tilesHTML(sA);
 let all=[],nEd=0;const per=[];let y0=Infinity,y1=0;
 for(const s of D.syms){const F=flat(si,s);all=all.concat(F);const st=stats(F,yearsOf(s));per.push([s,st]);const E=ed(si,s);nEd+=Object.keys(E.rm).length+Object.keys(E.mod).length+E.add.length;
  y0=Math.min(y0,+new Date(D.assets[s].start));y1=Math.max(y1,+new Date(D.assets[s].t[D.assets[s].t.length-1]))}
 const sT=stats(all,(y1-y0)/864e5/365.25);
 $('tT').textContent=CART?'Carteira: banca única de '+CART.bank.toLocaleString('pt-BR')+' USD para os '+D.syms.length+' ativos (risco alvo '+CART.risk+')':'Total dos '+D.syms.length+' ativos (bancas somadas)';
 $('tilesT').innerHTML=tilesHTML(sT,`<div class="tile"><b>${per.filter(([,s])=>s.ret>0).length}/${D.syms.length}</b><span>ativos positivos</span></div><div class="tile"><b>${f1(D.bench['Todas (peso igual)'])}</b><span>ações (peso igual), soma ${ML}</span></div>`+(CART?`<div class="tile"><b>${D.syms.reduce((n,s)=>n+trades(si,s).filter(t=>t.red&&t.q!=null).length,0)}</b><span>reduzidos (caixa)</span></div><div class="tile"><b>${D.syms.reduce((n,s)=>n+((D.assets[s].lost||[])[si]||[]).length,0)}</b><span>perdidos (sem caixa)</span></div>`:''));
 $('edits').textContent=(CART?'Trades e quantidades da simulação da carteira (com redução). Editar não refaz a carteira: remover um trade não libera caixa para outros; trade novo ou stop alterado usa o sizing do risco alvo. ':'')+(nEd?`${nEd} edição(ões) neste setup (removidos, alterados ou adicionados).`:'Sem edições neste setup: resultado igual ao do backtest.')+(CANSAVE?'':' Este visualizador não permite salvar: as edições se perdem ao recarregar (abra o arquivo no Chrome/Safari para salvar).');
 $('perAsset').innerHTML='<table><tr><th>Ativo</th><th>Trades</th><th>Retorno</th><th>DD</th><th>Acerto</th><th>PF</th><th title="Ação '+ML+'">Ação</th></tr>'+per.map(([s,st])=>`<tr${s===sym?' style="font-weight:600"':''}><td>${s}</td><td>${st.n}</td><td class="${cls(st.ret)}">${f1(st.ret)}</td><td>${f1(st.dd,'%',false)}</td><td>${st.acerto==null?'–':st.acerto.toFixed(0)+'%'}</td><td>${st.pf==null?'–':st.pf.toFixed(2)}</td><td class="${cls(D.bench[s])}">${f1(D.bench[s])}</td></tr>`).join('')+'</table><div class="hint">Ação: retorno da ação comprada e mantida só nos meses do teste, somado mês a mês (src/benchmark.py). Acerto: % de trades com lucro. PF: soma dos lucros ÷ soma dos prejuízos, em USD.</div>';
 // por ano
 const yrs=[...new Set(all.map(t=>t.xd.slice(0,4)))].sort();
 const yr=(L,y)=>{const x=L.filter(t=>t.xd.slice(0,4)===y).sort((a,b)=>a.xd<b.xd?-1:1);const p=x.map(t=>t.p);return[100*p.reduce((a,b)=>a+b,0)/BANK,100*ddOf(p)/BANK,p.length]};
 $('years').innerHTML='<table><tr><th>Ano</th><th>'+sym+' retorno</th><th>DD</th><th>trades</th><th>Total retorno</th><th>DD comb.</th><th>trades</th></tr>'+
  yrs.map(y=>{const a=yr(mine,y),b=yr(all,y);return `<tr><td>${y}</td><td class="${cls(a[0])}">${f1(a[0])}</td><td>${f1(a[1],'%',false)}</td><td>${a[2]}</td><td class="${cls(b[0])}">${f1(b[0])}</td><td>${f1(b[1],'%',false)}</td><td>${b[2]}</td></tr>`}).join('')+'</table>'}
// ---------- painel do trade ----------
const fp=v=>v==null?'–':(+v).toFixed(2);
function panel(){const P=$('panel'),A=D.assets[sym];
 if(mode==='new1'||mode==='new2'){const d=draft||{};
  P.innerHTML=`<h2>Novo trade</h2><div class="hint">${mode==='new1'?'Clique no candle de entrada.':'Clique no candle de saída (depois da entrada).'}</div>`+
  (d.ei!=null?`<div class="form" style="margin-top:8px"><span>Entrada</span><b>${fd(A.t[d.ei])}</b><span>Preço entrada</span><input id="fEp" value="${fp(d.ep)}"><span>Stop</span><input id="fSp" value="${fp(d.sp)}">`+
   (d.xi!=null?`<span>Saída</span><b>${fd(A.t[d.xi])}</b><span>Preço saída</span><input id="fXp" value="${fp(d.xp)}">`:'')+'</div>':'')+
  `<div class="row">${d.xi!=null?'<button id="fAdd" class="on">Adicionar trade</button>':''}<button id="fCancel">Cancelar</button></div><div class="hint" id="fErr"></div>`;
  $('fCancel').onclick=()=>{mode=null;draft=null;refresh()};
  if(d.xi!=null)$('fAdd').onclick=()=>{const ep=+$('fEp').value,sp=+$('fSp').value,xp=+$('fXp').value;
   if(!(ep>0&&sp>0&&xp>0)){$('fErr').textContent='Preços inválidos.';return}if(sp>=ep){$('fErr').textContent='O stop precisa ficar abaixo da entrada.';return}
   ed(setupI,sym).add.push({ei:d.ei,xi:d.xi,ep,sp,xp});save();mode=null;sel='a'+(ed(setupI,sym).add.length-1);draft=null;refresh()};
  return}
 const T=trades(setupI,sym,true).find(t=>t.id===sel);
 if(!T){P.innerHTML='<h2>Trade</h2><div class="hint">Clique num trade no gráfico.</div>';return}
 const q=qty(T),pl=q*(T.xp-T.ep);
 P.innerHTML=`<h2>Trade ${T.k<0?'manual':KN[T.k]}${T.removed?'<span class="tag">removido</span>':''}${T.modified?'<span class="tag">alterado</span>':''}${!T.orig?'<span class="tag">adicionado</span>':''}</h2>
 <div class="form"><span>Entrada</span><b>${fd(A.t[T.ei])} · ${fp(T.ep)}</b><span>Stop</span><input id="fSp" value="${fp(T.sp)}">
 ${T.tg!=null?`<span>Alvo original</span><b>${fp(T.tg)}</b>`:''}<span>Saída</span><b id="fXd">${fd(A.t[T.xi])}</b><span>Preço saída</span><input id="fXp" value="${fp(T.xp)}">
 <span>Duração</span><b>${dur(A,T.ei,T.xi)}</b><span>Motivo</span><b>${T.why}</b><span>Quantidade</span><b>${q}${T.red?' (reduzida: faltou caixa)':''}</b><span>Resultado</span><b class="${cls(pl)}">${(pl>0?'+':'')+pl.toFixed(0)} USD · ${(pl>0?'+':'')+(100*pl/BANK).toFixed(2)}% da banca</b></div>
 <div class="row">${T.removed?'<button id="fRestore">Restaurar</button>':`<button id="fApply">Aplicar preços</button><button id="fRm">Remover</button>`}
 ${T.modified?'<button id="fUndo">Voltar ao original</button>':''}<button id="fClose">Fechar</button></div><div class="hint" id="fErr">${T.removed?'':'Para mudar a saída: arraste a bolinha ● ou clique num candle depois da entrada (o preço é o do clique, dentro da máxima/mínima do candle). Esc fecha.'}</div>`;
 const E=ed(setupI,sym);
 $('fClose').onclick=()=>{sel=null;mode=null;refresh()};
 if(T.removed){$('fRestore').onclick=()=>{delete E.rm[T.id];save();refresh()};return}
 $('fRm').onclick=()=>{if(T.orig)E.rm[T.id]=1;else E.add.splice(+T.id.slice(1),1);if(!T.orig)sel=null;save();mode=null;refresh()};
 $('fApply').onclick=()=>{const sp=+$('fSp').value,xp=+$('fXp').value;if(!(sp>0&&xp>0)){$('fErr').textContent='Preços inválidos.';return}if(sp>=T.ep){$('fErr').textContent='O stop precisa ficar abaixo da entrada.';return}
  if(T.orig){E.mod[T.id]=Object.assign(E.mod[T.id]||{},{sp,xp})}else{Object.assign(E.add[+T.id.slice(1)],{sp,xp})}save();refresh()};
 if($('fUndo'))$('fUndo').onclick=()=>{delete E.mod[T.id];save();refresh()}}
// ---------- gráfico ----------
function rc(){const s=getComputedStyle(document.documentElement);['surface','panel','ink','ink2','muted','grid','axis','candle','win','loss','ma','ma30','ema','sel','man','lost','red','k0','k1','k2','k3','k4','k5','k6','dbg'].forEach(k=>css[k]=s.getPropertyValue('--'+k).trim())}
let W=0,H=0,AX=62,MH=0,SH=0;const TOP=10,TA=22;
function size(){const r=devicePixelRatio||1;W=box.clientWidth;H=Math.max(440,Math.min(innerHeight-260,880));SH=Math.round(Math.max(90,Math.min(150,H*.2)));MH=H-SH-TA;cv.width=W*r;cv.height=H*r;cv.style.height=H+'px';ctx.setTransform(r,0,0,r,0,0);AX=W<600?50:62}
const PW=()=>W-AX,N=()=>D.assets[sym].t.length,bw=()=>PW()/view.n,xOf=i=>(i-view.start+.5)*bw();let lo,hi;
function clamp(){view.n=Math.max(25,Math.min(N()+10,view.n));view.start=Math.max(-5,Math.min(N()-view.n*.3,view.start))}
function fitView(){view.n=260;view.start=Math.max(0,N()-260);clamp()}
const yOf=p=>TOP+(MH-TOP-8)*(1-(p-lo)/(hi-lo)),pOf=y=>lo+(1-(y-TOP)/(MH-TOP-8))*(hi-lo),yK=k=>MH+8+(SH-14)*(1-k/100);
let xdrag=null;   // arrasto da saída: {id, ei, xi, xp}
const eff=t=>xdrag&&t.id===xdrag.id?Object.assign({},t,{xi:xdrag.xi,xp:xdrag.xp}):t;
function draw(){rc();const A=D.assets[sym],a=Math.max(0,Math.floor(view.start)),b=Math.min(N()-1,Math.ceil(view.start+view.n)),bwv=bw();
 lo=1/0;hi=-1/0;for(let i=a;i<=b;i++){lo=Math.min(lo,A.l[i]);hi=Math.max(hi,A.h[i])}const pd=(hi-lo)*.06||1;lo-=pd;hi+=pd;
 ctx.fillStyle=css.panel;ctx.fillRect(0,0,W,H);ctx.font='11px system-ui,sans-serif';
 const inD=i=>DM.has(A.t[i].slice(0,7));ctx.fillStyle=css.dbg;for(let i=a;i<=b;i++){if(!inD(i))continue;let j=i;while(j<b&&inD(j+1))j++;const x0=Math.max(0,xOf(i)-bwv/2),x1=Math.min(PW(),xOf(j)+bwv/2);if(x1>x0)ctx.fillRect(x0,0,x1-x0,H-TA);i=j}
 const raw=(hi-lo)/6,m=10**Math.floor(Math.log10(raw)),st=[1,2,5,10].map(x=>x*m).find(x=>x>=raw);
 ctx.strokeStyle=css.grid;ctx.lineWidth=1;ctx.fillStyle=css.muted;for(let v=Math.ceil(lo/st)*st;v<=hi;v+=st){const y=Math.round(yOf(v))+.5;ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(PW(),y);ctx.stroke();ctx.fillText(v>=100?v.toFixed(0):v.toFixed(2),PW()+6,y+4)}
 let lm=null;for(let i=a;i<=b;i++){const mo=A.t[i].slice(0,7);if(mo!==lm){const mm=+mo.slice(5);if(i>a&&(view.n<160||mm===1||(view.n<500&&mm%3===1))){ctx.fillStyle=css.muted;ctx.fillText(mm===1?mo.slice(0,4):mo.slice(5)+'/'+mo.slice(2,4),xOf(i)-8,H-7)}lm=mo}}
 // faixa do LENS (estado de cada dia lido só com as velas até ele, como no filtro)
 if(A.pool){const y0=MH-17;ctx.fillStyle='#3b6fd4';for(let i=a;i<=b;i++)if(A.pool[i])ctx.fillRect(xOf(i)-bwv/2,y0,Math.max(1,bwv+.5),6)}
 if(A.lens){const y0=MH-9;for(let i=a;i<=b;i++){const e=A.lens[i];if(e==null)continue;ctx.fillStyle=LC[e];ctx.fillRect(xOf(i)-bwv/2,y0,Math.max(1,bwv+.5),7)}}
 // painel do Slow Stoch do setup (14/3 ou 8/3; %K e %D 3), com 20/80 e os níveis da saída tracejados
 const S8=D.setups[setupI].k8,KK=S8?A.k8:A.k,KD=S8?A.kd8:A.kd;
 ctx.strokeStyle=css.axis;ctx.beginPath();ctx.moveTo(0,MH+.5);ctx.lineTo(PW(),MH+.5);ctx.stroke();
 if(PNL==='atr'){const AR=atrArr(sym);let amn=Infinity,amx=-Infinity;for(let i=a;i<=b;i++){const v=AR[i];if(v==null)continue;amn=Math.min(amn,v);amx=Math.max(amx,v)}
  if(amx>amn){const pad=(amx-amn)*.08;amn-=pad;amx+=pad;const yA=v=>MH+8+(SH-14)*(1-(v-amn)/(amx-amn));ctx.fillStyle=css.muted;
   for(const v of [amn+pad,amx-pad]){ctx.fillText(v>=10?v.toFixed(1):v.toFixed(2),PW()+6,yA(v)+4)}
   const hv=hover!=null&&AR[hover]!=null?` · ${fp(AR[hover])} (${(100*AR[hover]/A.c[hover]).toFixed(2)}% do preço)`:'';ctx.fillText('ATR 14'+hv,6,MH+16);
   ctx.strokeStyle=css.ink;ctx.lineWidth=1.4;ctx.beginPath();let o2=false;for(let i=a;i<=b;i++){const v=AR[i];if(v==null){o2=false;continue}const x=xOf(i),y=yA(v);o2?ctx.lineTo(x,y):ctx.moveTo(x,y);o2=true}ctx.stroke()}}
 else{
 ctx.setLineDash([5,4]);ctx.lineWidth=1;ctx.strokeStyle=css.muted;for(const v of [20,80,...D.setups[setupI].lv]){const y=Math.round(yK(v))+.5;ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(PW(),y);ctx.stroke();ctx.fillStyle=css.muted;ctx.fillText(v,PW()+6,y+4)}ctx.setLineDash([]);
 ctx.fillStyle=css.muted;ctx.fillText(S8?'Slow Stoch 8/3':'Slow Stoch 14/3',6,MH+16);
 for(const[arr,col,w]of[[KD,css.muted,1],[KK,css.ink,1.4]]){ctx.strokeStyle=col;ctx.lineWidth=w;ctx.beginPath();let o2=false;for(let i=a;i<=b;i++){const v=arr[i];if(v==null){o2=false;continue}const x=xOf(i),y=yK(v);o2?ctx.lineTo(x,y):ctx.moveTo(x,y);o2=true}ctx.stroke()}}
 for(const[arr,col]of[[A.ma,css.ma],...(MMV?[[mmArr(sym),css.ma30]]:[]),[A.ema,css.ema]]){ctx.strokeStyle=col;ctx.lineWidth=1.6;ctx.beginPath();let on=false;for(let i=a;i<=b;i++){const v=arr[i];if(v==null){on=false;continue}const x=xOf(i),y=yOf(v);on?ctx.lineTo(x,y):ctx.moveTo(x,y);on=true}ctx.stroke()}
 const SM=sigMap(setupI,sym),cw=Math.max(1,Math.min(14,bwv*.7));
 for(let i=a;i<=b;i++){const x=xOf(i),up=A.c[i]>=A.o[i];const sg=SM[i]||[];const col=sg.length?css['k'+sg[0]]:css.candle;
  ctx.strokeStyle=col;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(Math.round(x)+.5,yOf(A.h[i]));ctx.lineTo(Math.round(x)+.5,yOf(A.l[i]));ctx.stroke();
  const y1=yOf(Math.max(A.o[i],A.c[i])),y2=yOf(Math.min(A.o[i],A.c[i])),hh=Math.max(1,y2-y1);
  if(bwv>2.5){if(up&&!sg.length){ctx.fillStyle=inD(i)?css.dbg:css.panel;ctx.fillRect(x-cw/2,y1,cw,hh);ctx.strokeRect(x-cw/2+.5,y1+.5,cw-1,Math.max(0,hh-1))}else{ctx.fillStyle=col;ctx.fillRect(x-cw/2,y1,cw,hh)}}
  if(sg.length>1&&bwv>=7){ctx.fillStyle=css.ink2;ctx.textAlign='center';ctx.fillText(sg.map(k=>KN[k][0]).join(''),x,yOf(A.h[i])-4);ctx.textAlign='left'}}
 const pill=(txt,x,y,col)=>{ctx.font='bold 10px system-ui,sans-serif';const w=ctx.measureText(txt).width+8;ctx.globalAlpha=1;ctx.fillStyle=css.panel;ctx.fillRect(x-w/2,y-7,w,14);ctx.strokeStyle=col;ctx.lineWidth=1;ctx.strokeRect(x-w/2+.5,y-6.5,w-1,13);ctx.fillStyle=col;ctx.textAlign='center';ctx.fillText(txt,x,y+3.5);ctx.textAlign='left'};
 const PL=[];for(const L of (A.lost&&A.lost[setupI])||[]){const[ei,xi,k,ep,sp,xp]=L;if(xi<a-1||ei>b+1)continue;const xe=xOf(ei),xx=xOf(xi),ye=yOf(ep),yx=yOf(xp);
  ctx.globalAlpha=.8;ctx.strokeStyle=css.lost;ctx.lineWidth=1.5;ctx.setLineDash([4,3]);ctx.beginPath();ctx.moveTo(xe,ye);ctx.lineTo(xx,yx);ctx.stroke();ctx.setLineDash([]);
  ctx.beginPath();ctx.moveTo(xe,ye-7);ctx.lineTo(xe-6,ye+4);ctx.lineTo(xe+6,ye+4);ctx.closePath();ctx.stroke();ctx.beginPath();ctx.arc(xx,yx,3.5,0,7);ctx.stroke();
  ctx.globalAlpha=1;PL.push([bwv>=3?'perdido':'P',xe,yOf(A.l[ei])+14,css.lost])}
 for(const t0 of trades(setupI,sym,true)){const t=eff(t0);if(t.xi<a-1||t.ei>b+1)continue;const xe=xOf(t.ei),xx=xOf(t.xi),ye=yOf(t.ep),yx=yOf(t.xp),win=t.xp>t.ep,isSel=t.id===sel;
  ctx.globalAlpha=t.removed?.25:1;
  if(isSel){ctx.setLineDash([4,3]);ctx.lineWidth=1;ctx.strokeStyle=css.loss;ctx.beginPath();ctx.moveTo(xe,yOf(t.sp));ctx.lineTo(xx,yOf(t.sp));ctx.stroke();
   if(t.tg!=null){ctx.strokeStyle=css.win;ctx.beginPath();ctx.moveTo(xe,yOf(t.tg));ctx.lineTo(xx,yOf(t.tg));ctx.stroke()}ctx.setLineDash([])}
  ctx.strokeStyle=win?css.win:css.loss;ctx.lineWidth=isSel?3.5:2;if(t.modified||!t.orig)ctx.setLineDash([6,3]);ctx.beginPath();ctx.moveTo(xe,ye);ctx.lineTo(xx,yx);ctx.stroke();ctx.setLineDash([]);
  ctx.fillStyle=t.k<0?css.man:css['k'+t.k];ctx.strokeStyle=isSel?css.sel:css.panel;ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(xe,ye-7);ctx.lineTo(xe-6,ye+4);ctx.lineTo(xe+6,ye+4);ctx.closePath();ctx.stroke();ctx.fill();
  ctx.fillStyle=win?css.win:css.loss;ctx.beginPath();ctx.arc(xx,yx,isSel?6:4.5,0,7);ctx.stroke();ctx.fill();
  if(t.red&&t.q!=null&&!t.removed)PL.push([bwv>=3?'reduzido':'R',xe,yOf(A.l[t.ei])+14,css.red]);ctx.globalAlpha=1;
  if(isSel&&!t.removed&&PNL==="st"){ctx.strokeStyle=css.loss;ctx.globalAlpha=.6;ctx.beginPath();ctx.moveTo(xx,yx);ctx.lineTo(xx,yK(KK[t.xi]??50));ctx.setLineDash([2,3]);ctx.stroke();ctx.setLineDash([]);ctx.globalAlpha=1}}
 for(const[txt,x,y,col] of PL)pill(txt,x,y,col);
 if(draft&&draft.ei!=null){ctx.strokeStyle=css.sel;ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(xOf(draft.ei),TOP);ctx.lineTo(xOf(draft.ei),H-TA);ctx.stroke();ctx.setLineDash([])}
 ctx.strokeStyle=css.axis;ctx.beginPath();ctx.moveTo(PW()+.5,TOP);ctx.lineTo(PW()+.5,H-TA);ctx.stroke();
 // mira (como no TradingView): linhas tracejadas no candle e na altura do mouse, preço no eixo da direita e data embaixo
 if(hover!=null&&hover>=a&&hover<=b){const x=Math.round(xOf(hover))+.5;ctx.strokeStyle=css.muted;ctx.lineWidth=1;ctx.setLineDash([4,4]);
  ctx.beginPath();ctx.moveTo(x,TOP);ctx.lineTo(x,H-TA);ctx.stroke();
  const lab=(txt,cx,cy,al)=>{ctx.font='11px system-ui,sans-serif';const w=ctx.measureText(txt).width+10,h=18;let bx=al==='c'?cx-w/2:cx;bx=Math.max(0,Math.min(W-w,bx));
   ctx.fillStyle=css.ink;ctx.fillRect(bx,cy-h/2,w,h);ctx.fillStyle=css.panel;ctx.fillText(txt,bx+5,cy+4)};
  if(hoverY!=null&&hoverY>=TOP&&hoverY<=H-TA){const y=Math.round(hoverY)+.5;ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(PW(),y);ctx.stroke();ctx.setLineDash([]);
   if(hoverY<MH){const v=pOf(hoverY);lab(v>=1000?v.toFixed(1):v.toFixed(2),PW()+1,hoverY,'l')}
   else if(hoverY>MH+8){const k=(1-(hoverY-MH-8)/(SH-14))*100;if(k>=0&&k<=100)lab(k.toFixed(1),PW()+1,hoverY,'l')}}
  ctx.setLineDash([]);lab(fd(A.t[hover]),x,H-TA/2,'c')}}
function hit(px,py){let best=null,bd=10;for(const t of trades(setupI,sym,true)){const x1=xOf(t.ei),y1=yOf(t.ep),x2=xOf(t.xi),y2=yOf(t.xp);
  const dx=x2-x1,dy=y2-y1,L=dx*dx+dy*dy;let u=L?((px-x1)*dx+(py-y1)*dy)/L:0;u=Math.max(0,Math.min(1,u));const d=Math.hypot(px-(x1+u*dx),py-(y1+u*dy));if(d<bd){bd=d;best=t}}return best}
function idxAt(px){return Math.round(view.start+px/bw()-.5)}
function hitExit(px,py){let best=null,bd=10;for(const t of trades(setupI,sym,false)){const d=Math.hypot(px-xOf(t.xi),py-yOf(t.xp));if(d<bd){bd=d;best=t}}return best}
function setExit(T,xi,xp){const E=ed(setupI,sym);xp=Math.round(xp*100)/100;if(T.orig)E.mod[T.id]=Object.assign(E.mod[T.id]||{},{xi,xp});else Object.assign(E.add[+T.id.slice(1)],{xi,xp});save()}
function exitAt(T,px,py){const A=D.assets[sym];const i=Math.max(T.ei,Math.min(N()-1,idxAt(px)));const p=Math.max(A.l[i],Math.min(A.h[i],py<MH?pOf(py):A.c[i]));return[i,p]}
let drag=null;
cv.addEventListener('wheel',e=>{e.preventDefault();const r=cv.getBoundingClientRect(),fx=Math.min(1,(e.clientX-r.left)/PW()),i=view.start+fx*view.n;view.n*=e.deltaY>0?1.15:1/1.15;view.start=i-fx*view.n;clamp();draw()},{passive:false});
cv.addEventListener('pointerdown',e=>{const r=cv.getBoundingClientRect(),px=e.clientX-r.left,py=e.clientY-r.top;cv.setPointerCapture(e.pointerId);
 const h=mode?null:hitExit(px,py);if(h){xdrag={id:h.id,ei:h.ei,xi:h.xi,xp:h.xp,x0:h.xi,p0:h.xp};sel=h.id;panel();draw();return}
 drag={x:e.clientX,y:e.clientY,s:view.start,moved:false}});
cv.addEventListener('pointermove',e=>{const r=cv.getBoundingClientRect(),px=e.clientX-r.left,py=e.clientY-r.top;
 hoverY=py;if(xdrag){const T=trades(setupI,sym,true).find(t=>t.id===xdrag.id);const[i,p]=exitAt(T,px,py);xdrag.xi=i;xdrag.xp=p;hover=i;draw();
  const q=qty(T),pl=q*(p-T.ep),A=D.assets[sym];tip.innerHTML=`Saída: <b>${fd(A.t[i])}</b> · ${fp(p)} · ${dur(A,T.ei,i)}<br>Resultado: <b class="${cls(pl)}">${(pl>0?'+':'')+pl.toFixed(0)} USD · ${(pl>0?'+':'')+(100*pl/BANK).toFixed(2)}% da banca</b>`;
  tip.style.display='block';tip.style.left=Math.min(px+14,box.clientWidth-tip.offsetWidth)+'px';tip.style.top=Math.max(0,py-50)+'px';cv.style.cursor='grabbing';return}
 if(drag){if(Math.abs(e.clientX-drag.x)>4)drag.moved=true;if(drag.moved){view.start=drag.s-(e.clientX-drag.x)/bw();clamp();tip.style.display='none';draw();return}}
 const i=idxAt(px),A=D.assets[sym];if(i>=0&&i<N()&&px<PW()){hover=i;draw();const t=mode?null:hit(px,py);
  let h=`<b>${fd(A.t[i])}</b><br>A ${fp(A.o[i])} · M ${fp(A.h[i])} · m ${fp(A.l[i])} · F ${fp(A.c[i])}`;const sg=sigMap(setupI,sym)[i]||[];if(sg.length)h+='<br>Sinal: '+sg.map(k=>KN[k]).join(' · ');if(A.lens){const e=A.lens[i];h+='<br>LENS: '+(e==null?'sem leitura':`<b style="color:${LC[e]}">${LN[e]}</b>`)+' · filtro no fechamento: '+(A.filt[i]?'libera':'bloqueia')}if(A.pool)h+='<br>Pool no fechamento: '+(A.pool[i]?'<b style="color:#3b6fd4">dentro</b>':'fora')
  if(t)h+=`<br>${t.removed?'(removido) ':''}Trade ${t.k<0?'manual':KN[t.k]}: ${fd(A.t[t.ei])} ${fp(t.ep)} → ${fd(A.t[t.xi])} ${fp(t.xp)}${t.red&&t.q!=null?` · <b style="color:${css.red}">reduzido: ${t.q} ações (faltou caixa)</b>`:''} · clique para editar`;
  for(const L of (A.lost&&A.lost[setupI])||[])if(L[0]===i){const pl=L[7]*(L[5]-L[3]);h+=`<br><b style="color:${css.lost}">Sinal perdido (sem caixa)</b>: ${KN[L[2]]} ${fp(L[3])} → ${fd(A.t[L[1]])} ${fp(L[5])} · teria dado ${(pl>0?'+':'')+pl.toFixed(0)} USD com ${L[7]} ações`}
  if(mode==='new1')h+='<br><b>Clique para marcar a entrada</b>';if(mode==='new2'||mode==='exit')h+='<br><b>Clique para marcar a saída</b>';
  tip.innerHTML=h;tip.style.display='block';const R=box.getBoundingClientRect();let x=px+14,y=py+14;if(x+tip.offsetWidth>R.width)x=px-tip.offsetWidth-14;if(y+tip.offsetHeight>R.height)y=py-tip.offsetHeight-14;tip.style.left=Math.max(0,x)+'px';tip.style.top=Math.max(0,y)+'px';
  cv.style.cursor=mode?'crosshair':(hitExit(px,py)?'move':(t?'pointer':'crosshair'))}else{hover=null;hoverY=null;tip.style.display='none';draw()}});
cv.addEventListener('pointerup',e=>{if(xdrag){const T=trades(setupI,sym,true).find(t=>t.id===xdrag.id);if(xdrag.xi!==xdrag.x0||Math.abs(xdrag.xp-xdrag.p0)>1e-9)setExit(T,xdrag.xi,xdrag.xp);xdrag=null;refresh();return}
 const was=drag;drag=null;if(!was||was.moved)return;const r=cv.getBoundingClientRect(),px=e.clientX-r.left,py=e.clientY-r.top,i=idxAt(px),A=D.assets[sym];
 if(i<0||i>=N()||px>=PW())return;
 if(mode==='new1'){draft={ei:i,ep:A.c[i],sp:A.l[i]};mode='new2';refresh();return}
 if(mode==='new2'){if(i<=draft.ei)return;draft.xi=i;draft.xp=A.c[i];refresh();return}
 const t=hit(px,py);if(t){sel=t.id;refresh();return}
 // trade selecionado + clique num candle depois da entrada: a saída vai para ali (preço do clique, limitado à máxima/mínima)
 const T=sel&&trades(setupI,sym,true).find(x=>x.id===sel);if(T&&!T.removed&&i>=T.ei){const[xi,p]=exitAt(T,px,py);setExit(T,xi,p);refresh();return}
 sel=null;refresh()});
cv.addEventListener('pointerleave',()=>{hover=null;hoverY=null;tip.style.display='none';draw()});
addEventListener('keydown',e=>{if(e.key==='Escape'){mode=null;draft=null;sel=null;xdrag=null;refresh()}});
function refresh(){$('bNew').classList.toggle('on',mode==='new1'||mode==='new2');$('mode').textContent=mode==='new1'?'Novo trade: clique no candle de entrada (Esc cancela).':mode==='new2'?'Novo trade: clique no candle de saída (Esc cancela).':(sel?'Trade selecionado: arraste a bolinha ● ou clique num candle depois da entrada para mudar a saída (Esc solta o trade).':'');
 legend();numbers();panel();draw()}
addEventListener('resize',()=>{size();draw()});matchMedia('(prefers-color-scheme: dark)').addEventListener('change',draw);
size();fitView();refresh();
})();
</script></body></html>"""
os.makedirs(RESULTS, exist_ok=True)
out = os.path.join(RESULTS, 'campanhas_editor.html')
open(out, 'w').write(HTML.replace('__DATA__', json.dumps(data, separators=(',', ':'), default=str)))
print(out, os.path.getsize(out), '| meses:', MONTHS)
