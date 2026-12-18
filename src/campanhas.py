"""Estratégia "Campanhas": só compras, tudo no diário. Independente do setup Slow Stoch semanal.
Filtro (padrão desde 06/12/2026, CAMP_FILTRO=mm50_lens): MM50 diária subindo (MM50 > MM50 de 4 pregões atrás) e o LENS
  fora de BAIXA, os dois no último candle fechado antes da entrada (sem leitura do LENS vale só a MM50). CAMP_FILTRO=mm50: só a
  MM50 (o padrão anterior). CAMP_FILTRO=lens: em vez da MM50, o indicador LENS em ALTA (estado 1) no último candle fechado; lens12: ALTA ou ALTA SUAVE
  (1 ou 2).
  Em estudo: mm20 (MM20 subindo), acima50 (fechamento acima da MM50), mm50ou20 (MM50 ou MM20 subindo), mm50ouacima
  (MM50 subindo, ou fechamento acima da MM50 com a MM20 subindo).
  Estados lidos dia a dia só com as velas até o dia (src/lens_estados.py, cache em results/lens/).
Gatilhos (compra por ordem stop 0,01 USD acima do preço de gatilho, sempre, desde 08/12/2026; antes 1 tick = min(0,01; 0,05% do preço)):
  123     fundo de 3 candles (mínima do meio < vizinhas); gatilho máx. do 3º; stop mín. do 2º
  inside  candle dentro do anterior; gatilho máx. do inside; stop mín. do candle-mãe
  trap    candle perde o último fundo de 123 não violado (até 50 candles atrás); gatilho máx. dele no candle seguinte
          (ou no 2º se o 1º for inside); stop mín. do candle da armadilha
  bvi     barra vermelha ignorada: único candle vermelho depois de >= 3 brancos; gatilho máx. dele, acima da MME8; stop mín.
  ssi     sombra superior ignorada: sombra superior >= 50% da amplitude; gatilho máx., acima da MME8; stop mín.
  trapmm  trap na MM50: mínima toca/fura a MM50 e fecha acima, vindo de fechamento acima; gatilho máx.; stop mín.
  gap     gap de baixa (abertura < mín. anterior); entrada quando volta à mín. anterior + 0,01 USD no próprio candle do gap;
          stop 1% abaixo da entrada (CAMP_GAP_STOP, abaixo)
Cancelamento (padrão desde 17/12/2026, CAMP_CANCELA): menos no gap, a ordem é cancelada se o preço perde a mínima do candle do
  sinal antes de chegar ao gatilho (no inside, a mínima do próprio inside).
Saídas (cada teste roda com todas): topo (último topo diário acima da entrada, senão 2R), 2R, 3R,
  sinal (qualquer gatilho de venda espelhado formado depois da entrada), stoch (Slow Stoch 14/3 %K > 80 no fechamento).
  Variantes do Slow Stoch (%K no fechamento; sufixo _14 = 14/3, _8 = 8/3; "na entrada" = %K do último candle fechado antes dela):
    stoch / stoch_8   %K > 80
    stoch85_*         %K >= 85        stoch90_*   %K >= 90
    stoch95_*         entrada com %K >= 70: sai com %K >= 95; entrada com %K < 70: sai com %K >= 80
    stochcx_*         entrada com %K >= 70: sai quando o %K, depois de ter ficado >= 80 (vale o da entrada), fecha abaixo de 80;
                      entrada com %K < 70: sai com %K >= 80
  Stop com folga de Fibonacci (padrão desde 12/11/2026, CAMP_FIB=0.14): em vez da mínima exata do candle de referência,
  mínima - 0,14 x (máxima - mínima) desse candle (ex.: NVDA 29/07/2026, mín. 190,01 -> 189,02 com máx. 197,07).
  Stop do gap (CAMP_GAP_STOP): pct1 (padrão desde 06/12/2026: entrada - 1%, sem olhar o futuro), atual (o padrão anterior:
  candle de alta = mínima do dia com a folga; de baixa = abertura; usa a cor do candle, que só se sabe no fechamento),
  atr05 / atr1 (entrada - 0,5 / 1 ATR14 do dia anterior),
  fundo30 (teste de 08/12/2026: mínima com a folga do fundo de 3 candles mais recente, já confirmado antes do gap, até 30
  pregões atrás e com mínima <= abertura do gap - 1%; sem fundo assim, entrada - 1% como pct1),
  min5 (menor mínima dos 5 pregões anteriores com a folga, se abaixo da abertura; senão abertura - 1%), fases (no dia da
  entrada stop na abertura - 1 ATR; do dia seguinte em diante na mínima do candle do gap com a folga), fech (no dia da entrada
  sai no fechamento se fechar abaixo da abertura; depois, mínima do candle do gap com a folga; quantidade como em fases),
  meio (no dia da entrada stop = entrada - 50% da amplitude do candle anterior ao gap, no mínimo 1% do preço; do dia
  seguinte em diante na mínima do candle do gap com a folga; quantidade pelo stop do 1º dia),
  intra (barras de 1h: mínima real até a entrada, com folga de 0,14 da faixa até a entrada; só onde há h1.csv).
  O stop vale sempre e sai no preço exato do stop; se o candle abre abaixo dele (pulou o preço), sai no fechamento desse
  candle (vale também para o stop da saída por sinal).
  Saídas em estudo (fora de EXITS, só nos scripts de pernas): pivo (stop sobe para a mínima com folga de cada fundo de 123
  confirmado depois da entrada; sem alvo), s95pivo (regra do stoch95_8, mas quando ela manda sair o stop passa para o último
  fundo e segue os fundos seguintes), mm20 / mme8 (sai no fechamento abaixo da MM20 / MME8). Saída por tempo após 260 pregões. Uma posição por vez por ativo; entradas só nos meses D.
uso: python src/campanhas.py [--desde AAAA-MM-DD] [TICKER ...]   (sem tickers = todos de data/)"""
import os, sys, glob, numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
from config import DATA_ROOT, RESULTS, EXCLUDE, MONTHS
from split import is_dev
from sizing import shares

