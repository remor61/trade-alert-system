"""Campanhas em carteira: UMA banca de 10.000 USD para todos os ativos juntos, sem alavancagem.
Mesmos sinais, entradas, saídas e meses do backtest por ativo (src/campanhas.py), com estas regras de caixa:
  - caixa = 10.000 + lucro realizado - valor (qtd x preço de entrada) das posições abertas; o risco por trade não
    cresce com a banca (sem juros compostos);
  - quantidade pelo sizing escolhido; se o valor da posição passa do caixa, compra o que o caixa paga
    (trade "reduzido", risco menor); sem caixa para 1 ação, o sinal é perdido e o ativo segue livre;
  - o dinheiro de uma saída só volta ao caixa no pregão seguinte (a ordem das saídas e entradas dentro do dia é
    desconhecida); entradas do mesmo dia em ativos diferentes seguem a ordem alfabética dos ativos;
  - uma posição por vez por ativo; trade ainda aberto no fim da série prende o caixa e não entra no resultado.
Sizings: risco100 (o atual: risco mais perto de 100 USD dentro de 85–115) e risco50 (mais perto de 50 dentro de 40–60).
Roda as 127 combinações de gatilhos x todas as saídas e grava, por sizing, results/campanhas_carteira<banca>k_<sizing>_*.
CARTEIRA_BANCA (padrão 10000) muda a banca; CARTEIRA_SIZING (ex.: risco100) roda só esse sizing. A posição máxima por
trade continua a do sizing original (10.000 USD), qualquer que seja a banca. CARTEIRA_SEM_REDUCAO=1: se o caixa não paga
a quantidade inteira, o trade não é feito (sinal perdido, ativo segue livre); grava com sufixo _semreducao.
CARTEIRA_POOL=5 (padrão desde 07/12/2026; CARTEIRA_POOL=0 desliga e volta aos 15 ativos): usa as ações da lista do pool (src/pool.py) e só aceita entradas em ações que estavam no pool no fechamento
anterior à entrada (o mesmo pool para todos os setups); sinal fora do pool não conta como perdido. CARTEIRA_SYMS troca a lista.
uso: python src/carteira.py [--desde AAAA-MM-DD] [TICKER ...]   (padrão: as 34 ações do pool, desde 2020)"""
import os, sys, itertools, heapq, numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
from config import DATA_ROOT, RESULTS, MONTHS
import campanhas as C
from sizing import shares
from split import SPLIT, MODO as SPLIT_MODO
import benchmark as BM
from planilha import formatar

BANK = int(os.environ.get('CARTEIRA_BANCA', 10_000))
SIZING = {'risco100': (100, 85, 115), 'risco50': (50, 40, 60)}
if os.environ.get('CARTEIRA_SIZING'): SIZING = {k: SIZING[k] for k in os.environ['CARTEIRA_SIZING'].split(',')}
NORED = os.environ.get('CARTEIRA_SEM_REDUCAO', '') not in ('', '0')
BK = f'{BANK:,}'.replace(',', '.')
SYMS = 'AAPL APP AVGO BRK.B GE IBKR ISRG LLY MA MNST MSFT NFLX NTRA NVDA WMT'
POOL_N = int(os.environ.get('CARTEIRA_POOL', 5) or 0)   # pool de 5 é o padrão desde 07/12/2026; CARTEIRA_POOL=0 desliga
if POOL_N:
    os.environ['POOL_N'] = str(POOL_N); import pool as PL; SYMS = PL.SYMS
