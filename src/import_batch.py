"""Junta ao d.csv / w.csv de cada ação o candle diário vindo de mcp-tv-get-symbol-data-batch (colunas open, high, low,
close, volume), lido dos logs do Claude Code como em import_tv.py (os preços nunca passam pela mão de ninguém).
Uma chamada de lote traz as 34 ações; a cota do conector TradingView no plano atual é ~50 chamadas por dia, então o
scan ao vivo (src/alerta.py) usa o lote + 1 get-ohlcv de referência (NASDAQ:AAPL, count 5), importado antes com
import_tv.py: a data do candle do lote é o último pregão do AAPL até o horário da resposta (pré-abertura = pregão
anterior; durante o pregão = candle em formação, que a resposta seguinte sobrescreve).
uso: python src/import_batch.py [--desde AAAA-MM-DD]   (só respostas a partir dessa data; padrão: hoje)"""
import json, glob, os, sys, datetime as dt
from zoneinfo import ZoneInfo
import pandas as pd
from config import DATA_ROOT

NY = ZoneInfo('America/New_York')
dec = json.JSONDecoder(); achados = []   # (stamp, sym, o, h, l, c, v)
CHAVES = ('open', 'high', 'low', 'close')

def nome(r):
    for k in ('symbol', 'ticker', 's', 'full_name', 'name'):
        v = r.get(k)
        if isinstance(v, str) and ':' in v: return v
    return None

def coleta(x, stamp):
    if isinstance(x, dict):
        if all(isinstance(x.get(k), (int, float)) for k in CHAVES) and nome(x):
            achados.append((stamp, nome(x), *(float(x[k]) for k in CHAVES), float(x.get('volume') or 0)))
        else:
            for k, v in x.items():   # formato do lote: {"data": {"NASDAQ:AAPL": {"open": ..., ...}, ...}}
                if isinstance(v, dict) and ':' in k and 'symbol' not in v: v = {**v, 'symbol': k}
                coleta(v, stamp)
    elif isinstance(x, list): [coleta(v, stamp) for v in x]
    elif isinstance(x, str) and '"high"' in x and '"open"' in x:
        i = x.find('{')
        while i >= 0:
            try: j, end = dec.raw_decode(x[i:])
            except Exception: i = x.find('{', i + 1); continue
            coleta(j, stamp); i = x.find('{', i + end)

a = sys.argv[1:]
desde = pd.Timestamp(a[a.index('--desde') + 1] if '--desde' in a else dt.date.today()).tz_localize('UTC').timestamp()
home = os.path.expanduser('~/.claude/projects')
for p in glob.glob(f'{home}/**/*.jsonl', recursive=True):
    if os.path.getmtime(p) < desde: continue
    for line in open(p, errors='ignore'):
        if '"high"' not in line or 'bars' in line: continue
        try: d = json.loads(line)
        except Exception: continue
        st = pd.Timestamp(d.get('timestamp', '1970-01-01')).timestamp()
        if st >= desde: coleta(d, st)
for p in glob.glob(f'{home}/**/tool-results/*.txt', recursive=True):
    if os.path.getmtime(p) >= desde and 'bars' not in open(p, errors='ignore').read(200):
        coleta(open(p, errors='ignore').read(), os.path.getmtime(p))

ref = pd.read_csv(os.path.join(DATA_ROOT, 'AAPL', 'd.csv'))
ref['d'] = pd.to_datetime(ref.t, unit='s').dt.date
ult = {}
for stamp, sym, o, h, l, c, v in sorted(achados):
    agora = dt.datetime.fromtimestamp(stamp, NY)
    hoje = agora.date() if agora.time() >= dt.time(9, 30) else agora.date() - dt.timedelta(days=1)
    dias = ref[ref.d <= hoje]
    if not len(dias): continue
    r = dias.iloc[-1]
    ult[sym] = (int(r.t), o, h, l, c, v, agora)   # respostas mais novas sobrescrevem
for sym, (t, o, h, l, c, v, agora) in sorted(ult.items()):
    tick = sym.split(':')[-1].replace('.', '_'); f = os.path.join(DATA_ROOT, tick, 'd.csv')
    if not os.path.exists(f): print(f'{sym}: sem d.csv, ignorado'); continue
    df = pd.read_csv(f)
    df = pd.concat([df[df.t != t], pd.DataFrame([[t, o, h, l, c, v]], columns=['t', 'o', 'h', 'l', 'c', 'v'])]).sort_values('t').reset_index(drop=True)
    df.to_csv(f, index=False)
    ny = pd.to_datetime(df.t, unit='s').dt.tz_localize('UTC').dt.tz_convert('America/New_York')
    wk = (ny - pd.to_timedelta(ny.dt.day_of_week, unit='D')).dt.date   # igual a import_tv.py
    w = df.groupby(wk).agg(t=('t', 'first'), o=('o', 'first'), h=('h', 'max'), l=('l', 'min'), c=('c', 'last'), v=('v', 'sum'))
    w.reset_index(drop=True).to_csv(os.path.join(DATA_ROOT, tick, 'w.csv'), index=False)
    print(f'{sym:14} {pd.Timestamp(t, unit="s").date()}  o {o} h {h} l {l} c {c}  (resposta de {agora:%d/%m %H:%M} NY)')
print(f'{len(ult)} ações atualizadas pelo lote')