KINDS = ['123', 'inside', 'trap', 'bvi', 'ssi', 'trapmm', 'gap']
EXITS = ['topo', '2R', '3R', 'sinal', 'stoch', 'stoch_8', 'stoch85_14', 'stoch85_8', 'stoch90_14', 'stoch90_8',
         'stoch95_14', 'stoch95_8', 'stochcx_14', 'stochcx_8']
NWHITE, SHADOW, TRAPLB, GAPWAIT, MAXBARS = 3, 0.5, 50, 1, 260   # GAPWAIT = 1: o gap fecha no candle que abriu abaixo
BANK = 10_000
# CAMP_GAP=pior: limite pessimista do gap (a mínima do dia sempre veio depois da entrada: stop na abertura,
# acionado no mesmo dia se a mínima ficou abaixo dela). O dado diário não diz a ordem intradiária.
GAP_PIOR = os.environ.get('CAMP_GAP') == 'pior'
# CAMP_GAP=1h ou 15m: resolve o dia da entrada com barras intradiárias (data/<TICKER>/h1.csv ou m15.csv), em todos os
# gatilhos: barra da entrada, mínima conhecida até ela (stop do gap) e stop/alvo no resto do dia. Dias sem dado intradiário
# seguem a convenção diária. Sufixo _pior (1h_pior, 15m_pior): dentro da barra da entrada a mínima vem sempre depois dela.
_MODE = os.environ.get('CAMP_GAP', '5m')   # padrão desde 17/12/2026 (antes 5m_gap, desde 10/12/2026, e o diário; CAMP_GAP=diario volta a ele)
if _MODE == 'diario': _MODE = ''
INTRA = {'1h': 'h1.csv', '15m': 'm15.csv', '1h_gap': 'h1.csv', '5m_gap': 'm5_ibkr.csv', '5m': 'm5_ibkr.csv'}.get(_MODE.replace('_pior', ''))
INTRA_SO_GAP = _MODE in ('1h_gap', '5m_gap')   # check de 09/12/2026: intradiário só no dia da entrada do gap; os outros gatilhos seguem o diário
# 5m_gap (09/12/2026): barras de 5 min da IBKR (src/import_ibkr.py, só pregão regular) dão só a ORDEM dos preços no dia da
# entrada do gap; preços (entrada, stop, máxima/mínima do dia) continuam os do diário do TradingView. O stop no dia da entrada
# só acontece se a mínima do diário chega ao stop E alguma barra de 5 min depois da entrada chega a ele.
# 5m (padrão desde 17/12/2026): o mesmo em TODOS os gatilhos; o gap fica idêntico ao 5m_gap. Nos outros, stop e alvo no dia da
# entrada seguem a ordem das barras de 5 min (o que veio primeiro).
INTRA_ORDEM = _MODE in ('5m_gap', '5m')
# CAMP_CANCELA=1 (padrão desde 17/12/2026, escolha do usuário; CAMP_CANCELA=0 volta à regra antiga): menos no gap, a ordem de compra é cancelada se o preço perde a mínima do candle do
# sinal (o candle cuja máxima é o gatilho; no inside, o próprio inside, não o candle-mãe) antes de chegar ao gatilho.
# Ordem pelo 5 min quando há barras do dia (CAMP_GAP=5m); sem elas, convenção diária (alta O->L->H, baixa O->H->L).
CANCELA = os.environ.get('CAMP_CANCELA', '1') not in ('', '0')
INTRA_PIOR = _MODE.endswith('_pior') and INTRA is not None
FIB = float(os.environ.get('CAMP_FIB', '0.14'))   # folga do stop: mínima - FIB x amplitude do candle de referência
GAP_STOP = os.environ.get('CAMP_GAP_STOP', 'pct1')   # padrão desde 06/12/2026 (antes 'atual')
# CAMP_SSI=eden (em teste): SSI só no éden dos traders (MME8 subindo e fechamento acima da MME8)
SSI_EDEN = os.environ.get('CAMP_SSI', '') == 'eden'
# CAMP_GAP_FUNDO=minima (em teste): gap que abre mais de 1% abaixo da mínima anterior usa como stop a mínima do dia
# conhecida até a entrada (pelo 5 min; sem 5 min: mínima do dia se o candle é de alta, abertura se é de baixa)
GAP_FUNDO = os.environ.get('CAMP_GAP_FUNDO', '') == 'minima'
FILTRO = os.environ.get('CAMP_FILTRO', 'mm50_lens')   # padrão desde 06/12/2026 (antes 'mm50')
if GAP_STOP == 'intra' and INTRA is None: INTRA = 'h1.csv'   # 1h só para o gap
GAP_INTRA_SO = GAP_STOP == 'intra' and _MODE == ''

