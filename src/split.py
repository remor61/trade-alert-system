"""Divisão fixa de meses: metade de cada ano sorteada para DESENVOLVIMENTO (ajustar filtros), a outra metade RESERVADA (validação final).
Classificar cada trade pelo mês da ENTRADA. Seed 20261102, 1960–2040, sorteio próprio de cada ano.
Padrão (desde 11/11/2026): blocos de 3 meses seguidos (trimestres jan–mar, abr–jun, jul–set, out–dez); em cada ano,
2 dos 4 trimestres são D e 2 são R. SPLIT_MODO=mes: o sorteio antigo, mês a mês (6 meses D por ano)."""
import os, numpy as np, pandas as pd
SEED = 20261102
def make():
    out = {}
    for y in range(1960, 2041):
        rng = np.random.default_rng([SEED, y])  # sorteio próprio de cada ano: estender o período não muda os anos já sorteados
        m = sorted(rng.choice(np.arange(1, 13), 6, replace=False).tolist())
        out[y] = ''.join('D' if i in m else 'R' for i in range(1, 13))
    return out
def make_bloco3():
    out = {}
    for y in range(1960, 2041):
        rng = np.random.default_rng([SEED, y, 3])   # sorteio próprio de cada ano, separado do mês a mês
        q = rng.choice(4, 2, replace=False)
        out[y] = ''.join('D' if (i // 3) in q else 'R' for i in range(12))
    return out
MODO = os.environ.get('SPLIT_MODO', 'bloco3')
SPLIT = make() if MODO == 'mes' else make_bloco3()
def is_dev(dates):
    d = pd.to_datetime(pd.Series(dates))
    return np.array([SPLIT[y][m - 1] == 'D' for y, m in zip(d.dt.year, d.dt.month)])
if __name__ == '__main__':
    for y, s in SPLIT.items(): print(y, s)
