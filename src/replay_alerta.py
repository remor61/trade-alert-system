"""Teste do scan ao vivo (src/alerta.py) contra o backtest da carteira (src/carteira.py), pregão a pregão.

Para cada pregão t do período, grava os dados cortados em t numa pasta temporária, roda alerta.scan('pos') como se fosse
aquele dia e simula o usuário seguindo o scan:
  1. no pregão t executa as ordens do scan de t-1: compra stop atingida (máxima >= gatilho; gap só se abrir abaixo da
     mínima de t-1; Inside e Trap MM50 canceladas se perdem a mínima do sinal antes, pelo 5 min), preço = max(abertura, gatilho), quantidade = a do scan limitada pelo caixa (alerta.caixa) na hora;
     entre ações, a ordem da lista do pool; na mesma ação, a de menor preço; registra com alerta.registra_compra;
  2. stops e vendas stop por sinal do scan de t-1 (corretora; as vendas do dia são registradas depois das compras do dia, então o caixa delas só vale amanhã,
     como no backtest): no dia da entrada, a convenção do backtest (src/campanhas.sim: diário; gap com a ordem das barras
     de 5 min da IBKR); depois, vale o mais alto entre o stop, a venda stop do scan e, se abrir
     acima da máxima da véspera, a do gap: abertura <= preço sai no fechamento, mínima <= preço sai nele (como campanhas.sim_after);
  3. roda o scan de t: vende no fechamento de t as posições com 260 pregões, roda o
     scan de novo se vendeu (a ação fica livre para ordens novas) e guarda as ordens para t+1.
Meses (--meses, padrão D): D só aceita entradas nos meses D; ALL em todos (é só um teste do código, não serve para
escolher regras). O backtest roda em outro processo (MONTHS igual, os mesmos gatilhos, saída, sizing e banca de
src/alerta.py, desde o mesmo dia) e os trades são comparados um a um.
uso: python src/replay_alerta.py [--meses D|ALL] [--qtd-executado] [--desde AAAA-MM-DD] [--ate AAAA-MM-DD]   (padrão: os últimos 2 anos de dados)
saída: results/replay_alerta_trades.csv e o resumo na tela"""
import os, sys, shutil, tempfile, subprocess, json, datetime as dt
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import pandas as pd, numpy as np

REAL = os.environ.get('DATA_ROOT', os.path.join(os.path.dirname(here), 'data'))
REAL_RES = os.environ.get('RESULTS', os.path.join(os.path.dirname(here), 'results'))

QTD_EXEC = '--qtd-executado' in sys.argv   # abriu acima do gatilho: refaz a quantidade pelo preço da abertura (só bate com CARTEIRA_QTD=executado)
MESES = sys.argv[sys.argv.index('--meses') + 1] if '--meses' in sys.argv else 'D'

def backtest(desde):
    """trades da carteira (meses D) num processo separado"""
    import alerta as A   # já importado por main() com DATA_ROOT apontando para a pasta temporária
    COMBO, SAIDA, SZ, BANCA = A.KINDS, A.SAIDA, (A.RISCO, A.RLO, A.RHI), A.BANCA
    code = f"""
import sys, json; sys.path.insert(0, {here!r})
import pandas as pd, carteira as K, campanhas as C
K.SIZING = {{'risco90': {SZ!r}}}; K.BANK = {BANCA!r}
since = pd.Timestamp({str(desde)!r}).date()
P = [K.prep((s.replace('.', '_'), since)) for s in K.SYMS.split()]
P = [(s.replace('_', '.'), st, dates, out) for s, st, dates, out in P]
T, cnt = K.carteira({COMBO!r}, {SAIDA!r}, 'risco90', P)
print(json.dumps(dict(T=[[str(x) if not isinstance(x, (int, float)) else x for x in t] for t in T], cnt=cnt)))
"""
    env = dict(os.environ, MONTHS=MESES, DATA_ROOT=REAL, RESULTS=REAL_RES)
    r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, cwd=here)
    if r.returncode: raise RuntimeError(r.stderr[-3000:])
    o = json.loads(r.stdout.strip().splitlines()[-1])
    T = pd.DataFrame(o['T'], columns=['sym', 'gatilho', 'edate', 'xdate', 'entrada', 'stop', 'saida', 'qtd', 'pnl', 'valor', 'reduzido'])
    return T, o['cnt']