def fib_low(h, l, k):
    """stop abaixo do candle k: mínima - FIB x amplitude"""
    return l[k] - FIB * (h[k] - l[k])

def tick(p): return min(0.01, p * 0.0005)

def prep(df):
    d = {k: df[k].values.astype(float) for k in 'ohlc'}
    c = pd.Series(d['c'])
    sma = c.rolling(50).mean().values
    d['sma'] = sma
    d['trend'] = np.r_[[False] * 4, sma[4:] > sma[:-4]]
    if FILTRO in ('lens', 'lens12', 'mm50_lens'):   # LENS em alta no candle (sem leitura = fora)
        from lens_estados import carrega
        E = carrega(df.attrs.get('sym', ''))
        if E is None: raise FileNotFoundError(f"sem estados do LENS para {df.attrs.get('sym')}: rode src/lens_estados.py")
        dts = pd.to_datetime(df.t, unit='s').dt.date.values
        if E and max(E) < dts[-1]:   # dados mais novos que o cache: esses dias ficariam sem leitura do LENS
            raise RuntimeError(f"estados do LENS de {df.attrs.get('sym')} vão até {max(E)}, dados até {dts[-1]}: rode src/lens_estados.py")
        if FILTRO == 'mm50_lens': d['trend'] = d['trend'] & np.array([E.get(x) not in (-1, -2) for x in dts])
        else:
            ok = {1} if FILTRO == 'lens' else {1, 2}
            d['trend'] = np.array([E.get(x) in ok for x in dts])
    d['ema'] = c.ewm(span=8, adjust=False).mean().values
    d['sma20'] = c.rolling(20).mean().values
    if FILTRO in ('mm20', 'acima50', 'mm50ou20', 'mm50ouacima'):   # filtros em estudo (pernas de alta)
        s20, cl = d['sma20'], d['c']
        up20 = np.r_[[False] * 4, s20[4:] > s20[:-4]]; above = cl > sma
        d['trend'] = {'mm20': up20, 'acima50': above, 'mm50ou20': d['trend'] | up20,
                      'mm50ouacima': d['trend'] | (above & up20)}[FILTRO]
    for n_, key in ((14, 'k'), (8, 'k8')):
        ll, hh = df.l.rolling(n_).min(), df.h.rolling(n_).max()
        d[key] = (100 * (df.c - ll) / (hh - ll)).rolling(3).mean().values
    pc = np.r_[np.nan, d['c'][:-1]]
    tr = np.nanmax(np.vstack([d['h'] - d['l'], np.abs(d['h'] - pc), np.abs(d['l'] - pc)]), axis=0)
    d['atr'] = pd.Series(tr).rolling(14).mean().values
    d['date'] = pd.to_datetime(df.t, unit='s').dt.date.values
    d['h1'] = {}
    f = os.path.join(os.environ.get('INTRA_ROOT') or DATA_ROOT, df.attrs.get('sym', ''), INTRA or 'h1.csv')   # INTRA_ROOT: barras intradiárias em outra pasta (src/painel.py)
    if INTRA and os.path.exists(f):
        H = pd.read_csv(f); H['date'] = pd.to_datetime(H.t, unit='s').dt.date
        d['h1'] = {k: g[['o', 'h', 'l', 'c']].values.astype(float) for k, g in H.groupby('date')}
        if INTRA_ORDEM:   # IBKR ajusta por cisões (ex.: IBM/Kyndryl) e o TV não: põe o 5 min na escala do diário do TV
            ix = {k: i for i, k in enumerate(d['date'])}
            for k, B in d['h1'].items():
                if k in ix:
                    r = np.median([d['h'][ix[k]] / B[:, 1].max(), d['l'][ix[k]] / B[:, 2].min()])
                    if abs(r - 1) > 0.002: d['h1'][k] = B * r
    return d

