"""Pool de ações ativas: só N ações (padrão 5) da lista podem receber entradas; as outras ficam de reserva.
Verificado em todo fechamento (meses D e R), igual para todos os setups, sem olhar o futuro:
  - saída do pool: LENS em BAIXA (ou BAIXA SUAVE) e o preço fechando abaixo da MM50 nos 3 últimos pregões seguidos;
  - vaga aberta: entra a ação de fora com MM50 subindo (MM50 > MM50 de 4 pregões atrás), fechamento acima da MM50 e LENS
    em ALTA; sem nenhuma em ALTA, vale ALTA SUAVE. Entre as candidatas, a de maior alta da MM50 nas últimas SEMANAS
    semanas (MM50 de hoje ÷ MM50 de 5 x SEMANAS pregões atrás); sem candidata, a vaga fica aberta;
  - o pool do fechamento do dia t vale para as entradas do dia t+1; um trade aberto segue até a saída dele mesmo que a
    ação saia do pool (só não há entradas novas nela).
Ações sem leitura do LENS (menos de 300 velas) não entram nem saem. POOL_LIBERA dá a data a partir da qual uma ação pode entrar.
POOL_REGRA=mm8 (teste de 08/12/2026): entra a ação com MM50 e MM8 (média simples de 8) subindo (> a de 4 pregões atrás),
MM8 acima da MM50 e LENS mais forte (ALTA; sem nenhuma, ALTA SUAVE); dentro do mesmo LENS, primeiro as que fecham acima da
MM8, depois as que fecham acima da MM50; entre elas, a de maior distância MM8 / MM50. Sai com LENS em BAIXA (ou BAIXA SUAVE),
5 fechamentos seguidos abaixo da MM50 e MM50 caindo (< a de 4 pregões atrás).
uso: python src/pool.py [--desde AAAA-MM-DD]  -> results/pool_<N>.csv (entradas e saídas do pool)"""
import os, sys, numpy as np, pandas as pd
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
from config import DATA_ROOT, RESULTS
from lens_estados import carrega

# lista US Stocks do TradingView (07/12/2026), sem VOO, QQQ e FIW
SYMS = ('AMZN AVGO MSFT MNST DELL KO CAT NVDA GOOGL AMSC AAPL MU PLTR GE IREN EZPW MSTR LLY MA META TMUS WMT COST IBM '
        'IBKR JPM BRK.B AFRM HALO ZS NFLX PM NTRA PLMR RDVT V ISRG NET')
N = int(os.environ.get('POOL_N', 5))
SEMANAS = int(os.environ.get('POOL_SEMANAS', 4))
REGRA = os.environ.get('POOL_REGRA', 'mm50')   # mm50 (padrão) ou mm8
INICIO = pd.Timestamp('2011-11-10').date()   # último fechamento antes do início do backtest (11/11/2011)
# POOL_LIBERA (padrão desde 07/12/2026: "PLTR:2026-03-01,MSTR:2026-03-01"; POOL_LIBERA= vazio desliga): a ação só pode entrar no pool a partir da data (antes fica de fora,
# mesmo com dados); serve para tirar do teste ações que só estão na lista porque já se sabe que subiram
LIBERA = {k: pd.Timestamp(v).date() for k, v in (x.split(':') for x in os.environ.get('POOL_LIBERA', 'PLTR:2026-03-01,MSTR:2026-03-01').split(',') if x)}

def tabela(syms):
    """por data (calendário comum): fechamento, MM50, MM50 subindo, alta da MM50 em SEMANAS semanas e estado do LENS"""
    C, S, E, S8 = {}, {}, {}, {}
    for s in syms:
        k = s.replace('.', '_')
        d = pd.read_csv(os.path.join(DATA_ROOT, k, 'd.csv')); idx = pd.to_datetime(d.t, unit='s').dt.date
        c = pd.Series(d.c.values, idx); C[s] = c; S[s] = c.rolling(50).mean(); S8[s] = c.rolling(8).mean()
        L = carrega(k)
        if L is None: raise FileNotFoundError(f'sem estados do LENS para {s}: rode src/lens_estados.py {k}')
        E[s] = pd.Series([L.get(x, np.nan) for x in idx], idx)
    c, sma, e = pd.DataFrame(C), pd.DataFrame(S), pd.DataFrame(E)
    tabela.sma8 = pd.DataFrame(S8)
    return c, sma, sma > sma.shift(4), sma / sma.shift(5 * SEMANAS) - 1, e

