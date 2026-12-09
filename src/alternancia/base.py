"""Base do estudo de alternância A x B: entradas candidatas (P por MONTHS) e indicadores por dia (sem olhar o futuro).
A = SSI + Gap r110; B = 123 + Trap + Gap r120; saída stoch95_14. Estudo de 08/12/2026 (nenhuma regra adotada; ver README).
Precisa do LENS do VOO (python src/lens_estados.py VOO). Arquivos em results/alternancia/.
uso: MONTHS=D python src/alternancia/base.py   (depois MONTHS=R e MONTHS=ALL; o primeiro calcula os indicadores)
     python src/alternancia/search.py regras   |   python src/alternancia/search.py aleat   |   python src/alternancia/fase2.py"""
import os, sys, pickle, heapq, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import DATA_ROOT, RESULTS, MONTHS
import campanhas as C, carteira as K
from lens_estados import carrega

S = os.path.join(RESULTS, 'alternancia'); os.makedirs(S, exist_ok=True)
K.SIZING = {'r110': (110, 0.85 * 110, 1.15 * 110), 'r120': (120, 0.85 * 120, 1.15 * 120)}
C.EXITS = ['stoch95_14']; K.BANK = 10000
SYMS = K.SYMS.split()
KINDS = ('123', 'trap', 'ssi', 'gap')

def load_P(m):
    f = f'{S}/P_{m}.pkl'
    if os.path.exists(f): return pickle.load(open(f, 'rb'))
    assert m == MONTHS, 'rode com MONTHS=' + m
    since = pd.Timestamp('2011-11-11').date()
    P = [K.prep((x.replace('.', '_'), since)) for x in SYMS]
    P = [(x.replace('_', '.'), st, dt, out) for x, st, dt, out in P]
    PM = K.pool_map(P)
    pickle.dump((P, PM), open(f, 'wb')); return P, PM

def serie(sym):
    v = pd.read_csv(os.path.join(DATA_ROOT, sym.replace('.', '_'), 'd.csv')); idx = pd.to_datetime(v.t, unit='s').dt.date
    return pd.DataFrame({k: v[k].values for k in 'ohlc'}, index=idx)

def rank252(x):   # posição do valor de hoje entre os últimos 252 (0..1), só com o passado
    return x.rolling(252, min_periods=126).apply(lambda w: (w[:-1] < w[-1]).mean() if not np.isnan(w[-1]) else np.nan, raw=True)

def ind(df):
    c, h, l = df.c, df.h, df.l
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atrp = tr.ewm(alpha=1 / 14, adjust=False).mean() / c
    s50, s200 = c.rolling(50).mean(), c.rolling(200).mean()
    ll, hh = l.rolling(14).min(), h.rolling(14).max(); k14 = (100 * (c - ll) / (hh - ll)).rolling(3).mean()
    return dict(atrp=atrp, atrp_rk=rank252(atrp), dist50=c / s50 - 1, slope50=s50 / s50.shift(20) - 1,
                acima200=(c > s200).astype(float), ret20=c / c.shift(20) - 1, ret60=c / c.shift(60) - 1,
                dd52=c / c.rolling(252, min_periods=126).max() - 1, k14=k14,
                tend50=((c > s50) & (s50 > s50.shift(4))).astype(float))

def features():
    f = f'{S}/feat.pkl'
    if os.path.exists(f): return pickle.load(open(f, 'rb'))
    voo, qqq = serie('VOO'), serie('QQQ')
    iv, iq = ind(voo), ind(qqq)
    M = pd.DataFrame({f'm_{k}': v for k, v in iv.items()})
    LV = carrega('VOO'); M['m_lens'] = [LV.get(x, np.nan) for x in M.index]
    M['m_qqq_rs60'] = (iq['ret60'] - iv['ret60']).reindex(M.index)
    M['m_qqq_rs60_rk'] = rank252(M['m_qqq_rs60'])
    M['m_ret60_rk'] = rank252(M['m_ret60'])
    St, E = {}, {}
    for s in SYMS:
        df = serie(s); i = ind(df)
        i['rs60'] = (i['ret60'] - iv['ret60'].reindex(df.index))
        L = carrega(s.replace('.', '_')); i['lens'] = pd.Series([L.get(x, np.nan) for x in df.index], df.index)
        St[s] = pd.DataFrame(i)
    # amplitude do pool (38 ações)
    cl = pd.DataFrame({s: serie(s).c for s in SYMS}); s50 = cl.rolling(50).mean()
    M['b_acima50'] = ((cl > s50).sum(1) / cl.notna().sum(1)).reindex(M.index)
    le = pd.DataFrame({s: St[s]['lens'] for s in SYMS})
    M['b_lens_alta'] = (le.isin([1, 2]).sum(1) / le.notna().sum(1).clip(lower=1)).reindex(M.index)
    M['b_ret60'] = (cl / cl.shift(60) - 1).median(1).reindex(M.index)
    for k in ('b_acima50', 'b_lens_alta', 'b_ret60'): M[k + '_rk'] = rank252(M[k])
    pickle.dump((M, St), open(f, 'wb')); return M, St

