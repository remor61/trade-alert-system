"""Estado do indicador LENS em cada pregão, sem olhar o futuro: para cada dia j, o LENS lê só as 300 velas diárias até j
(fechadas) e o estado guardado é o da última vela (lens.agora). O LENS pode remarcar o passado quando chegam velas novas;
aqui nunca se usa uma leitura feita depois do dia. Estados: 1 alta, 2 alta suave, -1 baixa, -2 baixa suave, 0 lateral, 9 ruído.
O pacote lens fica fora do repositório (LENS_PATH, padrão ~/Downloads/LENS). Cache: results/lens/<TICKER>.csv (date, estado).
uso: python src/lens_estados.py [--desde AAAA-MM-DD] [TICKER ...]"""
import os, sys, numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
from config import DATA_ROOT, RESULTS

LENS_PATH = os.environ.get('LENS_PATH', os.path.expanduser('~/Downloads/LENS'))
CACHE = os.path.join(RESULTS, 'lens')
SYMS = 'AAPL APP AVGO BRK.B GE IBKR ISRG LLY MA MNST MSFT NFLX NTRA NVDA WMT'

def arquivo(sym): return os.path.join(CACHE, sym.replace('.', '_') + '.csv')

def calcula(args):
    sym, since = args
    sys.path.insert(0, LENS_PATH); import lens
    df = pd.read_csv(os.path.join(DATA_ROOT, sym.replace('.', '_'), 'd.csv'))
    dates = pd.to_datetime(df.t, unit='s').dt.date
    X = df[['o', 'h', 'l', 'c']].reset_index(drop=True)
    j0 = max(lens.MINIMO - 1, int(np.searchsorted(dates.values, pd.Timestamp(since).date())))
    est = [lens.agora(X.iloc[j - lens.MINIMO + 1: j + 1].reset_index(drop=True))['estado'] for j in range(j0, len(X))]
    out = pd.DataFrame({'date': dates.iloc[j0:].astype(str).values, 'estado': est})
    out.to_csv(arquivo(sym), index=False)
    return sym, len(out)

def carrega(sym):
    """{data: estado} do cache, ou None"""
    f = arquivo(sym)
    if not os.path.exists(f): return None
    t = pd.read_csv(f); return dict(zip(pd.to_datetime(t.date).dt.date, t.estado))

if __name__ == '__main__':
    a = sys.argv[1:]; since = '2010-06-01'
    if a[:1] == ['--desde']: since = a[1]; a = a[2:]
    os.makedirs(CACHE, exist_ok=True)
    with ProcessPoolExecutor() as ex:
        for s, n in ex.map(calcula, [(s, since) for s in (a or SYMS.split())]): print(s, n, flush=True)