def main():
    a = sys.argv[1:]
    tmp = tempfile.mkdtemp(prefix='replay_'); TD, TR = os.path.join(tmp, 'data'), os.path.join(tmp, 'results')
    os.makedirs(TD); shutil.copytree(os.path.join(REAL_RES, 'lens'), os.path.join(TR, 'lens'))
    os.environ.update(DATA_ROOT=TD, RESULTS=TR, MONTHS='ALL')
    import alerta as A, pool as PL, campanhas as C
    from split import is_dev
    syms = PL.SYMS.split()
    full = {s: pd.read_csv(os.path.join(REAL, s.replace('.', '_'), 'd.csv')) for s in syms}
    for s in syms:
        full[s]['date'] = pd.to_datetime(full[s].t, unit='s').dt.date
        os.makedirs(os.path.join(TD, s.replace('.', '_')))
    dias = list(full['AAPL'].date)
    ate = pd.Timestamp(a[a.index('--ate') + 1]).date() if '--ate' in a else dias[-1]
    desde = pd.Timestamp(a[a.index('--desde') + 1]).date() if '--desde' in a else ate - dt.timedelta(days=730)
    dias = [d for d in dias if desde <= d <= ate]
    print(f'meses {MESES} | replay de {dias[0]} a {dias[-1]} ({len(dias)} pregões)', flush=True)
    # dados completos (preços do dia para a "corretora" e a convenção do stop no dia da entrada, com o 5 min da IBKR)
    C.DATA_ROOT = REAL
    D = {}
    for s in syms:
        df = full[s].drop(columns='date').copy(); df.attrs['sym'] = s.replace('.', '_'); D[s] = C.prep(df)
    C.DATA_ROOT = TD
    ix = {s: {d: i for i, d in enumerate(D[s]['date'])} for s in syms}
    dev = (lambda d: True) if MESES == 'ALL' else (lambda d: bool(is_dev(np.array([d]))[0]))
    ordens, abertas, log = [], {}, []   # abertas: sym -> (e, stop)
    def escreve(t):
        for s in syms:
            f = full[s]; f[f.date <= t].drop(columns='date').to_csv(os.path.join(TD, s.replace('.', '_'), 'd.csv'), index=False)
    # scan do pregão anterior ao início (só ordens)
    t0 = max(d for d in full['AAPL'].date if d < dias[0])
    escreve(t0); ordens = A.scan('pos', agora=dt.datetime.combine(t0, dt.time(16, 30), A.NY), quieto=True)['ordens']; vendas = {}
    for n, t in enumerate(dias):
        # 1. ordens do scan de ontem
        hits = {}
        for sym, kind, px, st, q, q2, cond, canc in ordens:
            if sym in abertas or not dev(t): continue
            d = D[sym]; e = ix[sym].get(t)
            if e is None: continue
            o, h, l = d['o'][e], d['h'][e], d['l'][e]
            if h < px or (kind == 'gap' and not o < px - 0.01): continue
            B = d['h1'].get(t); hk = None   # 5 min: barra da entrada e, menos no gap, ordem cancelada (perdeu a mínima antes)
            if B is not None and (r := C.entry_1h(B, px)) is not None: hk = r[0]
            if kind != 'gap':
                hk, fora = C.ordem_cancelada(d, e, px, canc, B, hk)
                if fora: continue
            fill = max(o, px)
            hits.setdefault(sym, []).append((fill, C.KINDS.index(kind), kind, px, st, q, hk))
        no_dia = []   # stops no dia da entrada: registrados depois de todas as compras do dia (o caixa só volta amanhã)
        for sym in [s for s in syms if s in hits]:
            fill, _, kind, px, st, q, hk = min(hits[sym], key=lambda x: x[:2])
            if st >= fill: continue
            if QTD_EXEC: q = A.qtd(fill, st, 0)[0]   # quantidade recalculada pelo preço executado (como o backtest)
            livre = A.caixa()[0]; qq = min(q, int(livre // fill))
            if qq < 1: log.append(dict(sym=sym, data=t, evento='sem caixa', gatilho=kind)); continue
            A.registra_compra(sym, qq, fill, st, kind, str(t))
            d = D[sym]; e = ix[sym][t]
            x = C.sim(d, e, fill, st, None, A.SAIDA, {}, hk, kind != 'gap')
            abertas[sym] = (e, st, q != qq)
            if x is not None and x[0] == e: no_dia.append((sym, float(x[1])))
        for sym, px in no_dia: A.registra_venda(sym, px, str(t), 'stop no dia'); abertas.pop(sym)
        # 2. stops dos dias seguintes
        for sym, (e, st, _) in list(abertas.items()):
            d = D[sym]; j = ix[sym].get(t)
            if j is None or j <= e: continue
            g, hi, g_gap = vendas[sym]   # ordem de venda do scan de t-1
            down = max([st] + ([g] if g is not None else []) + ([g_gap] if d['o'][j] > hi else [])); mot = 'stop' if down == st else 'sinal'
            if d['o'][j] <= down: A.registra_venda(sym, float(d['c'][j]), str(t), mot + ' (abriu abaixo)'); abertas.pop(sym)
            elif d['l'][j] <= down: A.registra_venda(sym, float(down), str(t), mot); abertas.pop(sym)
        # 3. scan depois do fechamento
        escreve(t)
        R = A.scan('pos', agora=dt.datetime.combine(t, dt.time(16, 30), A.NY), quieto=True)
        vendeu = False
        for sym in R['saidas']:
            if sym in abertas: A.registra_venda(sym, float(D[sym]['c'][ix[sym][t]]), str(t), 'tempo'); abertas.pop(sym); vendeu = True
        if vendeu:   # o usuário vende no fechamento (scan 'fim') e o scan depois do fechamento já vê a ação livre
            R = A.scan('pos', agora=dt.datetime.combine(t, dt.time(16, 30), A.NY), quieto=True)
        ordens, vendas = R['ordens'], R['vendas']
        if n % 20 == 0: print(f'{t} caixa {R["livre"]:,.0f} abertas {sorted(abertas)} pool {R["pool"]}', flush=True)
    T = A.le(A.TRD, A.TCOLS); P = A.le(A.POS, A.PCOLS)
    T.to_csv(os.path.join(REAL_RES, 'replay_alerta_trades.csv'), index=False)
    P.to_csv(os.path.join(REAL_RES, 'replay_alerta_abertas.csv'), index=False)
    compara(T, P, dias[0], dias[-1], log)
    shutil.rmtree(tmp)

def compara(T, P, d0, d1, log=()):
    # comparação
    B, cnt = backtest(d0)
    B = B[B.edate.map(lambda x: pd.Timestamp(x).date()) <= d1]
    B['k'] = B.sym + ' ' + B.edate.astype(str); T['k'] = T.sym + ' ' + T.data.astype(str)
    m = B.merge(T, on='k', how='outer', suffixes=('_bt', '_rp'), indicator=True)
    so_bt = m[m._merge == 'left_only']; so_rp = m[m._merge == 'right_only']; ambos = m[m._merge == 'both'].copy()
    for c_bt, c_rp in (('gatilho_bt', 'gatilho_rp'), ('entrada_bt', 'entrada_rp'), ('stop_bt', 'stop_rp'), ('qtd_bt', 'qtd_rp'),
                       ('xdate', 'data_saida'), ('saida_bt', 'saida_rp'), ('pnl_bt', 'pnl_rp')):
        a_, b_ = ambos[c_bt], ambos[c_rp]
        if not (pd.api.types.is_numeric_dtype(a_) and pd.api.types.is_numeric_dtype(b_)): ambos['dif_' + c_bt[:-3]] = a_.astype(str) != b_.astype(str)
        else: ambos['dif_' + c_bt[:-3]] = (a_.astype(float) - b_.astype(float)).abs() > 0.011
    difs = [c for c in ambos.columns if c.startswith('dif_')]
    ruins = ambos[ambos[difs].any(axis=1)]
    print(f'\nbacktest: {len(B)} trades fechados ({cnt}) | replay do scan: {len(T)} fechados, {len(P)} abertos no fim')
    print(f'iguais: {len(ambos) - len(ruins)} | com diferença: {len(ruins)} | só no backtest: {len(so_bt)} | só no replay: {len(so_rp)}')
    print(f'resultado: backtest {B.pnl.sum():+,.2f} USD | replay {T.pnl.sum():+,.2f} USD')
    cols = ['k', 'gatilho_bt', 'gatilho_rp', 'entrada_bt', 'entrada_rp', 'stop_bt', 'stop_rp', 'qtd_bt', 'qtd_rp', 'xdate', 'data_saida', 'saida_bt', 'saida_rp']
    if len(ruins): print('\ncom diferença:\n' + ruins[cols + difs].to_string(index=False))
    if len(so_bt): print('\nsó no backtest:\n' + so_bt[['k', 'gatilho_bt', 'entrada_bt', 'stop_bt', 'qtd_bt', 'xdate', 'saida_bt']].to_string(index=False))
    if len(so_rp): print('\nsó no replay:\n' + so_rp[['k', 'gatilho_rp', 'entrada_rp', 'stop_rp', 'qtd_rp', 'data_saida', 'saida_rp', 'motivo']].to_string(index=False))
    if len(P): print('\nabertas no fim do replay:\n' + P.to_string(index=False))
    if log: print('\neventos:\n' + pd.DataFrame(log).to_string(index=False))

if __name__ == '__main__':
    if '--so-comparar' in sys.argv:   # refaz só a comparação com os arquivos do último replay
        T = pd.read_csv(os.path.join(REAL_RES, 'replay_alerta_trades.csv'))
        f = os.path.join(REAL_RES, 'replay_alerta_abertas.csv'); P = pd.read_csv(f) if os.path.exists(f) else pd.DataFrame()
        a = sys.argv; compara(T, P, pd.Timestamp(a[a.index('--desde') + 1]).date(), pd.Timestamp(a[a.index('--ate') + 1]).date())
    else: main()
