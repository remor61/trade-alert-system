"""Monta data/<TICKER>/d.csv e w.csv (e h1.csv / m15.csv, se houver respostas de 1h / 15m) a partir de respostas do TradingView (ferramenta mcp-tv-get-ohlcv, format: columns).
Aceita arquivos .json/.txt salvos com essas respostas e, com --claude-logs, varre os logs de sessão do Claude Code
(~/.claude/projects/**/*.jsonl e tool-results/*.txt). Respostas mais novas sobrescrevem as antigas (candle em formação).
O arquivo atual de cada ativo é mantido e só recebe os candles novos ou mais recentes (desde 13/12/2026: antes era
regravado só com o que estivesse nos logs, e os logs são apagados pela limpeza do Claude Code).
O semanal é montado a partir do diário (semana seg–sex, t = primeiro pregão da semana).
uso: python src/import_tv.py [--claude-logs] [--so-existentes] [arquivos...]"""
import json, glob, os, sys
import pandas as pd
from config import DATA_ROOT

dec = json.JSONDecoder(); res = {}

def take(s, stamp):
    i = s.find('{"bars"')
    while i >= 0:
        try: j, end = dec.raw_decode(s[i:])
        except Exception: i = s.find('{"bars"', i + 1); continue
        if j.get('interval') in ('1D', '1h', '15m') and j.get('symbol'):
            res.setdefault((j['symbol'], j['interval']), []).append((stamp, j['bars']))
        i = s.find('{"bars"', i + end)

def walk(x, stamp):
    if isinstance(x, str):
        if '"bars"' in x: take(x, stamp)
    elif isinstance(x, dict): [walk(v, stamp) for v in x.values()]
    elif isinstance(x, list): [walk(v, stamp) for v in x]

args = sys.argv[1:]
exist = '--so-existentes' in args   # só diário e só ativos que já têm d.csv (repositório de dados da carteira real)
if exist: args.remove('--so-existentes')
if '--claude-logs' in args:
    args.remove('--claude-logs'); home = os.path.expanduser('~/.claude/projects')
    for p in glob.glob(f'{home}/**/*.jsonl', recursive=True):
        for line in open(p, errors='ignore'):
            if 'bars' not in line: continue
            try: d = json.loads(line)
            except Exception: continue
            walk(d, pd.Timestamp(d.get('timestamp', '1970-01-01')).timestamp())
    for p in glob.glob(f'{home}/**/tool-results/*.txt', recursive=True):
        take(open(p, errors='ignore').read(), os.path.getmtime(p))
for p in args:
    take(open(p, errors='ignore').read(), os.path.getmtime(p))

for (sym, itv), lst in res.items():
    if exist and (itv != '1D' or not os.path.exists(os.path.join(DATA_ROOT, sym.split(':')[-1].replace('.', '_'), 'd.csv'))): continue
    rows = {}
    tick = sym.split(':')[-1].replace('.', '_')
    old = os.path.join(DATA_ROOT, tick, {'1h': 'h1.csv', '15m': 'm15.csv'}.get(itv, 'd.csv'))
    if os.path.exists(old):   # junta com o arquivo atual: os logs do Claude somem com o tempo e não podem apagar o histórico
        for r in pd.read_csv(old)[['t', 'o', 'h', 'l', 'c', 'v']].itertuples(index=False): rows[int(r[0])] = tuple(r)
    for _, b in sorted(lst, key=lambda x: x[0]):
        for r in zip(b['t'], b['o'], b['h'], b['l'], b['c'], b['v']): rows[r[0]] = r
    d = pd.DataFrame(sorted(rows.values()), columns=['t', 'o', 'h', 'l', 'c', 'v'])
    d['v'] = pd.to_numeric(d['v'], errors='coerce').fillna(0)
    out = os.path.join(DATA_ROOT, tick); os.makedirs(out, exist_ok=True)
    if itv in ('1h', '15m'):
        d.to_csv(f'{out}/{"h1" if itv == "1h" else "m15"}.csv', index=False)
        print(f'{sym:22s} {itv:6s} {len(d):5d} ({pd.to_datetime(d.t.iloc[0], unit="s").date()} → {pd.to_datetime(d.t.iloc[-1], unit="s").date()})')
        continue
    d.to_csv(f'{out}/d.csv', index=False)
    dt = pd.to_datetime(d.t, unit='s').dt.tz_localize('UTC').dt.tz_convert('America/New_York')
    wk = (dt - pd.to_timedelta(dt.dt.day_of_week, unit='D')).dt.date
    w = d.groupby(wk).agg(t=('t', 'first'), o=('o', 'first'), h=('h', 'max'), l=('l', 'min'), c=('c', 'last'), v=('v', 'sum')).reset_index(drop=True)
    w.to_csv(f'{out}/w.csv', index=False)
    print(f'{sym:22s} diário {len(d):5d} ({pd.to_datetime(d.t.iloc[0], unit="s").date()} → {pd.to_datetime(d.t.iloc[-1], unit="s").date()})  semanal {len(w)}')
if not res: print('Nenhuma resposta de OHLCV diário encontrada.')