SYMS = os.environ.get('CARTEIRA_SYMS', SYMS)
# CARTEIRA_SAI_POOL=1 (teste de 12/12/2026): trade aberto é encerrado no fechamento do dia em que a ação sai do pool
# (a saída do pool é decidida no fechamento); se a saída original vem antes ou no mesmo dia, vale ela.
SAI_POOL = os.environ.get('CARTEIRA_SAI_POOL', '') not in ('', '0')
SAIDAS_POOL = []   # trades encerrados pela saída do pool na última chamada de carteira(): (ativo, entrada, saída original, preço original, saída pelo pool, preço)
_POOL = None
_FORA = {}
def fora_do_pool(P, a):
    """(próximo índice >= i em que a ação não está no pool no fechamento, fechamentos) por ativo"""
    if a not in _FORA:
        sym, _, dates, _ = P[a]; PM = pool_map(P)
        fora = np.array([d in PM and sym not in PM[d] for d in dates])
        nxt = np.full(len(dates) + 1, -1); 
        for i in range(len(dates) - 1, -1, -1): nxt[i] = i if fora[i] else nxt[i + 1]
        c = pd.read_csv(os.path.join(DATA_ROOT, sym.replace('.', '_'), 'd.csv')).c.values
        _FORA[a] = (nxt, c)
    return _FORA[a]
def pool_map(P):
    global _POOL
    if _POOL is None: _POOL = PL.calcula([p[0] for p in P])[0]
    return _POOL
COMBOS = [c for r in range(1, 8) for c in itertools.combinations(C.KINDS, r)]
MID = pd.Timestamp('2023-06-01').date()

def prep(args):
    """por ativo: para cada (gatilho, saída) a lista de entradas possíveis já simuladas
    (e, px, i_kind, s, stop, xbar | None, preço de saída, qtd por sizing)"""
    sym, since = args
    df = pd.read_csv(os.path.join(DATA_ROOT, sym, 'd.csv')); df.attrs['sym'] = sym; d = C.prep(df)
    buys = C.signals(d, 1); sells = {}
    for _, s, g, _, win in C.signals(d, -1):
        for j in win: sells.setdefault(j, []).append((s, g))
    start = max(since, d['date'][60]); out = {}
    for kind in C.KINDS:
        cands = C.candidates(d, buys, [kind], start)
        if not cands:
            for ex in C.EXITS: out[(kind, ex)] = []
            continue
        px, st = np.array([c[1] for c in cands]), np.array([c[5] for c in cands])
        q = {k: shares(px, st, *v).astype(int) for k, v in SIZING.items()}
        for ex in C.EXITS:
            L = []
            for i, cand in enumerate(cands):
                t = C.trade(d, cand, ex, sells)
                L.append((cand[0], cand[1], cand[2], cand[4], cand[5], None if t is None else t['xbar'],
                          None if t is None else t['exit'], {k: int(q[k][i]) for k in SIZING}))
            out[(kind, ex)] = L
    return sym, start, d['date'], out

_P = None
def _init(P): global _P; _P = P
PERDIDOS = []   # sinais perdidos por falta de caixa na última chamada de carteira(): (ativo, gatilho, data, entrada, stop, saída, qtd do sizing)

