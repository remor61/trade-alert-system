"""Prioridade do gap na carteira 10k (estudo de 09/12/2026), para A = SSI + Gap r110 e B = 123 + Trap + Gap r120 (stoch95_14).
Regras testadas (as entradas e saídas dos trades não mudam, só quais a carteira aceita e com quantas ações):
  reserva X   - entradas que não são gap só usam o caixa acima de X USD (o gap usa o caixa todo);
  max N       - no máximo N posições abertas que não são gap ao mesmo tempo;
  gap 1o      - no mesmo pregão, gaps entram antes dos outros gatilhos (hoje: ordem alfabética dos ativos);
  combinações dessas.
Usa os eventos de src/alternancia/base.py (rode antes MONTHS=D/R/ALL python src/alternancia/base.py).
uso: python src/alternancia/gap_prioridade.py   (grava results/alternancia/gap_prioridade.pkl e a planilha)"""
import os, sys, heapq, itertools, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import RESULTS
S = os.path.join(RESULTS, 'alternancia')

def sim(ev, setup, reserva=0.0, maxng=99, gap1=False, diag=False):
    """carteira 10k com redução; setup 'A' ou 'B'"""
    if gap1:
        ev = ev.assign(_g=(ev.kind != 'gap')).sort_values(['day', '_g', 'a'], kind='stable')
    ok = np.isin(ev.kind.values, ['ssi', 'gap'] if setup == 'A' else ['123', 'trap', 'gap'])
    day, a, e, px, xb, xp, xday = (ev[c].values for c in ('day', 'a', 'e', 'px', 'xb', 'xp', 'xday'))
    qq = ev['q110' if setup == 'A' else 'q120'].values; kind, pool, p100 = ev.kind.values, ev.pool.values, ev.pnl100.values
    isg = kind == 'gap'
    cash, opn, free, blocked, T, ng = 10000.0, [], {}, set(), [], 0
    lost = dict(gap_perdido=0, gap_reduzido=0, gap_perdido_pnl=0.0, outro_perdido=0)
    for i in range(len(ev)):
        ai = a[i]
        if not ok[i] or not pool[i] or ai in blocked or e[i] <= free.get(ai, -1): continue
        while opn and opn[0][0] < day[i]:
            _, v, pl, g = heapq.heappop(opn); cash += v + pl; ng -= (not g)
        if isg[i]: mx = int(cash // px[i])
        else:
            if ng >= maxng: lost['outro_perdido'] += 1; continue
            mx = int(max(cash - reserva, 0) // px[i])
        q = qq[i]
        if mx < 1:
            if isg[i]: lost['gap_perdido'] += 1; lost['gap_perdido_pnl'] += p100[i] * (1.1 if setup == 'A' else 1.2)
            else: lost['outro_perdido'] += 1
            continue
        if isg[i] and q > mx: lost['gap_reduzido'] += 1
        q = min(q, mx)
        if xb[i] is None or xb[i] != xb[i]: blocked.add(ai); cash -= q * px[i]; continue
        pl = q * (xp[i] - px[i]); free[ai] = int(xb[i]); cash -= q * px[i]; ng += (not isg[i])
        heapq.heappush(opn, (xday[i], q * px[i], pl, isg[i]))
        T.append((xday[i], pl, kind[i]))
    T.sort(key=lambda t: t[0]); p = np.array([t[1] for t in T]); c = np.cumsum(p)
    k = np.array([t[2] for t in T])
    out = dict(ret=p.sum() / 100, dd=float((np.maximum.accumulate(np.r_[0, c])[1:] - c).max()) / 100, n=len(p),
               gap=p[k == 'gap'].sum() / 100, outros=p[k != 'gap'].sum() / 100, n_gap=int((k == 'gap').sum()))
    if diag: out |= lost | dict(gap_perdido_pnl=lost['gap_perdido_pnl'] / 100)
    yr = np.array([t[0].year for t in T])
    for y in range(2012, 2027):
        q = p[yr == y]; cq = np.cumsum(q)
        out[f'r{y}'] = q.sum() / 100; out[f'dd{y}'] = float((np.maximum.accumulate(np.r_[0, cq])[1:] - cq).max()) / 100 if len(q) else 0.0
    return out

REGRAS = [('atual', {})] \
    + [(f'reserva {x}', dict(reserva=x)) for x in (1000, 2000, 3000, 4000, 5000, 6000)] \
    + [(f'max {n} não-gap', dict(maxng=n)) for n in (1, 2, 3, 4, 5)] \
    + [('gap 1o', dict(gap1=True))] \
    + [(f'reserva {x} + gap 1o', dict(reserva=x, gap1=True)) for x in (2000, 4000)] \
    + [(f'max {n} não-gap + gap 1o', dict(maxng=n, gap1=True)) for n in (2, 3)]

if __name__ == '__main__':
    EV = {m: pd.read_pickle(f'{S}/ev_{m}.pkl') for m in ('D', 'R', 'ALL')}
    rows = []
    for (nome, kw), st, m in itertools.product(REGRAS, 'AB', EV):
        rows.append(dict(regra=nome, setup=st, meses=m, **sim(EV[m], st, diag=True, **kw)))
    R = pd.DataFrame(rows); R.to_pickle(f'{S}/gap_prioridade.pkl')
    pd.set_option('display.width', 250)
    print(R.pivot_table(index='regra', columns=['setup', 'meses'], values=['ret', 'dd'], sort=False).round(0))
    print(R[R.meses == 'D'][['regra', 'setup', 'gap', 'outros', 'n_gap', 'gap_perdido', 'gap_reduzido', 'gap_perdido_pnl', 'outro_perdido']].round(0).to_string())
    # planilha
    from planilha import formatar
    NOTAS = ['Prioridade do gap na carteira 10k com redução (09/12/2026). A = SSI + Gap r110; B = 123 + Trap + Gap r120; saída stoch95_14; pool de 5; entrada 0,01 USD acima do gatilho.',
             'reserva X: entradas que não são gap só usam o caixa acima de X USD. max N não-gap: no máximo N posições abertas que não são gap. gap 1o: no mesmo pregão, gaps entram antes.',
             'Escolha só pelos meses D; R e período todo (ALL) aparecem para conferência. Retorno = lucro ÷ 10.000; DD = maior queda do lucro realizado. Por ano = ano de saída.',
             'Benchmark (ações do pool compradas e mantidas nos mesmos meses, soma): D 268%, R 199%, período todo 467%.',
             'Resultado: nenhuma regra adotada. Os gaps perdidos por falta de caixa são bloqueados por outros gaps (~80% do caixa preso em gaps) e valem pouco: em D, 0 USD (A) e 29 USD (B) por trade com risco de 100, contra 117 e 152 dos gaps aceitos.']
    W = R.pivot_table(index='regra', columns=['setup', 'meses'], values=['ret', 'dd'], sort=False)
    W.columns = [f'{s} {m} {"retorno" if v == "ret" else "DD"} %' for v, s, m in W.columns]
    W = W[[f'{s} {m} {v} %' for s in 'AB' for v in ('retorno', 'DD') for m in ('D', 'R', 'ALL')]].reset_index().rename(columns={'regra': 'Regra'})
    Dg = R[R.meses == 'D'][['regra', 'setup', 'ret', 'gap', 'outros', 'n', 'n_gap', 'gap_perdido', 'gap_reduzido', 'gap_perdido_pnl', 'outro_perdido']].rename(columns={
        'regra': 'Regra', 'setup': 'Setup', 'ret': 'Retorno %', 'gap': 'Gap %', 'outros': 'Outros gatilhos %', 'n': 'Trades', 'n_gap': 'Trades gap',
        'gap_perdido': 'Gaps perdidos (sem caixa)', 'gap_reduzido': 'Gaps reduzidos', 'gap_perdido_pnl': 'P&L dos gaps perdidos, tamanho cheio %',
        'outro_perdido': 'Outros perdidos'})
    Y = R[R.meses == 'ALL'].set_index(['regra', 'setup'])[[f'r{y}' for y in range(2012, 2027)]]
    Y.columns = [str(y) for y in range(2012, 2027)]; Y = Y.reset_index().rename(columns={'regra': 'Regra', 'setup': 'Setup'})
    with pd.ExcelWriter(f'{RESULTS}/campanhas_gap_prioridade.xlsx', engine='openpyxl') as xw:
        pd.DataFrame({'Notas': NOTAS}).to_excel(xw, sheet_name='Notas', index=False)
        W.to_excel(xw, sheet_name='Resumo', index=False)
        Dg.to_excel(xw, sheet_name='Diagnóstico (D)', index=False)
        Y.to_excel(xw, sheet_name='Período todo por ano %', index=False)
        formatar(xw.book)
    print(f'{RESULTS}/campanhas_gap_prioridade.xlsx')
