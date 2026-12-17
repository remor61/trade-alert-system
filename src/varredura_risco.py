"""Varredura do risco por trade na carteira com banca única (src/carteira.py, com redução): para cada banca e cada risco alvo R
(quantidade com risco o mais perto de R dentro de 0,85R–1,15R, a mesma margem do sizing de 100 = 85–115), roda as
127 combinações de gatilhos x 14 saídas. Posição máxima por trade: 10.000 USD. Meses de MONTHS (padrão D, ver split.py).
Grava o CSV de tudo e uma planilha por banca, com benchmark das ações nos mesmos meses (src/benchmark.py).
uso: python src/varredura_risco.py [--desde AAAA-MM-DD] [--nome TAG] [--bancas 10000,15000] [--so-planilhas | --so-csv]
  -> results/campanhas_carteira_varredura_risco_<TAG>.csv e results/campanhas_carteira<banca>k_risco_<TAG>.xlsx"""
import os, sys, numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
from config import RESULTS, MONTHS
import carteira as K, campanhas as C, benchmark as BM
from split import MODO as SPLIT_MODO
from planilha import formatar

RISCOS = list(range(30, 210, 10))
BANCAS = [10_000, 15_000, 20_000]
SZ = {f'r{r}': (r, 0.85 * r, 1.15 * r) for r in RISCOS}
NM = {'123': '123', 'inside': 'Inside', 'trap': 'Trap', 'bvi': 'BVI', 'ssi': 'SSI', 'trapmm': 'Trap MM50', 'gap': 'Gap'}
FIXOS = [('inside+gap', 'stoch95_14'), ('123+inside+trap+trapmm+gap', 'stoch95_8'), ('ssi+trapmm+gap', 'stoch95_14'),
         ('trap+bvi+gap', 'stoch95_8'), ('bvi+ssi+gap', 'stoch95_8'), ('inside+bvi+ssi+gap', 'stoch95_8'), ('inside+bvi+ssi', 'stoch95_8')]
MES = 'jan fev mar abr mai jun jul ago set out nov dez'.split()

def init_prep(): K.SIZING = SZ
def init_run(P, mid): K.SIZING = SZ; K._P = P; K.MID = mid

def preparar(since):
    with ProcessPoolExecutor(initializer=init_prep) as ex:
        P = list(ex.map(K.prep, [(s.replace('.', '_'), since) for s in K.SYMS.split()]))
    return [(sym.replace('_', '.'), st, dates, out) for sym, st, dates, out in P]

def dias(P): return np.array(sorted({x for _, st, dates, _ in P for x in dates if x >= st}))