def entry_1h(B, trig):
    """barras intradiárias do dia: (barra da entrada, preço, menor preço conhecido até a entrada) ou None"""
    lsf = np.inf
    for k, (o, h, l, c) in enumerate(B):
        if h >= trig:
            px = max(o, trig)
            lsf = min(lsf, l if (c >= o and o < px and not INTRA_PIOR) else o)   # barra de alta: a mínima veio antes
            return k, px, lsf
        lsf = min(lsf, l)
    return None

def perdeu_antes(d, e, trig, low, B, hk):
    """True se, no dia e, o preço perde low antes de chegar ao gatilho (mesma barra: alta O->L->H, baixa O->H->L)"""
    o, h, l, c = d['o'][e], d['h'][e], d['l'][e], d['c'][e]
    if o >= trig or l >= low: return False   # abriu no gatilho ou acima, ou nunca perdeu a mínima (preços do diário)
    if o < low: return True
    if B is None: return c >= o
    if hk and B[:hk, 2].min() < low: return True
    bo, _, bl, bc = B[hk]
    return bool(bo < low or (bo < trig and bc >= bo and bl < low))

def ordem_cancelada(d, e, trig, low, B, hk):
    """(barra da entrada, cancelada?) de um gatilho que não é o gap, no dia e que chega a trig; low = mínima do candle do sinal"""
    if B is not None and INTRA_ORDEM:
        if hk is None: hk = int(np.argmax(B[:, 1]))   # 5 min não chega ao gatilho do diário: barra da máxima
        if d['o'][e] >= trig: hk = 0   # entrou na abertura
    return hk, CANCELA and perdeu_antes(d, e, trig, low, B, hk)