def carteira(combo, ex, sz, P=None):
    """simula a carteira; devolve a lista de trades e contadores"""
    P = P or _P
    ev = []
    for a, (sym, start, dates, out) in enumerate(P):
        L = sorted((x for k in combo for x in out[(k, ex)]), key=lambda x: x[:5])   # mesma ordem do backtest por ativo
        ev += [(dates[x[0]], a, x) for x in L]
    ev.sort(key=lambda z: (z[0], z[1]))
    cash, opn, free, blocked, T = float(BANK), [], {}, set(), []
    PERDIDOS.clear(); SAIDAS_POOL.clear()
    red = skip = openend = fora = 0
    PM = pool_map(P) if POOL_N else None
    for day, a, (e, px, ik, s, st, xb, xp, qd) in ev:
        if a in blocked or e <= free.get(a, -1): continue
        if PM is not None and P[a][0] not in PM.get(P[a][2][e - 1], ()): fora += 1; continue
        while opn and opn[0][0] < day:
            _, v, pl = heapq.heappop(opn); cash += v + pl
        q = qd[sz]; mx = int(cash // px)
        if mx < 1 or (NORED and q > mx): skip += 1; PERDIDOS.append((P[a][0], C.KINDS[ik], day, px, st, xp, q)); continue
        r = q > mx; q = min(q, mx); red += r
        sym, dates = P[a][0], P[a][2]
        if SAI_POOL and PM is not None:
            nxt, cl = fora_do_pool(P, a); j = nxt[e]
            if j >= 0 and (xb is None or j < xb):
                SAIDAS_POOL.append((sym, day, None if xb is None else dates[xb], xp, dates[j], cl[j]))
                xb, xp = j, cl[j]
        if xb is None:   # aberto no fim da série: prende o caixa, fora do resultado
            blocked.add(a); openend += 1; cash -= q * px; continue
        pl = q * (xp - px); free[a] = xb; cash -= q * px
        heapq.heappush(opn, (dates[xb], q * px, pl))
        T.append((sym, C.KINDS[ik], day, dates[xb], px, st, xp, q, pl, q * px, int(r)))
    return T, dict(reduzidos=red, perdidos=skip, abertos_fim=openend, **({'fora_pool': fora} if POOL_N else {}))

def resumo(T, cnt, days, y0, y1):
    yrs = (pd.Timestamp(days[-1]) - pd.Timestamp(days[0])).days / 365.25
    r = dict(trades=len(T), **cnt)
    if not T: return r | dict(ret=0.0, ret_ano=0.0, dd=0.0)
    t = pd.DataFrame(T, columns=['sym', 'gatilho', 'edate', 'xdate', 'entrada', 'stop', 'saida', 'qtd', 'pnl', 'valor', 'reduzido'])
    t = t.sort_values('xdate', kind='stable'); p = t.pnl.values; c = np.cumsum(p)
    w, l = p[p > 0], p[p <= 0]
    dd = float((np.maximum.accumulate(np.r_[0, c])[1:] - c).max())
    alloc = np.zeros(len(days) + 1)
    i = np.searchsorted(days, t.edate.values); j = np.searchsorted(days, t.xdate.values, 'right')
    np.add.at(alloc, i, t.valor.values); np.add.at(alloc, j, -t.valor.values); alloc = np.cumsum(alloc)[:-1]
    r |= dict(ret=100 * p.sum() / BANK, ret_ano=100 * p.sum() / BANK / yrs, acerto=100 * len(w) / len(p),
              pf=w.sum() / -l.sum() if l.sum() < 0 else np.nan, dd=100 * dd / BANK,
              risco_medio=float((t.qtd * (t.entrada - t.stop)).mean()),
              h1=100 * p[(t.edate < MID).values].sum() / BANK, h2=100 * p[(t.edate >= MID).values].sum() / BANK,
              aloc_media=alloc.mean(), aloc_mediana=float(np.median(alloc)), aloc_max=alloc.max(),
              dias_caixa_cheio=100 * float((alloc >= 0.95 * BANK).mean()))
    for k in C.KINDS: r[f'n_{k}'] = int((t.gatilho == k).sum())
    xy = pd.to_datetime(t.xdate).dt.year.values
    for y in range(y0, y1 + 1):
        q = p[xy == y]; cq = np.cumsum(q)
        r[f'ret_{y}'] = 100 * q.sum() / BANK; r[f'tr_{y}'] = len(q)
        r[f'dd_{y}'] = 100 * float((np.maximum.accumulate(np.r_[0, cq])[1:] - cq).max()) / BANK if len(q) else 0.0
    return r

def job(ex):
    days = np.array(sorted({x for _, st, dates, _ in _P for x in dates if x >= st}))
    y0, y1 = days[0].year, days[-1].year; rows, trades = [], []
    tests = {(k,): k for k in C.KINDS} | {tuple(C.KINDS): 'todos', tuple(k for k in C.KINDS if k != 'gap'): 'todos_sem_gap'}
    for sz in SIZING:
        for combo in COMBOS:
            T, cnt = carteira(combo, ex, sz)
            rows.append(dict(sizing=sz, gatilhos='+'.join(combo), saida=ex, teste=tests.get(combo, ''), **resumo(T, cnt, days, y0, y1)))
            if combo in tests: trades += [(sz, tests[combo], ex) + x for x in T]
    return rows, trades

NM = {'123': '123', 'inside': 'Inside', 'trap': 'Trap', 'bvi': 'BVI', 'ssi': 'SSI', 'trapmm': 'Trap MM50', 'gap': 'Gap'}
TESTES = {'123': '123', 'inside': 'Inside bar', 'trap': 'Trap', 'bvi': 'Barra vermelha ign.', 'ssi': 'Sombra sup. ign.',
          'trapmm': 'Trap MM50', 'gap': 'Gap', 'todos': 'Todos', 'todos_sem_gap': 'Todos sem gap'}
def sx(e):
    if e in ('topo', '2R', '3R', 'sinal'): return {'topo': 'Topo anterior (ou 2R)', 'sinal': 'Sinal de venda'}.get(e, e)
    n, _, p = e.partition('_'); p = p or '14'
    return {'stoch': f'Stoch {p}-3 > 80', 'stoch85': f'Stoch {p}-3 >= 85', 'stoch90': f'Stoch {p}-3 >= 90',
            'stoch95': f'Stoch {p}-3 95 se entrada >= 70', 'stochcx': f'Stoch {p}-3 perde 80 se entrada >= 70'}[n]

def planilhas(R, TR, sz, since, syms):
    from openpyxl.utils import get_column_letter
    risk, lo, hi = SIZING[sz]; R = R[R.sizing == sz].copy(); TR = TR[TR.sizing == sz].copy()
    R['Gatilhos'] = R.gatilhos.map(lambda g: ' + '.join(NM[k] for k in g.split('+'))); R['Saída (nome)'] = R.saida.map(sx)
    anos = sorted({int(c[4:]) for c in R.columns if c.startswith('ret_2')})
    yc = [c for a in anos for c in (f'ret_{a}', f'dd_{a}', f'tr_{a}')]
    ren = {'Gatilhos': 'Gatilhos', 'saida': 'Saída', 'Saída (nome)': 'Saída (descrição)', 'ret': 'Retorno %', 'ret_ano': '% ao ano',
           'trades': 'Trades', 'acerto': 'Acerto %', 'pf': 'Profit factor', 'dd': 'DD máx %', 'h1': 'Retorno 2020–mai/23 %',
           'h2': 'Retorno jun/23– %', 'risco_medio': 'Risco médio USD', 'reduzidos': 'Trades reduzidos (caixa)',
           'perdidos': 'Sinais perdidos (sem caixa)', 'abertos_fim': 'Abertos no fim', 'aloc_media': 'Alocado médio USD',
           'aloc_mediana': 'Alocado mediana USD', 'aloc_max': 'Alocado máx USD', 'dias_caixa_cheio': '% dias com >= 95% alocado'} \
        | {f'n_{k}': f'n {NM[k]}' for k in C.KINDS} \
        | {f'ret_{a}': f'{a} ret %' for a in anos} | {f'dd_{a}': f'{a} DD %' for a in anos} | {f'tr_{a}': f'{a} trades' for a in anos}
    notas = [f'Campanhas em carteira: UMA banca de {BK} USD para os {len(syms)} ativos juntos ({", ".join(syms)}), sem alavancagem, desde {since}.',
             f'Sizing "{sz}": quantidade com risco o mais perto de {risk} USD dentro de {lo}–{hi} (arredonda para cima ou para baixo; fora da faixa, a de baixo; mínimo 1).',
             f'Caixa = {BK} + lucro realizado - valor das posições abertas (qtd x preço de entrada). Sem juros compostos: o risco por trade não cresce com a banca.',
             'Sem redução: se o caixa não paga a quantidade inteira, o trade não é feito (sinal perdido, o ativo segue livre).' if NORED else
             'Se a posição custa mais que o caixa, compra o que o caixa paga (trade reduzido, risco menor). Sem caixa para 1 ação, o sinal é perdido.',
             'O dinheiro de uma saída volta ao caixa no pregão seguinte. Entradas do mesmo dia em ativos diferentes seguem a ordem alfabética dos ativos.',
             'Uma posição por vez por ativo. Só entradas nos meses D (sorteio fixo por ano, src/split.py, ' + ('blocos de 3 meses' if SPLIT_MODO == 'bloco3' else 'mês a mês') + '). Gap fechando no próprio candle.',
             f'Retorno % = lucro total ÷ {BK}. DD máx = maior queda do lucro realizado (trades em ordem de saída), em % de {BK}. Por ano = ano de saída.',
             'Posição máxima por trade: 10.000 USD (sizing original), também com banca maior.',
             'Alocado = soma do valor das posições abertas em cada pregão (entrada e saída incluídas). Sem custos, sem juros sobre o caixa.',
             'Saídas: topo anterior (ou 2R), 2R, 3R, sinal de venda e as variantes de Slow Stoch 14-3 e 8-3 (ver README). Stop sempre ativo; tempo: 260 pregões.',
             f'Meses: {MONTHS}. A otimização escolhe a melhor de {len(R)} combinações: o resultado do topo está superestimado (sobreajuste).']
    base = ['Gatilhos', 'saida', 'Saída (nome)', 'ret', 'ret_ano', 'trades', 'acerto', 'pf', 'dd', 'h1', 'h2', 'risco_medio',
            'reduzidos', 'perdidos', 'abertos_fim', 'aloc_media', 'aloc_mediana', 'aloc_max', 'dias_caixa_cheio']
    G = R[R.teste != ''].copy(); G['Teste'] = G.teste.map(TESTES)
    order = {e: i for i, e in enumerate(C.EXITS)}
    fmt = lambda X, cols: X[cols].rename(columns=ren)
    BT, _ = BM.tabela(syms, since)
    bench = BT.assign(**{c: 100 * BT[c] for c in ('soma', 'composto', 'periodo_todo')}).rename(columns={
        'ativo': 'Ativo', 'inicio': 'Dados desde', 'meses': f'Meses {MONTHS}', 'soma': f'Ação: soma dos meses {MONTHS} %',
        'composto': f'Ação: composto nos meses {MONTHS} %', 'periodo_todo': 'Ação: período todo (comprar e manter) %'})
    bt_all = BT.iloc[-1]
    notas.append(f'Benchmark (aba Benchmark, src/benchmark.py): as {len(syms)} ações com peso igual, só nos meses {MONTHS} do teste: '
                 f'soma dos retornos mensais {100 * bt_all.soma:+.1f}%, composto {100 * bt_all.composto:+.1f}%.')
    def fix(xw):
        bench.to_excel(xw, sheet_name='Benchmark', index=False)
        formatar(xw.book)
    tag = f'{RESULTS}/campanhas_carteira{BANK // 1000}k_{sz}' + ('_semreducao' if NORED else '')
    with pd.ExcelWriter(f'{tag}_gatilhos.xlsx', engine='openpyxl') as xw:
        pd.DataFrame({'Notas': [n for n in notas if not n.startswith('Meses:')] + [f'Meses: {MONTHS}.']}).to_excel(xw, sheet_name='Notas', index=False)
        for v, nome in (('ret', 'Retorno %'), ('dd', 'DD máx %'), ('trades', 'Nº de trades')):
            pv = G.pivot_table(index='Teste', columns='saida', values=v, sort=False)
            pv = pv.reindex(index=[TESTES[k] for k in TESTES], columns=C.EXITS); pv.columns = [sx(e) for e in pv.columns]
            pv.to_excel(xw, sheet_name=nome[:31])
        H = G.assign(o=G.saida.map(order)).sort_values(['teste', 'o'], key=lambda s: s.map({k: i for i, k in enumerate(TESTES)}) if s.name == 'teste' else s)
        fmt(H, ['Teste'] + base + [f'n_{k}' for k in C.KINDS] + yc).rename(columns={'Teste': 'Teste'}).to_excel(xw, sheet_name='Tabela completa', index=False)
        pa = TR[TR.teste.isin(['todos', 'todos_sem_gap'])].groupby(['teste', 'saida', 'sym']).pnl.sum().div(BANK / 100).unstack('sym')
        pa = pa.reindex(pd.MultiIndex.from_product([['todos', 'todos_sem_gap'], C.EXITS])).rename(index=TESTES, level=0).rename(index=sx, level=1)
        pa.index.names = ['Teste', 'Saída']; pa.to_excel(xw, sheet_name='Retorno % por ativo')
        TR.assign(teste=TR.teste.map(TESTES), gatilho=TR.gatilho.map(NM)).drop(columns='sizing').rename(columns={
            'teste': 'Teste', 'saida': 'Saída', 'sym': 'Ativo', 'gatilho': 'Gatilho', 'edate': 'Entrada', 'xdate': 'Saída (data)',
            'entrada': 'Preço entrada', 'stop': 'Stop', 'saida_px': 'Preço saída', 'qtd': 'Qtd', 'pnl': 'Resultado USD',
            'valor': 'Valor posição USD', 'reduzido': 'Reduzido'}).to_excel(xw, sheet_name='Trades', index=False)
        fix(xw)
    S = R.sort_values('ret', ascending=False)
    with pd.ExcelWriter(f'{tag}_otimizacao.xlsx', engine='openpyxl') as xw:
        pd.DataFrame({'Notas': notas}).to_excel(xw, sheet_name='Notas', index=False)
        fmt(S.groupby('saida', sort=False).head(1), base + yc).to_excel(xw, sheet_name='Melhor por saída', index=False)
        fmt(S[~S.gatilhos.str.contains('gap')].groupby('saida', sort=False).head(1), base + yc).to_excel(xw, sheet_name='Melhor sem gap por saída', index=False)
        fmt(S.groupby('saida', sort=False).head(4), base + yc).to_excel(xw, sheet_name='Top 4 por saída', index=False)
        fmt(S, base + [f'n_{k}' for k in C.KINDS] + yc).to_excel(xw, sheet_name='Todas as combinações', index=False)
        fix(xw)
    R.drop(columns=['Gatilhos', 'Saída (nome)']).to_csv(f'{tag}_combos.csv', index=False)
    TR.to_csv(f'{tag}_trades.csv', index=False)
    print(f'{tag}_gatilhos.xlsx', f'{tag}_otimizacao.xlsx')

if __name__ == '__main__':
    a = sys.argv[1:]; since = pd.Timestamp('2020-01-01').date()
    if a[:1] == ['--desde']: since = pd.Timestamp(a[1]).date(); a = a[2:]
    syms = a or SYMS.split()
    with ProcessPoolExecutor() as ex:
        P = list(ex.map(prep, [(s.replace('.', '_'), since) for s in syms]))
    P = [(sym.replace('_', '.'), st, dates, out) for sym, st, dates, out in P]
    rows, trades = [], []
    with ProcessPoolExecutor(initializer=_init, initargs=(P,)) as ex:
        for r, t in ex.map(job, C.EXITS): rows += r; trades += t
    R = pd.DataFrame(rows)
    TR = pd.DataFrame(trades, columns=['sizing', 'teste', 'saida', 'sym', 'gatilho', 'edate', 'xdate', 'entrada', 'stop', 'saida_px',
                                       'qtd', 'pnl', 'valor', 'reduzido'])
    for sz in SIZING: planilhas(R, TR, sz, since, syms)
    print(f'meses: {MONTHS} | ativos: {len(syms)} | desde {since}')
