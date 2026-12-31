"""Dados do painel web (web/): um JSON só leitura com a carteira real, o pool, as ordens do scan e o backtest.

Dois arquivos em RESULTS (no repositório privado de dados):
  painel.json           gravado pelo scan (src/alerta.py chama grava() no fim de cada scan): carteira real, curva diária do
                        patrimônio, posições, trades, estatísticas, pool, as 34 ações e as ordens do próximo pregão.
                        Junta dentro dele o painel_backtest.json, se existir.
  painel_backtest.json  backtest do setup da carteira real desde 11/11/2011 (carteira.py, mesmo sizing e banca do scan).
                        Roda no computador local, que tem as barras de 5 min da IBKR (INTRA_ROOT); o repositório de dados
                        não tem, e sem elas o gap segue a convenção diária e o resultado muda:
                        DATA_ROOT=../trade-alert-dados/data RESULTS=../trade-alert-dados/results LENS_PATH=../trade-alert-dados/LENS \\
                        INTRA_ROOT=data python src/painel.py backtest
O site só lê este JSON: não há nada nele que envie ordens ou grave dados.
uso: python src/painel.py backtest | refaz | (nada)   (refaz: depois de registrar uma operação, com os preços do último scan; sem nada, refaz o painel.json rodando um scan pos quieto)"""
import os, sys, json, math, datetime as dt
os.environ.setdefault('MONTHS', 'ALL')
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import numpy as np, pandas as pd
from config import RESULTS

ARQ, ARQ_BT = os.path.join(RESULTS, 'painel.json'), os.path.join(RESULTS, 'painel_backtest.json')
DESDE_BT = dt.date(2011, 11, 11)

REGRAS = [
    ('Gatilhos', 'Inside, Trap MM50 e Gap de compra; compra stop 0,01 acima do gatilho.'),
    ('Filtro', 'MM50 diária subindo e LENS fora de baixa no último fechamento.'),
    ('Cancelamento', 'Inside e Trap MM50: a compra é cancelada se o preço perde a mínima do candle do sinal antes do gatilho (também se abrir abaixo dela). O gap não muda.'),
    ('Stop', 'Mínima do candle de referência com folga de 0,14 da amplitude; no gap, entrada − 1%. Stop pulado sai no fechamento.'),
    ('Saída', 'Por sinal: qualquer gatilho de venda espelhado formado desde a entrada vira uma venda stop 0,01 abaixo da mínima desse candle, válida no pregão seguinte. Se abrir acima da máxima da véspera, a venda stop sobe para essa máxima − 0,01. Saída por tempo em 260 pregões.'),
    ('Sizing', 'Risco de 70 USD por trade (59,5–80,5); quantidade = risco ÷ (entrada − stop), limitada pelo caixa livre e por 10.000 USD de posição.'),
    ('Banca', '5.000 USD, sem alavancagem e sem juros compostos. Caixa livre = banca + realizado − valor das posições abertas.'),
    ('Pool', '5 ações ativas entre 34. Sai: LENS em baixa e 3 fechamentos seguidos abaixo da MM50. Entra: MM50 subindo, preço acima da MM50 e LENS em alta; entre as candidatas, a de maior alta da MM50 em 4 semanas.'),
    ('Scans', 'Na nuvem, de segunda a sexta: Pré 7:50, Fim 15:30 e Pós 16:30 (Nova York). E-mail a cada scan.'),
]
HISTORICO = [
    ('2026-12-14', 'Manhã: SSI + Trap MM50 + Gap, risco 90, banca 10.000. Tarde: BVI + SSI + Trap MM50 + Gap, risco 40, banca 5.000.'),
    ('2026-12-15', 'Inside + Trap MM50 + Gap, risco 70, saída por sinal, banca 5.000.'),
    ('2026-12-17', 'Cancelamento da compra se perder a mínima do sinal antes do gatilho; 5 min em todos os gatilhos no backtest.'),
]

def _f(x):
    x = float(x); return None if math.isnan(x) or math.isinf(x) else round(x, 4)

