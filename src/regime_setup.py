"""Troca de setup por regime de mercado observável no fechamento anterior à entrada.
A = SSI + Gap r110 stoch95_14; B = 123 + Trap + Gap r120 stoch95_14. Carteira 10k com redução, pool de 5.
Teste de 08/12/2026 (não adotado). Precisa do LENS do VOO: python src/lens_estados.py VOO.
uso: MONTHS=D python src/regime_setup.py"""
import os, sys, heapq, pickle, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import DATA_ROOT, RESULTS, MONTHS
import campanhas as C, carteira as K, pool as PL
from lens_estados import carrega

A_K, B_K = {'ssi', 'gap'}, {'123', 'trap', 'gap'}
K.SIZING = {'r110': (110, 0.85 * 110, 1.15 * 110), 'r120': (120, 0.85 * 120, 1.15 * 120)}
C.EXITS = ['stoch95_14']; K.BANK = 10000
since = pd.Timestamp('2011-11-11').date()
P = [K.prep((x.replace('.', '_'), since)) for x in K.SYMS.split()]
P = [(x.replace('_', '.'), st, dt, out) for x, st, dt, out in P]
PM = K.pool_map(P)

# ---- regimes (valor no fechamento de cada dia; a entrada do dia t usa o de t-1)
v = pd.read_csv(os.path.join(DATA_ROOT, 'VOO', 'd.csv')); idx = pd.to_datetime(v.t, unit='s').dt.date
c = pd.Series(v.c.values, idx); h = pd.Series(v.h.values, idx); l = pd.Series(v.l.values, idx)
sma = c.rolling(50).mean()
tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
atrp = tr.ewm(alpha=1 / 14, adjust=False).mean() / c
LV = carrega('VOO'); lv = pd.Series([LV.get(x, np.nan) for x in idx], idx)
E = pd.DataFrame({s: pd.Series(carrega(s.replace('.', '_'))) for s in K.SYMS.split()})
E.index = pd.to_datetime(E.index).date
amp = E.isin([1, 2]).sum(1) / E.notna().sum(1).clip(lower=1)
amp = amp.reindex(idx).ffill()
med = lambda x: x.rolling(252, min_periods=126).median()
REG = {
    'LENS do VOO em ALTA': (lv == 1),
    'LENS do VOO em alta (forte ou suave)': lv.isin([1, 2]),
    'VOO acima da MM50 subindo': (c > sma) & (sma > sma.shift(4)),
    'amplitude: % do pool em alta > mediana 1 ano': amp > med(amp),
    'volatilidade do VOO (ATR%) > mediana 1 ano': atrp > med(atrp),
}
REG = {k: dict(zip(idx, s.fillna(False).astype(bool).values)) for k, s in REG.items()}

def roda(alto_usa_A, reg):
    """reg: {data: bool} ou None (fixo); alto_usa_A: com regime verdadeiro usa A (senão B). Fixo: alto_usa_A = usa A sempre"""
    ev = []
    for a, (sym, start, dates, out) in enumerate(P):
        L = sorted((x + (k,) for k in ('123', 'trap', 'ssi', 'gap') for x in out[(k, 'stoch95_14')]), key=lambda x: x[:5])
        ev += [(dates[x[0]], a, x) for x in L]
    ev.sort(key=lambda z: (z[0], z[1]))
    cash, opn, free, blocked, T = 10000.0, [], {}, set(), []
    red = skip = openend = fora = 0; uso = {'A': 0, 'B': 0}
    for day, a, (e, px, ik, s, st, xb, xp, qd, kind) in ev:
        if a in blocked or e <= free.get(a, -1): continue
        prev = P[a][2][e - 1]
        if P[a][0] not in PM.get(prev, ()): fora += 1; continue
        usaA = alto_usa_A if reg is None else (reg.get(prev, False) == alto_usa_A)
        if kind not in (A_K if usaA else B_K): continue
        while opn and opn[0][0] < day:
            _, vv, pl = heapq.heappop(opn); cash += vv + pl
        q = qd['r110' if usaA else 'r120']; mx = int(cash // px)
        if mx < 1: skip += 1; continue
        r = q > mx; q = min(q, mx); red += r
        dates = P[a][2]
        if xb is None: blocked.add(a); openend += 1; cash -= q * px; continue
        pl = q * (xp - px); free[a] = xb; cash -= q * px; uso['A' if usaA else 'B'] += 1
        heapq.heappush(opn, (dates[xb], q * px, pl))
        T.append((P[a][0], kind, day, dates[xb], px, st, xp, q, pl, q * px, int(r)))
    days = np.array(sorted({x for _, st_, dts, _ in P for x in dts if x >= st_}))
    R = K.resumo(T, dict(reduzidos=red, perdidos=skip), days, 2012, 2026)
    return R, uso

rows = []
for nome, alto, reg in [('fixo A: SSI + Gap r110', True, None), ('fixo B: 123 + Trap + Gap r120', False, None)] + \
        [(f'{k} -> {x}', x == 'A', REG[k]) for k in REG for x in ('A', 'B')]:
    R, uso = roda(alto, reg)
    rows.append(dict(regra=nome, ret=R['ret'], dd=R['dd'], pf=R['pf'], trades=R['trades'], **{f'pct_A': 100 * uso['A'] / max(1, uso['A'] + uso['B'])},
                     **{f'r{y}': R.get(f'ret_{y}', 0) for y in range(2012, 2027)}, **{f'dd{y}': R.get(f'dd_{y}', 0) for y in range(2012, 2027)}))
    print(nome, round(R['ret']), round(R['dd']), flush=True)
df = pd.DataFrame(rows)
df.to_csv(os.path.join(RESULTS, f'campanhas_regime_setup_{MONTHS}.csv'), index=False)
print('benchmark (pool comprado e segurado):', PL.benchmark())
