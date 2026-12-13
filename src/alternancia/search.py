import os, sys, numpy as np, pandas as pd, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from base import sim, features, S
EV = {m: pd.read_pickle(f'{S}/ev_{m}.pkl') for m in ('D', 'R', 'ALL')}
M, St = features()

def conds():
    c = {}
    c['VOO LENS = alta'] = lambda e: e.m_lens == 1
    c['VOO LENS = baixa'] = lambda e: e.m_lens == -1
    c['VOO LENS = lateral'] = lambda e: e.m_lens == 0
    c['VOO > MM50 subindo'] = lambda e: e.m_tend50 == 1
    c['VOO > MM200'] = lambda e: e.m_acima200 == 1
    for f, nm in [('m_atrp_rk', 'vol. VOO'), ('m_ret60_rk', 'ret. 60d VOO'), ('m_qqq_rs60_rk', 'QQQ-VOO 60d'),
                  ('b_acima50_rk', '% pool > MM50'), ('b_lens_alta_rk', '% pool LENS alta'), ('b_ret60_rk', 'ret. 60d pool')]:
        for t in (.33, .5, .67): c[f'{nm} (posição 1 ano) > {t:.2f}'] = (lambda f, t: lambda e: e[f] > t)(f, t)
    for t in (20, 50, 80): c[f'Stoch 14 VOO > {t}'] = (lambda t: lambda e: e.m_k14 > t)(t)
    for t in (-.03, -.07, -.10): c[f'VOO a menos de {-t:.0%} do topo 52s'] = (lambda t: lambda e: e.m_dd52 > t)(t)
    for t in (0, .03): c[f'ret. 20d VOO > {t:.0%}'] = (lambda t: lambda e: e.m_ret20 > t)(t)
    for t in (0, .03): c[f'VOO > MM50 + {t:.0%}'] = (lambda t: lambda e: e.m_dist50 > t)(t)
    for t in (0, .02): c[f'MM50 VOO subiu > {t:.0%} em 20d'] = (lambda t: lambda e: e.m_slope50 > t)(t)
    # da própria ação (decide por entrada)
    for t in (30, 50, 70): c[f'ação: Stoch 14 > {t}'] = (lambda t: lambda e: e.s_k14 > t)(t)
    for t in (.02, .05, .08): c[f'ação: > MM50 + {t:.0%}'] = (lambda t: lambda e: e.s_dist50 > t)(t)
    for t in (.33, .5, .67): c[f'ação: vol. (posição 1 ano) > {t:.2f}'] = (lambda t: lambda e: e.s_atrp_rk > t)(t)
    for t in (-.05, -.10, -.20): c[f'ação: a menos de {-t:.0%} do topo 52s'] = (lambda t: lambda e: e.s_dd52 > t)(t)
    for t in (.02, .05): c[f'ação: MM50 subiu > {t:.0%} em 20d'] = (lambda t: lambda e: e.s_slope50 > t)(t)
    c['ação: LENS = alta'] = lambda e: e.s_lens == 1
    for t in (0, .05): c[f'ação: ret. 20d > {t:.0%}'] = (lambda t: lambda e: e.s_ret20 > t)(t)
    c['ação: ret. 60d > VOO'] = lambda e: e.s_rs60 > 0
    return c

def roda(cs):
    rows = []
    for nome, f in cs.items():
        for lado in ('A', 'B'):
            r = {'regra': f'{nome} -> {lado}'}
            for m, ev in EV.items():
                x = f(ev).fillna(False).values.astype(bool)
                o = sim(ev, x if lado == 'A' else ~x)
                r |= {f'ret_{m}': o['ret'], f'dd_{m}': o['dd'], f'pf_{m}': o['pf'], f'pctA_{m}': o['pctA']} | ({f'{k}_{m}': o[k] for k in o if k[:1] in 'rd' and k[1:3] == '20' or k[:3] == 'dd2'} if m == 'ALL' else {})
            rows.append(r)
    return pd.DataFrame(rows)

def aleatorio(n=300, spell=40, seed=1):
    dts = np.array(sorted(M.index)); rng = np.random.default_rng(seed); rows = []
    for i in range(n):
        sw = rng.random(len(dts)) < 1 / spell; reg = (np.cumsum(sw) + rng.integers(2)) % 2 == 1
        R = dict(zip(dts, reg)); r = {'regra': f'aleatório {i}'}
        for m, ev in EV.items():
            o = sim(ev, np.array([R.get(p, False) for p in ev.prev]))
            r |= {f'ret_{m}': o['ret'], f'dd_{m}': o['dd'], f'pctA_{m}': o['pctA']}
        rows.append(r)
    return pd.DataFrame(rows)

if __name__ == '__main__':
    if sys.argv[1] == 'regras':
        cs = conds(); df = roda(cs); df.to_pickle(f'{S}/regras1.pkl'); print(len(df), 'regras')
    else:
        df = aleatorio(); df.to_pickle(f'{S}/aleat.pkl'); print(len(df), 'aleatórias')