def estat(pnl, banca):
    """estatísticas de uma lista de resultados em USD (na ordem das saídas)"""
    p = np.asarray(pnl, float)
    if not len(p): return dict(n=0)
    g, l = p[p > 0], p[p <= 0]
    c = np.cumsum(p); dd = float((np.maximum.accumulate(np.r_[0, c])[1:] - c).max())   # como carteira.py: queda do realizado, % da banca
    return dict(n=int(len(p)), acerto=_f(len(g) / len(p)), total=_f(p.sum()), retorno=_f(p.sum() / banca),
                medio=_f(p.mean()), ganho_medio=_f(g.mean()) if len(g) else None, perda_media=_f(l.mean()) if len(l) else None,
                rr=_f(g.mean() / -l.mean()) if len(g) and len(l) and l.mean() < 0 else None,
                pf=_f(g.sum() / -l.sum()) if len(l) and l.sum() < 0 else None,
                dd=_f(dd / banca), melhor=_f(p.max()), pior=_f(p.min()))

# ---------- backtest (local, com o 5 min) ----------
def backtest():
    import alerta as A, carteira as K
    K.SIZING = {'real': (A.RISCO, A.RLO, A.RHI)}; K.BANK = A.BANCA
    P = [K.prep((s.replace('.', '_'), DESDE_BT)) for s in K.SYMS.split()]
    P = [(s.replace('_', '.'), st, d, o) for s, st, d, o in P]
    T, cnt = K.carteira(A.KINDS, A.SAIDA, 'real', P)
    cols = ['sym', 'gatilho', 'entrada_data', 'saida_data', 'entrada', 'stop', 'saida', 'qtd', 'pnl', 'valor', 'reduzido']
    df = pd.DataFrame(T, columns=cols).sort_values(['saida_data', 'entrada_data']).reset_index(drop=True)
    eq = df.groupby('saida_data').pnl.sum().cumsum() + A.BANCA
    anos = df.groupby(pd.to_datetime(df.saida_data).dt.year).pnl.agg(['sum', 'count'])
    por_g = {A.NOME[g]: estat(x.pnl, A.BANCA) for g, x in df.groupby('gatilho')}
    por_acao = {s: dict(n=int(len(x)), total=_f(x.pnl.sum())) for s, x in df.groupby('sym')}
    import benchmark as B
    bm = None
    try:   # as 34 ações com peso igual, compradas e mantidas: soma dos retornos mensais (sem juros compostos, como a banca)
        tab, M = B.tabela(K.SYMS.split(), DESDE_BT)
        m = M.mean(axis=1, skipna=True).cumsum()
        bm = dict(curva=[[str(pd.Timestamp(d).date()), _f(A.BANCA * (1 + v))] for d, v in m.items()],
                  soma=_f(m.iloc[-1]), por_acao={r.ativo: _f(r.soma) for r in tab.itertuples()})
    except Exception as e:
        print('benchmark:', type(e).__name__, e)
    out = dict(gerado=dt.datetime.now().isoformat(timespec='seconds'), desde=str(DESDE_BT),
               intra=bool(os.environ.get('INTRA_ROOT')), banca=A.BANCA, risco=A.RISCO, saida=A.SAIDA,
               setup=' + '.join(A.NOME[k] for k in A.KINDS), contagem={k: int(v) for k, v in cnt.items()},
               stats=estat(df.pnl, A.BANCA),
               curva=[[str(d), _f(v)] for d, v in eq.items()],
               anos=[dict(ano=int(a), pnl=_f(r['sum']), n=int(r['count']), pct=_f(r['sum'] / A.BANCA)) for a, r in anos.iterrows()],
               por_gatilho=por_g, por_acao=por_acao,
               ultimos=[dict(sym=r.sym, gatilho=A.NOME[r.gatilho], entrada_data=str(r.entrada_data), saida_data=str(r.saida_data),
                             entrada=_f(r.entrada), saida=_f(r.saida), qtd=int(r.qtd), pnl=_f(r.pnl))
                        for r in df.tail(60).itertuples()],
               benchmark=bm)
    json.dump(out, open(ARQ_BT, 'w'), ensure_ascii=False)
    s = out['stats']
    print(f"backtest {out['setup']} desde {DESDE_BT}: {s['n']} trades, {100 * s['retorno']:+.0f}%, DD {100 * s['dd']:.0f}%, "
          f"acerto {100 * s['acerto']:.0f}% (5 min: {'sim' if out['intra'] else 'NÃO'}) -> {ARQ_BT}")