def signals(d, side):
    """side = 1: compras; -1: vendas (espelho). Lista de (kind, s, gatilho, stop, janela de pregões)."""
    if side == 1: o, h, l, c, ema, sma = d['o'], d['h'], d['l'], d['c'], d['ema'], d['sma']
    else: o, h, l, c, ema, sma = -d['o'], -d['l'], -d['h'], -d['c'], -d['ema'], -d['sma']
    n = len(c); out = []
    tk = lambda x: 0.01   # entrada sempre 1 centavo acima do gatilho (desde 08/12/2026; antes tick(), menor abaixo de 20 USD)
    fb = lambda k: l[k] - FIB * (h[k] - l[k]) if side == 1 else l[k]   # stop com folga (compras)
    for s in range(3, n):
        nxt = [s + 1] if s + 1 < n else []
        a, b = s - 2, s - 1
        if l[b] < l[a] and l[b] < l[s]: out.append(('123', s, h[s] + tk(h[s]), fb(b), nxt))
        if h[s] < h[s - 1] and l[s] > l[s - 1]: out.append(('inside', s, h[s] + tk(h[s]), fb(s - 1), nxt))
        # trap: último fundo de 123 (b-1 > b < b+1) ainda não violado, até TRAPLB candles atrás
        for r in range(s - 2, max(s - TRAPLB, 1) - 1, -1):
            if l[r] < l[r - 1] and l[r] < l[r + 1] and l[r + 1:s].min() > l[r]:
                if l[s] < l[r]:   # s é o primeiro candle a perder esse fundo
                    win = nxt + ([s + 2] if s + 2 < n and h[s + 1] <= h[s] and l[s + 1] >= l[s] else [])
                    out.append(('trap', s, h[s] + tk(h[s]), fb(s), win))
                break
        red = c[s] < o[s]
        if red and s >= NWHITE and all(c[s - j] > o[s - j] for j in range(1, NWHITE + 1)) and h[s] + tk(h[s]) > ema[s]:
            out.append(('bvi', s, h[s] + tk(h[s]), fb(s), nxt))
        rng = h[s] - l[s]
        if rng > 0 and (h[s] - max(o[s], c[s])) >= SHADOW * rng and h[s] + tk(h[s]) > ema[s] and \
                (not SSI_EDEN or (ema[s] > ema[s - 1] and c[s] > ema[s])):
            out.append(('ssi', s, h[s] + tk(h[s]), fb(s), nxt))
        if not np.isnan(sma[s - 1]) and l[s] <= sma[s] < c[s] and c[s - 1] > sma[s - 1]:
            out.append(('trapmm', s, h[s] + tk(h[s]), fb(s), nxt))
        if s + 1 < n and o[s + 1] < l[s]:   # gap no pregão s+1; s = último candle antes do gap
            out.append(('gap', s, l[s] + tk(l[s]), None, list(range(s + 1, min(n, s + 1 + GAPWAIT)))))
    if side == -1:   # volta para preços reais
        out = [(k, s, -g, None if st is None else -st, w) for k, s, g, st, w in out]
    return out

def last_top_above(d, px, e):
    h = d['h']
    for p in range(e - 3, max(e - 300, 2), -1):
        if h[p] > max(h[p - 2], h[p - 1]) and h[p] >= max(h[p + 1], h[p + 2]) and h[p] > px: return h[p]
    return None

def gap_stop(d, e, px):
    """stop do gap pela regra de CAMP_GAP_STOP (antes de olhar barras intradiárias)"""
    o, h, l, c, atr = d['o'], d['h'], d['l'], d['c'], d['atr']
    if GAP_STOP in ('atual', 'intra'):   # 'intra' troca pela mínima de 1h quando há dado
        return fib_low(h, l, e) if c[e] >= o[e] and not GAP_PIOR else o[e]
    if GAP_STOP == 'atr05': return px - 0.5 * atr[e - 1]
    if GAP_STOP == 'atr1': return px - atr[e - 1]
    if GAP_STOP == 'pct1': return px * 0.99
    if GAP_STOP == 'fundo30':   # fundo de 3 candles mais recente, confirmado antes do gap, até 30 pregões, com mínima <= abertura - 1%
        for k in range(e - 2, max(e - 31, 0), -1):
            if l[k] < l[k - 1] and l[k] < l[k + 1] and l[k] <= 0.99 * o[e]: return fib_low(h, l, k)
        return px * 0.99   # sem fundo assim: regra pct1
    if GAP_STOP == 'min5':
        k = e - 5 + int(np.argmin(l[e - 5:e]))
        return fib_low(h, l, k) if l[k] < o[e] else o[e] * 0.99
    if GAP_STOP in ('fases', 'fech'): return o[e] - atr[e - 1]   # stop do 1º dia (fases) e base da quantidade
    if GAP_STOP == 'meio': return px - max(0.5 * (h[e - 1] - l[e - 1]), 0.01 * px)   # 1º dia; depois, mínima do gap
    raise ValueError(GAP_STOP)

