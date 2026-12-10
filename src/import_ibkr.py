"""Baixa barras de 5 min (só pregão regular, negócios) da Interactive Brokers pela API do TWS / IB Gateway, só leitura.
Exceção à regra "dados só do TradingView", pedida pelo usuário em 09/12/2026: o 5 min serve só para saber o caminho do
preço no dia da entrada; o OHLC do diário continua o do TradingView (data/<TICKER>/d.csv).
Grava data/<TICKER>/m5_ibkr.csv (t em segundos UTC, o, h, l, c, v), mês a mês, e retoma de onde parou.
Precisa do TWS ou do IB Gateway aberto e logado, com a API ligada (Configure > API > Settings: Enable ActiveX and Socket
Clients; marque Read-Only API) e da biblioteca ib_async (pip install ib_async).
uso: python src/import_ibkr.py [--porta 4001] [--desde 2011-10] [--teste] [TICKER ...]   (padrão: as 38 ações do pool)
     --teste: só baixa 1 mês de AAPL em 3 épocas e mostra até onde vai o histórico"""
import os, sys, time, argparse, datetime as dt, pandas as pd
from config import DATA_ROOT

ap = argparse.ArgumentParser()
ap.add_argument('--porta', type=int, default=int(os.environ.get('IB_PORT', 4001)))
ap.add_argument('--desde', default='2011-10')
ap.add_argument('--teste', action='store_true')
ap.add_argument('syms', nargs='*')
a = ap.parse_args()

from ib_async import IB, Stock, util
ib = IB(); ib.connect('127.0.0.1', a.porta, clientId=17, readonly=True, timeout=20)
ib.reqMarketDataType(1)

def contrato(sym):
    c = Stock(sym.replace('.', ' ').replace('_', ' '), 'SMART', 'USD')
    q = ib.qualifyContracts(c)
    if not q: raise RuntimeError(f'contrato não encontrado: {sym}')
    return q[0]

def mes(c, fim):
    """barras de 5 min do mês que termina em fim (datetime UTC)"""
    for tent in range(3):
        b = ib.reqHistoricalData(c, endDateTime=fim, durationStr='5 W', barSizeSetting='5 mins',
                                 whatToShow='TRADES', useRTH=True, formatDate=2, timeout=120)
        if b is not None: break
        time.sleep(10)
    if not b: return pd.DataFrame(columns=['t', 'o', 'h', 'l', 'c', 'v'])
    d = pd.DataFrame([dict(date=x.date, open=x.open, high=x.high, low=x.low, close=x.close, volume=x.volume) for x in b])
    return pd.DataFrame({'t': [int(pd.Timestamp(x).timestamp()) for x in d.date], 'o': d.open, 'h': d.high,
                         'l': d.low, 'c': d.close, 'v': d.volume})

def fins(desde):
    m = pd.Period(desde, 'M'); hoje = pd.Period(dt.date.today(), 'M')
    while m <= hoje:
        e = (m + 1).start_time
        yield m, min(e, pd.Timestamp.now()).tz_localize('UTC').to_pydatetime()
        m += 1

if a.teste:
    c = contrato('AAPL')
    for m in ('2012-03', '2016-03', '2024-03'):
        d = mes(c, (pd.Period(m, 'M') + 1).start_time.tz_localize('UTC').to_pydatetime())
        print(m, len(d), 'barras', '' if d.empty else f'{pd.to_datetime(d.t.iloc[0], unit="s")} → {pd.to_datetime(d.t.iloc[-1], unit="s")}')
    ib.disconnect(); sys.exit()

if not a.syms:
    os.environ.setdefault('POOL_N', '5'); import pool; a.syms = pool.SYMS.split()
for sym in a.syms:
    out = os.path.join(DATA_ROOT, sym.replace('.', '_'), 'm5_ibkr.csv')
    old = pd.read_csv(out) if os.path.exists(out) else pd.DataFrame(columns=['t', 'o', 'h', 'l', 'c', 'v'])
    feitos = set(pd.to_datetime(old.t, unit='s').dt.to_period('M').astype(str)) if len(old) else set()
    c = contrato(sym); partes = [old]; t0 = time.time()
    dtv = os.path.join(DATA_ROOT, sym.replace('.', '_'), 'd.csv')   # começa no 1º pregão do diário do TV: antes da estreia
    ini = pd.Period(a.desde, 'M')                                    # a IBKR não responde (cada mês vazio custa ~6 min de timeout)
    if os.path.exists(dtv): ini = max(ini, pd.Period(pd.to_datetime(pd.read_csv(dtv, nrows=1).t.iloc[0], unit='s'), 'M'))
    for m, fim in fins(str(ini)):
        if str(m) in feitos and m < pd.Period(dt.date.today(), 'M') - 1: continue
        partes.append(mes(c, fim))
        d = pd.concat(partes).drop_duplicates('t', keep='last').sort_values('t')
        d.to_csv(out + '.tmp', index=False); os.replace(out + '.tmp', out)   # grava a cada mês (atômico): dá para interromper e retomar
    d = pd.concat(partes).drop_duplicates('t', keep='last').sort_values('t')
    print(f'{sym:6s} {len(d):7d} barras  {pd.to_datetime(d.t.iloc[0], unit="s").date()} → {pd.to_datetime(d.t.iloc[-1], unit="s").date()}  ({time.time() - t0:.0f} s)', flush=True)
ib.disconnect()