# ---------- painel (cada scan) ----------
def _serie(D, s, n=40):
    df = D[s].tail(n); return [_f(x) for x in df.c.values]

def curva_real(D, P, T, ult, inicio, banca):
    """patrimônio diário: banca + realizado até o dia + posições abertas a mercado no fechamento"""
    datas = sorted({d for df in D.values() for d in df.date if inicio <= d <= ult})
    out = []
    for d in datas:
        v = banca
        for _, t in T.iterrows():
            de, ds = pd.Timestamp(t.data).date(), pd.Timestamp(t.data_saida).date()
            if ds <= d: v += float(t.pnl)
            elif de <= d: v += _mtm(D, t.sym, d, t.entrada, t.qtd)
        for _, p in P.iterrows():
            if pd.Timestamp(p.data).date() <= d: v += _mtm(D, p.sym, d, p.entrada, p.qtd)
        out.append([str(d), _f(v)])
    return out

def _mtm(D, sym, d, entrada, qtd):
    c = D[sym][D[sym].date <= d].c
    return float(qtd) * (float(c.iloc[-1]) - float(entrada)) if len(c) else 0.0

def grava(ctx, D, ev, PM):
    import alerta as A
    P, T = A.le(A.POS, A.PCOLS), A.le(A.TRD, A.TCOLS)
    ult, fech = ctx['ult'], ctx['fech']
    for p in ctx['posicoes']:   # comprada depois do último candle dos dados: vale o preço pago até o próximo scan
        if pd.Timestamp(p['data']).date() > ult: p.update(ultimo=p['entrada'], pregoes=0, novo=True)
    real = float(T.pnl.astype(float).sum()) if len(T) else 0.0
    em_pos = float((P.entrada.astype(float) * P.qtd.astype(float)).sum()) if len(P) else 0.0
    aberto = sum(p['qtd'] * (p['ultimo'] - p['entrada']) for p in ctx['posicoes'])
    curva = curva_real(D, P, T, ult, A.INICIO, A.BANCA)
    pat = A.BANCA + real + aberto
    ops = [pd.Timestamp(x).date() for x in [*P.data, *T.data, *T.data_saida]]
    if ops and max(ops) > ult: curva.append([str(max(ops)), _f(pat)])   # operação de hoje, antes de haver candle de hoje
    pico = max([A.BANCA] + [v for _, v in curva])
    trades = [dict(sym=t.sym, gatilho=A.NOME.get(t.gatilho, t.gatilho), data=str(t.data), entrada=_f(t.entrada), stop=_f(t.stop),
                   qtd=int(t.qtd), data_saida=str(t.data_saida), saida=_f(t.saida),
                   motivo=t.motivo if isinstance(t.motivo, str) else '', pnl=_f(t.pnl),
                   risco=_f(float(t.qtd) * (float(t.entrada) - float(t.stop))),
                   dias=int(np.busday_count(pd.Timestamp(t.data).date(), pd.Timestamp(t.data_saida).date())))
              for _, t in T.iterrows()]
    por_g = {}
    for t in trades: por_g.setdefault(t['gatilho'], []).append(t['pnl'])
    syms = list(D)
    todas = A.cotacoes(syms, D, fech)
    pool = set(ctx['pool']); abertas = {p['sym'] for p in ctx['posicoes']}
    for x in todas:
        df = D[x['sym']][D[x['sym']].date <= fech]; c = df.c
        mm = c.rolling(50).mean()
        x.update(pool=x['sym'] in pool, aberta=x['sym'] in abertas, serie=_serie(D, x['sym']),
                 mm50=_f(mm.iloc[-1]), mm50_4s=_f(mm.iloc[-1] / mm.iloc[-21] - 1) if len(mm) > 21 else None,
                 acima=bool(c.iloc[-1] > mm.iloc[-1]), ultimo=_f(x['ultimo']), dia=_f(x['dia']))
    desde = {}
    for d, a, t, m in ev:   # desde quando cada ação do pool atual está nele
        if t == 'entra': desde[a] = (str(d), m)
    pool_det = [dict(sym=s, desde=desde.get(s, (None, ''))[0], motivo=desde.get(s, (None, ''))[1]) for s in ctx['pool']]
    eventos = [dict(data=str(d), sym=a, evento=t, motivo=m) for d, a, t, m in ev][-60:][::-1]
    out = dict(
        gerado=dt.datetime.now(A.NY).isoformat(timespec='seconds'), momento=ctx['momento'],
        scan=ctx['agora'].isoformat(timespec='minutes'), ult=str(ult), fech=str(fech), parcial=ctx['parcial'], atras=ctx['atras'],
        config=dict(setup=' + '.join(A.NOME[k] for k in A.KINDS), risco=A.RISCO, risco_faixa=[A.RLO, A.RHI], saida=A.SAIDA,
                    banca=A.BANCA, inicio=str(A.INICIO), pool_n=5, universo=len(syms), regras=REGRAS, historico=HISTORICO),
        caixa=dict(banca=A.BANCA, realizado=_f(real), em_posicoes=_f(em_pos), livre=_f(ctx['livre']), aberto=_f(aberto),
                   patrimonio=_f(pat), retorno=_f((pat - A.BANCA) / A.BANCA), dd=_f(max(0.0, (pico - pat) / pico)),
                   risco_aberto=_f(sum(p['qtd'] * max(0.0, p['entrada'] - p['stop']) for p in ctx['posicoes']))),
        curva=curva, posicoes=[{k: (_f(v) if isinstance(v, float) else v) for k, v in p.items()} | dict(serie=_serie(D, p['sym']))
                                for p in ctx['posicoes']],
        ordens=[{k: (_f(v) if isinstance(v, (float, np.floating)) else v) for k, v in o.items()} for o in ctx['ordens']],
        trades=trades[::-1], stats=estat([t['pnl'] for t in trades], A.BANCA),
        por_gatilho={g: estat(v, A.BANCA) for g, v in por_g.items()},
        pool=dict(atual=pool_det, eventos=eventos, provisorio=ctx.get('pool_prov')), acoes=todas,
        dia=_dia(ctx.get('dia')), robo=_dia(ctx.get('robo')))
    if os.path.exists(ARQ_BT): out['backtest'] = json.load(open(ARQ_BT))
    tmp = ARQ + '.tmp'; json.dump(out, open(tmp, 'w'), ensure_ascii=False, default=str); os.replace(tmp, ARQ)
    print(f'PAINEL: {ARQ}')