def candidates(d, buys, kinds, start_date):
    """entradas possíveis dos gatilhos em kinds, em ordem (barra, preço, gatilho): (e, px, i_kind, kind, s, stop, hk, ordem)
    ordem = (preço da ordem, stop da ordem): o que o scan manda antes da abertura, usado para a quantidade"""
    o, h, l, c = d['o'], d['h'], d['l'], d['c']; n = len(c)
    dev = is_dev(d['date']) if MONTHS == 'D' else (~is_dev(d['date']) if MONTHS == 'R' else np.ones(n, bool))
    # candidatos: primeira barra da janela que atinge o gatilho
    cands = []
    for kind, s, trig, stop, win in buys:
        if kind not in kinds: continue
        for e in win:
            if h[e] >= trig:
                px = max(o[e], trig); hk = None
                # gap: stop na mínima do candle que fechou o gap, conhecida até a entrada
                # (alta O->L->H: a mínima veio antes; baixa O->H->L: até a entrada a mínima era a abertura)
                st = gap_stop(d, e, px) if kind == 'gap' else stop
                B = d['h1'].get(d['date'][e]) if (not (GAP_INTRA_SO or INTRA_SO_GAP) or kind == 'gap') else None
                if B is not None and (r := entry_1h(B, trig)) is not None:
                    hk, px1, lsf = r
                    if not INTRA_ORDEM: px = px1
                    if kind == 'gap' and not INTRA_ORDEM: st = px * 0.99 if GAP_STOP == 'pct1' else lsf - FIB * (px - lsf)
                elif kind == 'gap' and GAP_STOP == 'intra': st = None   # sem 1h nesse dia: fora do teste
                if kind != 'gap':
                    hk, canc = ordem_cancelada(d, e, trig, l[s], B, hk)
                    if canc: break
                fundo = kind == 'gap' and GAP_FUNDO and o[e] < 0.99 * l[s]   # abriu mais de 1% abaixo da mínima anterior
                if fundo: st = lsf if (B is not None and r is not None) else (l[e] if c[e] >= o[e] else o[e])
                if st is not None and st == st and d['date'][e] >= start_date and dev[e] and d['trend'][e - 1] and st < px:
                    so = st if fundo else trig * 0.99 if kind == 'gap' and GAP_STOP == 'pct1' else (st if kind == 'gap' else stop)
                    cands.append((e, px, KINDS.index(kind), kind, s, st, hk, (trig, so)))
                break
    cands.sort()
    return cands

def trade(d, cand, exit_kind, sells_by_bar):
    """simula uma entrada; None se o trade ainda está aberto no fim da série"""
    e, px, _, kind, s, st, hk = cand[:7]
    risk = px - st
    tg = {'topo': last_top_above(d, px, e) or px + 2 * risk, '2R': px + 2 * risk, '3R': px + 3 * risk}.get(exit_kind)
    if kind == 'gap' and GAP_STOP in ('fases', 'fech', 'meio'): x = sim_gap_fases(d, e, px, st, tg, exit_kind, sells_by_bar)
    else: x = sim(d, e, px, st, tg, exit_kind, sells_by_bar, hk, kind != 'gap')
    if x is None: return None
    xd, xp, why = x
    return dict(trig=kind, sbar=s, ebar=e, xbar=xd, edate=d['date'][e], xdate=d['date'][xd], entry=px, stop_px=st, tgt_px=tg, exit=xp, reason=why)

def backtest(d, buys, sells_by_bar, kinds, exit_kind, start_date):
    trades, free = [], -1
    for cand in candidates(d, buys, kinds, start_date):
        if cand[0] <= free: continue
        t = trade(d, cand, exit_kind, sells_by_bar)
        if t is None: break   # trade ainda aberto: fim da série
        free = t['xbar']; trades.append(t)
    return trades

def bar_path(o, h, l, c, px=None):
    """preços depois da entrada no candle (convenção: alta O->L->H->C, baixa O->H->L->C); px=None: candle inteiro"""
    if px is None or o >= px: return [l, h] if c >= o else [h, l]
    return [h] if c >= o and not INTRA_PIOR else [h, l]

