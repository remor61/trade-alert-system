"""Teste do robô (src/robo.py) contra o backtest da carteira, com o 5 min da IBKR. Com --como-backtest (venda no fechamento quando abre
abaixo do nível, compras na ordem do pool) os trades têm que ser iguais um a um; sem ele, mostra o efeito das duas diferenças.
Precisa de DATA_ROOT e RESULTS do repositório de dados e INTRA_REAL com os m5_ibkr.csv. Não serve para escolher regras.
uso: python src/testa_robo.py AAAA-MM-DD AAAA-MM-DD [--como-backtest]"""
import os, sys, json, tempfile
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
d0, d1, igual = sys.argv[1], sys.argv[2], '--como-backtest' in sys.argv
sys.argv = [sys.argv[0], '--meses', 'ALL']
import pandas as pd
import replay_alerta as RP, robo as R
R.DIR = tempfile.mkdtemp(prefix='testa_robo_'); R.grava_estado(dict(inicio=d0))
fim = pd.Timestamp(d1).date(); falta = R.roda(fim, 'm5_ibkr.csv', igual, False); assert not falta, falta
T = pd.read_csv(R.arq('trades.csv')); av = pd.read_csv(R.arq('avisos.csv')) if os.path.exists(R.arq('avisos.csv')) else []
os.environ['INTRA_ROOT'] = os.environ['INTRA_REAL']
B, _ = RP.backtest(pd.Timestamp(d0).date()); B = B[B.xdate.map(lambda x: pd.Timestamp(x).date()) <= fim]
k = lambda s, d, q, x, p: [f'{a} {b} {int(c)} {e} {float(f):.2f}' for a, b, c, e, f in zip(s, d, q, x, p)]
a, b = set(k(T.sym, T.data, T.qtd, T.data_saida, T.saida)), set(k(B.sym, B.edate, B.qtd, B.xdate, B.saida))
print(json.dumps(dict(de=d0, igual=igual, robo=round(T.pnl.sum(), 2), n=len(T), backtest=round(float(B.pnl.sum()), 2), nb=len(B), iguais=len(a & b),
                      so_robo=sorted(a - b), so_bt=sorted(b - a), avisos=len(av)), ensure_ascii=False))