def refaz():
    """refaz o painel.json depois de registrar uma compra ou venda, com o momento e a hora do último scan: preços, LENS, pool
    e ordens saem dos mesmos dados e só a carteira muda. Não roda um scan novo: entre o fechamento e o scan pos o candle do
    dia ainda é o parcial, e um scan com a hora de agora o gravaria no cache do LENS como fechado"""
    import alerta as A
    v = json.load(open(ARQ))
    A.scan(v['momento'], dt.datetime.fromisoformat(v['scan']), painel_so=True)
    n = json.load(open(ARQ))
    if n['gerado'] == v['gerado']: sys.exit('PAINEL: não foi refeito (o registro está salvo)')
    c = n['caixa']
    print(f"site: {len(n['posicoes'])} abertas ({', '.join(p['sym'] for p in n['posicoes']) or 'nenhuma'}), {len(n['trades'])} encerradas, "
          f"patrimônio {c['patrimonio']:,.2f}, caixa livre {c['livre']:,.2f}")

def _dia(d):
    return json.loads(json.dumps(d, default=str)) if d else None

if __name__ == '__main__':
    if sys.argv[1:2] == ['backtest']: backtest()
    elif sys.argv[1:2] == ['refaz']: refaz()
    else:
        import alerta as A
        A.scan(sys.argv[sys.argv.index('--momento') + 1] if '--momento' in sys.argv else A.momento_padrao(), painel_so=True)