def sim(d, e, px, st, tg, exit_kind, sells_by_bar, hk=None, em_ordem=False):
    o, h, l, c, k = d['o'], d['h'], d['l'], d['c'], d['k']; n = len(c)
    if hk is not None and INTRA_ORDEM:   # 5m_gap: ordem pelo 5 min, preços pelo diário
        B = d['h1'][d['date'][e]]
        if em_ordem:   # todos menos o gap: vale o que veio primeiro, stop ou alvo
            for i in range(hk, len(B)):
                ho, hh, hl, hc = B[i]
                for p in ([ho] if i > hk else []) + bar_path(ho, hh, hl, hc, px if i == hk and o[e] < px else None):
                    if p <= st and l[e] <= st: return e, st, 'stop'
                    if tg is not None and p >= tg and h[e] >= tg: return e, tg, 'alvo'
        elif l[e] <= st:
            for i in range(hk, len(B)):
                ho, hh, hl, hc = B[i]
                if any(p <= st for p in ([ho] if i > hk else []) + bar_path(ho, hh, hl, hc, px if i == hk else None)):
                    return e, st, 'stop'
        if tg is not None and h[e] >= tg: return e, tg, 'alvo'
        return sim_after(d, e, st, tg, exit_kind, sells_by_bar)
    if hk is not None:   # dia da entrada barra a barra (intradiário)
        B = d['h1'][d['date'][e]]
        for i in range(hk, len(B)):
            ho, hh, hl, hc = B[i]
            if i > hk:
                if ho <= st: return e, ho, 'stop'
                if tg is not None and ho >= tg: return e, ho, 'alvo'
            for p in bar_path(ho, hh, hl, hc, px if i == hk else None):
                if p <= st: return e, st, 'stop'
                if tg is not None and p >= tg: return e, tg, 'alvo'
        return sim_after(d, e, st, tg, exit_kind, sells_by_bar)
    # resto do candle de entrada (convenção: alta O->L->H->C, baixa O->H->L->C)
    seq = ([l[e], h[e]] if c[e] >= o[e] else [h[e], l[e]]) if o[e] >= px else ([h[e]] if c[e] >= o[e] and not (GAP_PIOR and st == o[e]) else [h[e], l[e]])
    for p in seq:
        if p <= st: return e, st, 'stop'
        if tg is not None and p >= tg: return e, tg, 'alvo'
    if c[e] <= st: return e, st, 'stop'
    return sim_after(d, e, st, tg, exit_kind, sells_by_bar)

def sim_gap_fases(d, e, px, st0, tg, exit_kind, sells_by_bar):
    """gap com stop em duas fases: dia da entrada (fases: stop st0; fech: sai no fechamento se fechar abaixo da abertura),
    depois stop na mínima do candle do gap com a folga"""
    o, h, l, c = d['o'], d['h'], d['l'], d['c']
    if GAP_STOP in ('fases', 'meio'):
        for p in ([h[e]] if c[e] >= o[e] else [h[e], l[e]]):
            if p <= st0: return e, st0, 'stop'
            if tg is not None and p >= tg: return e, tg, 'alvo'
        if c[e] <= st0: return e, st0, 'stop'
    else:
        if tg is not None and h[e] >= tg: return e, tg, 'alvo'
        if c[e] < o[e]: return e, c[e], 'stop'
    return sim_after(d, e, fib_low(h, l, e), tg, exit_kind, sells_by_bar)

def stoch_rule(d, e, exit_kind):
    """saída pelo Slow Stoch: (série %K, função (j, armado) -> (sai?, armado)) ou None"""
    if not exit_kind.startswith('stoch'): return None
    name, _, per = exit_kind.partition('_')
    k = d['k8'] if per == '8' else d['k']; k0 = k[e - 1]
    if name == 'stoch': return lambda j, a: (k[j] > 80, a)
    if name in ('stoch85', 'stoch90'):
        lv = float(name[5:]); return lambda j, a: (k[j] >= lv, a)
    if not k0 >= 70: return lambda j, a: (k[j] >= 80, a)
    if name == 'stoch95': return lambda j, a: (k[j] >= 95, a)
    # stochcx: arma com %K >= 80 (na entrada ou depois) e sai no primeiro fechamento abaixo de 80
    return lambda j, a: (a and k[j] < 80, a or k[j] >= 80)

