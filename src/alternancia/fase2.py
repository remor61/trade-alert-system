import os, sys, itertools, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from base import sim, features, S
from search import conds, EV, M
R1 = pd.read_pickle(f'{S}/regras1.pkl'); cs = conds()
# (a) pares: as 12 melhores condições em D (pelo melhor dos dois lados), AND e OR
best = R1.assign(c=R1.regra.str.rsplit(' -> ', n=1).str[0]).groupby('c').ret_D.max().nlargest(12).index.tolist()
rows = []
for c1, c2 in itertools.combinations(best, 2):
    for op in ('E', 'OU'):
        for lado in ('A', 'B'):
            r = {'regra': f'({c1}) {op} ({c2}) -> {lado}'}
            for m, ev in EV.items():
                x1 = cs[c1](ev).fillna(False).values.astype(bool); x2 = cs[c2](ev).fillna(False).values.astype(bool)
                x = (x1 & x2) if op == 'E' else (x1 | x2)
                o = sim(ev, x if lado == 'A' else ~x); r |= {f'ret_{m}': o['ret'], f'dd_{m}': o['dd']}
            rows.append(r)
P2 = pd.DataFrame(rows); P2.to_pickle(f'{S}/regras_pares.pkl')
# (b) persistência: condições de mercado só trocam depois de N pregões seguidos no novo estado
mk = [c for c in cs if not c.startswith('ação')]
rows = []
dts = pd.Index(sorted(M.index))
Mx = M.reindex(dts)
for c in mk:
    raw = cs[c](Mx).fillna(False).values.astype(bool)
    for N in (5, 10, 20):
        st = np.zeros(len(raw), bool); cur = raw[0]; run = 0
        for i, v in enumerate(raw):
            run = run + 1 if v != cur else 0
            if run >= N: cur = v; run = 0
            st[i] = cur
        reg = dict(zip(dts, st))
        for lado in ('A', 'B'):
            r = {'regra': f'{c} [troca após {N} pregões] -> {lado}'}
            for m, ev in EV.items():
                x = np.array([reg.get(p, False) for p in ev.prev])
                o = sim(ev, x if lado == 'A' else ~x); r |= {f'ret_{m}': o['ret'], f'dd_{m}': o['dd']}
            rows.append(r)
P3 = pd.DataFrame(rows); P3.to_pickle(f'{S}/regras_persist.pkl')
print(len(P2), 'pares', len(P3), 'persistência')