def meio(P):
    d = dias(P); return d[len(d) // 2]

def job(args):
    bank, ex = args; K.BANK = bank; d = dias(K._P); rows = []
    for sz in SZ:
        for combo in K.COMBOS:
            T, cnt = K.carteira(combo, ex, sz)
            rows.append(dict(banca=bank, risco=SZ[sz][0], gatilhos='+'.join(combo), saida=ex, **K.resumo(T, cnt, d, d[0].year, d[-1].year)))
    return rows

def varrer(P):
    rows = []
    with ProcessPoolExecutor(initializer=init_run, initargs=(P, meio(P))) as ex:
        for r in ex.map(job, [(b, e) for b in BANCAS for e in C.EXITS]): rows += r
    return pd.DataFrame(rows)

def por_ativo(P, bank, risco, g, e):
    """lucro por ativo (% da banca) e por ano de saída (% da banca) de uma combinação"""
    K.SIZING = SZ; K.BANK = bank
    T, _ = K.carteira(tuple(g.split('+')), e, f'r{risco}', P)
    t = pd.DataFrame(T, columns=['sym', 'gat', 'ed', 'xd', 'px', 'st', 'xp', 'q', 'pnl', 'val', 'red'])
    return 100 * t.groupby('sym').pnl.sum() / bank, 100 * t.groupby(pd.to_datetime(t.xd).dt.year).pnl.sum() / bank

def planilhas(V, P, since, tag):
    syms = [p[0] for p in P]; mid = meio(P); d = dias(P); t0, t1 = d[0], d[-1]
    fm = lambda x: f'{MES[x.month - 1]}/{x.year % 100:02d}'
    h1, h2 = f'Retorno {fm(t0)}–{fm(pd.Timestamp(mid) - pd.Timedelta(days=1))} %', f'Retorno {fm(mid)}–{fm(t1)} %'
    V = V.copy()
    V['Gatilhos'] = V.gatilhos.map(lambda g: ' + '.join(NM[k] for k in g.split('+')))
    V['lucro'] = V.ret * V.banca / 100; V['dd_usd'] = V.dd * V.banca / 100; V['ret_dd'] = V.ret / V.dd.replace(0, np.nan)
    anos = sorted({int(c[4:]) for c in V.columns if c.startswith('ret_2')})
    cols = ['banca', 'risco', 'Gatilhos', 'saida', 'ret', 'lucro', 'ret_ano', 'dd', 'dd_usd', 'ret_dd', 'trades', 'acerto', 'pf',
            'risco_medio', 'reduzidos', 'perdidos', 'aloc_media', 'aloc_max', 'h1', 'h2'] + [f'ret_{a}' for a in anos]
    ren = {'banca': 'Banca USD', 'risco': 'Risco alvo USD', 'saida': 'Saída', 'ret': 'Retorno % da banca', 'lucro': 'Lucro USD',
           'ret_ano': '% ao ano (média simples)', 'dd': 'DD máx %', 'dd_usd': 'DD máx USD', 'ret_dd': 'Retorno ÷ DD', 'trades': 'Trades',
           'acerto': 'Acerto %', 'pf': 'Profit factor', 'risco_medio': 'Risco médio real USD', 'reduzidos': 'Trades reduzidos',
           'perdidos': 'Sinais perdidos', 'aloc_media': 'Alocado médio USD', 'aloc_max': 'Alocado máx USD', 'h1': h1, 'h2': h2} \
        | {f'ret_{a}': f'{a} retorno %' for a in anos}
    fx = lambda X: X[cols].rename(columns=ren)
    BT, Mm = BM.tabela(syms, since)
    eq = Mm.mean(axis=1, skipna=True); eq = eq[BM.meses_teste(eq.index)]
    bt_ano = 100 * eq.groupby(eq.index.year).sum()
    btot = BT.iloc[-1]
    out = []
    for b in sorted(V.banca.unique()):
        X = V[V.banca == b]
        best, bestrd = X.loc[X.ret.idxmax()], X.loc[X.ret_dd.idxmax()]
        desc = lambda r: f"{r.Gatilhos}, {r.saida}, risco {r.risco}"
        pa1, py1 = por_ativo(P, b, best.risco, best.gatilhos, best.saida)
        pa2, py2 = por_ativo(P, b, bestrd.risco, bestrd.gatilhos, bestrd.saida)
        bench = BT.assign(**{c: 100 * BT[c] for c in ('soma', 'composto', 'periodo_todo')})
        bench['e1'] = bench.ativo.map(pa1).fillna(0); bench['e2'] = bench.ativo.map(pa2).fillna(0)
        bench.loc[bench.index[-1], ['e1', 'e2']] = [pa1.sum(), pa2.sum()]
        bench = bench.rename(columns={'ativo': 'Ativo', 'inicio': 'Dados desde', 'meses': f'Meses {MONTHS}',
                                      'soma': f'Ação: soma dos meses {MONTHS} %', 'composto': f'Ação: composto nos meses {MONTHS} %',
                                      'periodo_todo': 'Ação: período todo, todos os meses (comprar e manter) %',
                                      'e1': f'Melhor retorno ({desc(best)}): lucro no ativo, % da banca',
                                      'e2': f'Melhor retorno ÷ DD ({desc(bestrd)}): lucro no ativo, % da banca'})
        bench.loc[bench.index[-1], 'Ativo'] = 'Todas (ações com peso igual; estratégia: total)'
        ano = pd.DataFrame({'Ano': anos, f'Ações com peso igual: soma dos meses {MONTHS} %': [bt_ano.get(a, 0.0) for a in anos],
                            f'Melhor retorno ({desc(best)}) %': [py1.get(a, 0.0) for a in anos],
                            f'Melhor retorno ÷ DD ({desc(bestrd)}) %': [py2.get(a, 0.0) for a in anos]})
        S = X.sort_values('ret', ascending=False)
        top = S.groupby('risco').head(20).groupby('risco').agg(t20=('ret', 'mean'), t20dd=('dd', 'mean'))
        med = X.groupby('risco').agg(mediana=('ret', 'median'))
        MR = S.groupby('risco').head(1).sort_values('risco')
        MR = fx(MR).assign(**{'Top 20 médio: retorno %': MR.risco.map(top.t20).values, 'Top 20 médio: DD %': MR.risco.map(top.t20dd).values,
                              'Mediana das 1.778 combinações: retorno %': MR.risco.map(med.mediana).values})
        pv = S.groupby(['risco', 'saida']).head(1).pivot_table(index='risco', columns='saida', values='ret').reindex(columns=C.EXITS)
        pv.index.name = 'Risco alvo USD'
        F = pd.concat([X[(X.gatilhos == g) & (X.saida == e)] for g, e in FIXOS]).sort_values(['gatilhos', 'risco'])
        PB = K.PL.benchmark([p[0] for p in P], since) if K.POOL_N else None
        notas = [
            f'Carteira com banca única de {b:,} USD para {len(syms)} ações ({", ".join(syms)}), sem alavancagem, desde {since} até {t1} '
            f'(meses {MONTHS}, sorteio {"em blocos de 3 meses (trimestres; 2 de 4 em D por ano)" if SPLIT_MODO == "bloco3" else "mês a mês"}; '
            'ações que começam depois entram quando há dado).'.replace(',', '.', 1),
            ('Filtro de tendência: LENS em ALTA no último candle fechado (src/lens_estados.py, leitura dia a dia sem olhar o futuro). '
             if C.FILTRO == 'lens' else 'Filtro de tendência: MM50 subindo e o LENS fora de BAIXA no último candle fechado (src/lens_estados.py). '
             if C.FILTRO == 'mm50_lens' else 'Filtro de tendência: MM50 subindo (MM50 > MM50 de 4 pregões atrás) no último candle fechado. ') +
            (f'POOL: só {K.PL.N} ações ativas por vez (src/pool.py; mesmo pool para todos os setups, verificado todo fechamento, inclusive '
             'nos meses fora do teste). Sai do pool: LENS em BAIXA e 3 fechamentos seguidos abaixo da MM50. Entra: MM50 subindo, preço acima '
             f'da MM50 e LENS em ALTA (sem nenhuma, ALTA SUAVE), a de maior alta da MM50 em {K.PL.SEMANAS} semanas. Entradas só em ações do pool '
             'no fechamento anterior; trade aberto segue até a saída mesmo se a ação sair do pool. '
             f'Benchmark do pool (comprar e manter as ações do pool, peso igual, só nos meses {MONTHS}): soma {100 * PB[0]:+.1f}%, composto {100 * PB[1]:+.1f}%. '
             if K.POOL_N else '') +
            'Varredura do risco por trade: risco alvo R de 30 a 200 USD; quantidade com risco o mais perto de R dentro de 0,85R–1,15R. '
            'Posição máxima por trade 10.000 USD. Com redução: se a posição custa mais que o caixa, compra o que o caixa paga; '
            'sem caixa para 1 ação, o sinal é perdido.',
            f'Stops: mínima do candle de referência menos {C.FIB:g} x a amplitude dele (folga de Fibonacci). Stop do gap: regra "{C.GAP_STOP}" '
            + ('(meio = no dia da entrada, entrada - 50% da amplitude do candle anterior ao gap, no mínimo 1% do preço; do dia seguinte '
               'em diante, mínima do candle do gap com a folga; quantidade pelo stop do 1º dia). ' if C.GAP_STOP == 'meio' else
               '(pct1 = entrada - 1%). ' if C.GAP_STOP == 'pct1' else
               '(atual = candle de alta: mínima do dia com a folga; candle de baixa: abertura). ') +
            'Sai no preço exato do stop; se o candle abre '
            'abaixo dele (pulou), sai no fechamento desse candle.',
            'Dia da entrada: ' + ('barras de 5 min da IBKR em TODOS os gatilhos (ordem dos preços). ' if C._MODE == '5m' else
                                 'barras de 5 min da IBKR só no gap; os outros gatilhos seguem a convenção diária. ' if C._MODE == '5m_gap' else f'modo {C._MODE or "diário"}. ') +
            ('Menos no gap, a ordem de compra é CANCELADA se o preço perde a mínima do candle do sinal antes de chegar ao gatilho.' if C.CANCELA else ''),
            f'127 combinações de gatilhos x 14 saídas x 18 riscos = {len(X):,} testes nesta banca.'.replace(',', '.'),
            f'Retorno % da banca = lucro total ÷ {b:,} USD (sem juros compostos: o risco por trade não cresce). % ao ano = retorno ÷ anos '
            '(média simples). DD máx = maior queda do lucro realizado (trades em ordem de saída), em % da banca.'.replace(',', '.', 1),
            f'BENCHMARK (aba Benchmark): quanto as ações renderam só nos meses {MONTHS} do teste, compradas e mantidas. Todas com peso igual: '
            f'soma dos retornos mensais {100 * btot.soma:+.1f}%, composto {100 * btot.composto:+.1f}%. Melhor retorno da estratégia nesta banca: '
            f'{best.ret:+.1f}% da banca ({desc(best)}); melhor retorno ÷ DD: {bestrd.ret:+.1f}% (DD {bestrd.dd:.1f}%).',
            'O benchmark está em % do dinheiro aplicado na ação; a estratégia, em % da banca (que nunca fica 100% aplicada).',
            'Abas: Benchmark; Por ano (benchmark x estratégia); Melhores (retorno) e Melhores (ret÷DD): 20 primeiras; Melhor por risco '
            '(com a média das 20 melhores e a mediana de todas); Retorno % por saída; Setups fixos x risco; Todas as combinações.',
            f'Escolher a melhor de {len(X):,} combinações superestima o resultado (sobreajuste): olhe também a média das 20 melhores e a mediana.'.replace(',', '.')]
        fn = f'{RESULTS}/campanhas_carteira{b // 1000}k_risco_{tag}.xlsx'
        with pd.ExcelWriter(fn, engine='openpyxl') as xw:
            pd.DataFrame({'Notas': notas}).to_excel(xw, sheet_name='Notas', index=False)
            bench.to_excel(xw, sheet_name='Benchmark', index=False)
            ano.to_excel(xw, sheet_name='Por ano', index=False)
            fx(S.head(20)).to_excel(xw, sheet_name='Melhores (retorno)', index=False)
            fx(X.sort_values('ret_dd', ascending=False).head(20)).to_excel(xw, sheet_name='Melhores (ret÷DD)', index=False)
            MR.to_excel(xw, sheet_name='Melhor por risco', index=False)
            pv.to_excel(xw, sheet_name='Retorno % por saída')
            fx(F).to_excel(xw, sheet_name='Setups fixos x risco', index=False)
            fx(S.sort_values(['risco', 'ret'], ascending=[True, False])).to_excel(xw, sheet_name='Todas as combinações', index=False)
            formatar(xw.book)
        out.append(fn); print(fn)
    return out

if __name__ == '__main__':
    a = sys.argv[1:]; since = pd.Timestamp('2020-01-01').date(); tag = None; so = '--so-planilhas' in a
    if '--desde' in a: k = a.index('--desde'); since = pd.Timestamp(a[k + 1]).date()
    if '--nome' in a: k = a.index('--nome'); tag = a[k + 1]
    if '--bancas' in a: k = a.index('--bancas'); BANCAS[:] = [int(x) for x in a[k + 1].split(',')]
    tag = tag or f'desde{since.year}'
    csv = f'{RESULTS}/campanhas_carteira_varredura_risco_{tag}.csv'
    P = preparar(since)
    if so: V = pd.read_csv(csv)
    else: V = varrer(P); V.to_csv(csv, index=False); print(csv, len(V))
    if '--so-csv' not in a: planilhas(V, P, since, tag)
    print(f'filtro: {C.FILTRO} | gap: {C.GAP_STOP} | folga do stop: {C.FIB} | meses: {MONTHS} | sorteio: {SPLIT_MODO} | desde {since}')