def sim_after(d, e, st, tg, exit_kind, sells_by_bar):
    o, h, l, c = d['o'], d['h'], d['l'], d['c']; n = len(c)
    rule = stoch_rule(d, e, 'stoch95_8' if exit_kind == 's95pivo' else exit_kind)
    kk = d['k8'] if exit_kind.endswith('_8') or exit_kind == 's95pivo' else d['k']
    armed = bool(kk[e - 1] >= 80 or kk[e] >= 80)
    trail = exit_kind == 'pivo'   # pivo: stop sobe para cada fundo de 123 confirmado depois da entrada
    for j in range(e + 1, n):
        if j - e > MAXBARS: return j - 1, c[j - 1], 'tempo'
        if exit_kind in ('pivo', 's95pivo') and j - 2 >= e and l[j - 2] < l[j - 3] and l[j - 2] < l[j - 1] and trail:
            st = max(st, fib_low(h, l, j - 2))
        down = st
        if exit_kind == 'sinal':
            act = [g for s, g in sells_by_bar.get(j, []) if s >= e]
            if act: down = max(down, max(act))
        if o[j] <= down: return j, c[j], 'stop' if down == st else 'sinal'   # pulou o stop: sai no fechamento
        if tg is not None and o[j] >= tg: return j, o[j], 'alvo'
        for p, kind in (((l[j], 'L'), (h[j], 'H')) if c[j] >= o[j] else ((h[j], 'H'), (l[j], 'L'))):
            if kind == 'L' and p <= down: return j, down, 'stop' if down == st else 'sinal'
            if kind == 'H' and tg is not None and p >= tg: return j, tg, 'alvo'
        if exit_kind in ('mm20', 'mme8') and c[j] < d['sma20' if exit_kind == 'mm20' else 'ema'][j]: return j, c[j], exit_kind
        if rule is not None:
            out, armed = rule(j, armed)
            if out and exit_kind == 's95pivo':
                if not trail:   # stoch 95 chegou: em vez de sair, passa a seguir os fundos (o último fundo já formado)
                    trail = True
                    for b in range(j - 1, e - 1, -1):
                        if l[b] < l[b - 1] and l[b] < l[b + 1]: st = max(st, fib_low(h, l, b)); break
            elif out: return j, c[j], 'stoch'
    return None

def stats(T, start, end):
    yrs = max((pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25, 0.25)
    if not T: return dict(trades=0, ret=0.0, ret_ano=0.0, acerto=np.nan, pf=np.nan, dd=0.0)
    df = pd.DataFrame(T)
    sh = shares(df.entry.values, df.stop_px.values)
    p = sh * (df.exit.values - df.entry.values); cum = np.cumsum(p)
    dd = (np.maximum.accumulate(np.r_[0, cum])[1:] - cum).max()
    w, ls = p[p > 0], p[p <= 0]
    return dict(trades=len(p), ret=100 * p.sum() / BANK, ret_ano=100 * p.sum() / BANK / yrs, acerto=100 * len(w) / len(p),
                pf=w.sum() / -ls.sum() if ls.sum() < 0 else np.nan, dd=100 * dd / BANK, **{f'n_{k}': int((df.trig == k).sum()) for k in KINDS})

def run(args):
    sym, since = args
    df = pd.read_csv(os.path.join(DATA_ROOT, sym, 'd.csv')); df.attrs['sym'] = sym; d = prep(df)
    buys = signals(d, 1)
    sells = {}
    for _, s, g, _, win in signals(d, -1):
        for j in win: sells.setdefault(j, []).append((s, g))
    start = max(since, d['date'][60]); end = d['date'][-1]
    rows, allT = [], []
    for test in KINDS + ['todos', 'todos_sem_gap']:
        kinds = KINDS if test == 'todos' else [k for k in KINDS if k != 'gap'] if test == 'todos_sem_gap' else [test]
        for ex in EXITS:
            T = backtest(d, buys, sells, kinds, ex, start)
            rows.append(dict(sym=sym, teste=test, saida=ex, inicio=start, fim=end, **stats(T, start, end)))
            allT += [dict(t, sym=sym, teste=test, saida=ex) for t in T]
    return rows, allT

if __name__ == '__main__':
    a = sys.argv[1:]; since = pd.Timestamp('1900-01-01').date()
    if a[:1] == ['--desde']: since = pd.Timestamp(a[1]).date(); a = a[2:]
    syms = [s.replace('.', '_') for s in a] or sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(f'{DATA_ROOT}/*/d.csv'))
    syms = [s for s in syms if s not in EXCLUDE]
    rows, trades = [], []
    with ProcessPoolExecutor() as ex:
        for r, t in ex.map(run, [(s, since) for s in syms]): rows += r; trades += t
    R = pd.DataFrame(rows); tag = f'{since}' if a else 'pool'
    R.to_csv(f'{RESULTS}/campanhas_{tag}.csv', index=False); pd.DataFrame(trades).to_csv(f'{RESULTS}/campanhas_trades_{tag}.csv', index=False)
    print(f'meses: {MONTHS} | ativos: {len(syms)} | desde {since} | {RESULTS}/campanhas_{tag}.csv')
