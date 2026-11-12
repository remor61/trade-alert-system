"""Benchmark dos testes: quanto cada ação rendeu (comprada e mantida) só nos meses em que o backtest rodou.
Retorno de cada mês = fechamento do último pregão do mês / fechamento do último pregão do mês anterior - 1; no primeiro mês,
a base é o último fechamento antes do início do teste (ou o primeiro fechamento, se a ação começa depois). Só entram os meses
de MONTHS (padrão D; ver split.py) a partir do início do teste.
  - soma: soma simples dos retornos mensais (comparável ao retorno da estratégia, que não tem juros compostos);
  - composto: produto dos (1 + retorno) - 1, como se o dinheiro ficasse na ação só nesses meses.
"Todas as ações" = carteira igual entre as ações com dado no mês (média dos retornos do mês), somada e composta.
uso: python src/benchmark.py [--desde AAAA-MM-DD] [TICKER ...]"""
import os, sys, numpy as np, pandas as pd
from config import DATA_ROOT, MONTHS
from split import is_dev

SYMS = 'AAPL APP AVGO BRK.B GE IBKR ISRG LLY MA MNST MSFT NFLX NTRA NVDA WMT'

def mensal(sym, since):
    """retornos mensais da ação desde since: Series indexada por mês (Timestamp do 1º dia do mês)"""
    df = pd.read_csv(os.path.join(DATA_ROOT, sym.replace('.', '_'), 'd.csv'))
    c = pd.Series(df.c.values.astype(float), index=pd.to_datetime(df.t, unit='s').dt.normalize())
    since = pd.Timestamp(since)
    antes, depois = c[c.index < since], c[c.index >= since]
    if depois.empty: return pd.Series(dtype=float)
    base = antes.iloc[-1] if len(antes) else depois.iloc[0]
    m = depois.groupby(depois.index.to_period('M')).last()
    r = m / m.shift(1).fillna(base) - 1
    r.index = r.index.to_timestamp()
    r.attrs['inicio'] = depois.index[0].date()   # primeiro pregão usado
    return r

def meses_teste(idx):
    """máscara dos meses que o teste usa (MONTHS)"""
    if MONTHS == 'ALL': return np.ones(len(idx), bool)
    dev = is_dev(idx)
    return ~dev if MONTHS == 'R' else dev

def tabela(syms, since):
    """uma linha por ação e uma de todas: meses, soma %, composto %, comprar e manter no período inteiro %"""
    R, rows = {}, []
    for s in syms:
        r = mensal(s, since); R[s] = r
        k = r[meses_teste(r.index)]
        rows.append(dict(ativo=s, inicio=str(r.attrs.get('inicio', '')), meses=len(k),
                         soma=k.sum(), composto=(1 + k).prod() - 1, periodo_todo=(1 + r).prod() - 1))
    M = pd.DataFrame(R)
    eq = M.mean(axis=1, skipna=True); k = eq[meses_teste(eq.index)]
    rows.append(dict(ativo='Todas (peso igual)', inicio=str(min(R[s].attrs['inicio'] for s in R if len(R[s]))), meses=len(k),
                     soma=k.sum(), composto=(1 + k).prod() - 1, periodo_todo=(1 + eq).prod() - 1))
    return pd.DataFrame(rows), M

if __name__ == '__main__':
    a = sys.argv[1:]; since = '2020-01-01'
    if a[:1] == ['--desde']: since = a[1]; a = a[2:]
    T, _ = tabela(a or SYMS.split(), since)
    for c in ('soma', 'composto', 'periodo_todo'): T[c] = (100 * T[c]).round(1)
    print(f'meses: {MONTHS} | desde {since}'); print(T.to_string(index=False))