def calcula(syms=None, desde=INICIO):
    """{data: frozenset das ações do pool no fechamento} e a lista de eventos (data, ação, entra/sai, motivo)"""
    syms = syms or SYMS.split()
    c, sma, up, alta, e = tabela(syms)
    abaixo = (c < sma)
    abaixo3 = abaixo & abaixo.shift(1, fill_value=False) & abaixo.shift(2, fill_value=False)
    baixa = e.isin([-1, -2])
    if REGRA == 'mm8':
        s8 = tabela.sma8; up8 = s8 > s8.shift(4); dist = s8 / sma - 1; desce = sma < sma.shift(4)
        abaixo5 = abaixo.copy()
        for k in range(1, 5): abaixo5 &= abaixo.shift(k, fill_value=False)
        sai = baixa & abaixo5 & desce
    else:
        sai = baixa & abaixo3
    pool, out, ev = [], {}, []
    for t in c.index:
        if t < desde: continue
        for s in list(pool):
            if sai.at[t, s]: pool.remove(s); ev.append((t, s, 'sai', 'LENS em baixa e 3 fechamentos abaixo da MM50' if REGRA != 'mm8'
                                                        else 'LENS em baixa, 5 fechamentos abaixo da MM50 e MM50 caindo'))
        if len(pool) < N:
            if REGRA == 'mm8':
                base = up.loc[t] & up8.loc[t] & (s8.loc[t] > sma.loc[t]) & c.loc[t].notna()
                grupos = [(st, f, nome) for st, nl in ((1, 'ALTA'), (2, 'ALTA SUAVE'))
                          for f, nome in ((c.loc[t] > s8.loc[t], f'LENS {nl}, fechou acima da MM8'),
                                          (c.loc[t] > sma.loc[t], f'LENS {nl}, fechou acima da MM50'))]
                chave = lambda x: -dist.at[t, x]; txt = lambda x: f'MM8 {100 * dist.at[t, x]:+.1f}% da MM50'
            else:
                base = up.loc[t] & (c.loc[t] > sma.loc[t]) & c.loc[t].notna()
                grupos = [(st, base, f'LENS {nl}') for st, nl in ((1, 'ALTA'), (2, 'ALTA SUAVE'))]
                chave = lambda x: -alta.at[t, x]; txt = lambda x: f'MM50 {100 * alta.at[t, x]:+.1f}% em {SEMANAS} semanas'
            for s, d0 in LIBERA.items():
                if s in base.index and t < d0: base[s] = False
            for st, f, nome in grupos:
                if len(pool) >= N: break
                cand = [s for s in syms if s not in pool and base[s] and f[s] and e.at[t, s] == st]
                for s in sorted(cand, key=chave)[:N - len(pool)]:
                    pool.append(s); ev.append((t, s, 'entra', f'{nome}, {txt(s)}'))
        out[t] = frozenset(pool)
    return out, ev

def benchmark(syms=None, desde=INICIO):
    """comprar e manter as ações do pool (peso igual, pool do fechamento anterior) só nos meses do teste (MONTHS):
    retornos diários -> mensais; devolve (soma dos meses, composto dos meses)"""
    from benchmark import meses_teste
    syms = syms or SYMS.split()
    PM, _ = calcula(syms, desde)
    c = tabela(syms)[0]; r = c.pct_change()
    dias = sorted(PM); diaria = []
    for t0, t1 in zip(dias[:-1], dias[1:]):
        m = [s for s in PM[t0] if s in r.columns and r.at[t1, s] == r.at[t1, s]]
        diaria.append((t1, r.loc[t1, m].mean() if m else 0.0))
    d = pd.Series(dict(diaria)); d.index = pd.to_datetime(d.index)
    mes = (1 + d).groupby(d.index.to_period('M')).prod() - 1
    mes = mes[meses_teste(mes.index.to_timestamp())]
    return float(mes.sum()), float((1 + mes).prod() - 1)

if __name__ == '__main__':
    a = sys.argv[1:]; desde = INICIO
    if a[:1] == ['--desde']: desde = pd.Timestamp(a[1]).date()
    P, ev = calcula(desde=desde)
    f = os.path.join(RESULTS, f'pool_{N}.csv')
    pd.DataFrame(ev, columns=['data', 'acao', 'evento', 'motivo']).to_csv(f, index=False)
    print(f, len(ev), 'eventos | pool inicial:', sorted(P[min(P)]), '| pool final:', sorted(P[max(P)]))