def eventos(P, PM, M, St):
    """uma linha por entrada candidata (gatilhos de A e B), em ordem da carteira, com os indicadores do fechamento anterior"""
    rows = []
    for a, (sym, start, dates, out) in enumerate(P):
        L = sorted((x + (k,) for k in KINDS for x in out[(k, 'stoch95_14')]), key=lambda x: x[:5])
        for (e, px, ik, s, st, xb, xp, qd, kind) in L:
            prev = dates[e - 1]
            rows.append(dict(day=dates[e], a=a, sym=sym, e=e, px=px, st=st, xb=xb, xp=xp, xday=None if xb is None else dates[xb],
                             q110=qd['r110'], q120=qd['r120'], kind=kind, prev=prev, pool=sym in PM.get(prev, ())))
    ev = pd.DataFrame(rows).sort_values(['day', 'a'], kind='stable').reset_index(drop=True)
    mi = M.reindex(pd.Index(ev.prev)).reset_index(drop=True)
    si = pd.concat([St[s].reindex(pd.Index(g.prev)).set_axis(g.index) for s, g in ev.groupby('sym')]).sort_index()
    si.columns = ['s_' + c for c in si.columns]
    ev = pd.concat([ev, mi, si], axis=1)
    ev['pnl100'] = 100 * (ev.xp - ev.px) / (ev.px - ev.st)   # P&L com risco fixo de 100 USD (sem arredondar ações)
    return ev

def sim(ev, useA, ret_trades=False):
    """carteira 10k com redução: useA (array bool por evento) escolhe o setup que vale naquela entrada"""
    day, a, e, px, xb, xp, q110, q120 = (ev[c].values for c in ('day', 'a', 'e', 'px', 'xb', 'xp', 'q110', 'q120'))
    kind, pool, xday = ev.kind.values, ev.pool.values, ev.xday.values
    okA = np.isin(kind, ['ssi', 'gap']); okB = np.isin(kind, ['123', 'trap', 'gap'])
    cash, opn, free, blocked, T = 10000.0, [], {}, set(), []
    for i in range(len(ev)):
        ai = a[i]
        if ai in blocked or e[i] <= free.get(ai, -1) or not pool[i]: continue
        uA = useA[i]
        if not (okA[i] if uA else okB[i]): continue
        while opn and opn[0][0] < day[i]:
            _, v, pl = heapq.heappop(opn); cash += v + pl
        q = q110[i] if uA else q120[i]; mx = int(cash // px[i])
        if mx < 1: continue
        q = min(q, mx)
        if xb[i] is None or xb[i] != xb[i]: blocked.add(ai); cash -= q * px[i]; continue
        xbi = int(xb[i]); pl = q * (xp[i] - px[i]); free[ai] = xbi; cash -= q * px[i]
        heapq.heappush(opn, (xday[i], q * px[i], pl))
        T.append((xday[i], pl, kind[i], uA, day[i]))
    if ret_trades: return T
    T.sort(key=lambda t: t[0]); p = np.array([t[1] for t in T]); c = np.cumsum(p)
    dd = float((np.maximum.accumulate(np.r_[0, c])[1:] - c).max())
    w, l = p[p > 0].sum(), -p[p <= 0].sum()
    yr = np.array([t[0].year for t in T])
    out = dict(ret=p.sum() / 100, dd=dd / 100, pf=w / l if l else np.nan, n=len(p), pctA=100 * np.mean([t[3] for t in T]))
    for y in range(2012, 2027):
        q = p[yr == y]; cq = np.cumsum(q)
        out[f'r{y}'] = q.sum() / 100; out[f'dd{y}'] = float((np.maximum.accumulate(np.r_[0, cq])[1:] - cq).max()) / 100 if len(q) else 0.0
    return out

if __name__ == '__main__':
    P, PM = load_P(MONTHS); M, St = features()
    ev = eventos(P, PM, M, St); ev.to_pickle(f'{S}/ev_{MONTHS}.pkl')
    n = len(ev)
    print(MONTHS, 'eventos', n, '| A fixo', {k: round(v) for k, v in sim(ev, np.ones(n, bool)).items() if k in ('ret', 'dd')},
          '| B fixo', {k: round(v) for k, v in sim(ev, np.zeros(n, bool)).items() if k in ('ret', 'dd')})
