"""Robô: segue o scan à risca, em paralelo com a carteira real operada à mão. Não envia ordens a lugar nenhum: depois do
fechamento, refaz o pregão com as ordens que o scan tinha dado na véspera e com as barras de 5 min do TradingView.

Para cada pregão fechado t ainda não processado, na ordem:
  1. scan dos dados até t-1 com a carteira do robô: ordens de compra e venda de t (src/alerta.py, as mesmas regras e o mesmo caixa);
  2. compras: o diário diz quais ordens foram atingidas; o 5 min diz quando, se a mínima do sinal caiu antes (cancelada) e se o
     stop veio depois no mesmo dia (funções do backtest, src/campanhas.py). Preço = o da ordem, ou a abertura se abriu acima.
     Com mais de uma compra no dia, o caixa vai para a que aconteceu primeiro; o das vendas do dia só vale no dia seguinte;
  3. vendas das posições de antes: o nível do dia (stop, venda stop por sinal, ou a do gap de alta) pelo diário.
Uma diferença proposital para o backtest: se a ação abre no nível de venda ou abaixo, vende na abertura, como faz uma ordem stop na
corretora (o backtest vende no fechamento); o aviso do dia mostra quanto isso muda.
Se falta o 5 min de uma compra atingida, o pregão fica pendente e nada é chutado: "faltando" diz o que buscar.

Arquivos em DATA_ROOT/carteira_robo/: estado.json (início e último pregão processado), posicoes.csv e trades.csv (colunas da
carteira real), avisos.csv e ordens.csv (o que aconteceu com cada ordem do scan; daí sai o motivo de cada diferença). Barras em data/<TICKER>/m5_tv.csv.
uso: python src/robo.py avanca      importa as barras de 5 min dos logs, processa o que der e diz o que falta buscar
     python src/robo.py situacao"""
import os, sys, json, glob, shutil, tempfile, datetime as dt
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import pandas as pd, numpy as np
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York')
REAL = os.environ.get('DATA_ROOT') or os.path.join(os.path.dirname(here), 'data')
DIR = os.path.join(REAL, 'carteira_robo')
arq = lambda n: os.path.join(DIR, n)
pasta = lambda s: s.split(':')[-1].replace('.', '_')

OCOLS = ['data', 'sym', 'gatilho', 'preco', 'plano', 'estado', 'qtd', 'livre', 'cancela', 'posicoes']

def estado(): return json.load(open(arq('estado.json'))) if os.path.exists(arq('estado.json')) else None
def grava_estado(e):
    os.makedirs(DIR, exist_ok=True); tmp = arq('estado.json.tmp'); json.dump(e, open(tmp, 'w')); os.replace(tmp, arq('estado.json'))

# ---------- barras de 5 min ----------
def importa_m5():
    """respostas de mcp-tv-get-ohlcv com interval 5m nos logs do Claude Code -> data/<TICKER>/m5_tv.csv. De cada pregão, só vale
    uma resposta obtida depois do fechamento (antes disso as barras do dia estão incompletas)"""
    dec = json.JSONDecoder(); achados = []
    def anda(x, st):
        if isinstance(x, str):
            if '"bars"' not in x: return
            i = x.find('{"bars"')
            while i >= 0:
                try: j, fim = dec.raw_decode(x[i:])
                except Exception: i = x.find('{"bars"', i + 1); continue
                if j.get('interval') == '5m' and j.get('symbol'): achados.append((st, j['symbol'], j['bars']))
                i = x.find('{"bars"', i + fim)
        elif isinstance(x, dict): [anda(v, st) for v in x.values()]
        elif isinstance(x, list): [anda(v, st) for v in x]
    home = os.path.expanduser('~/.claude/projects')
    for p in glob.glob(f'{home}/**/*.jsonl', recursive=True):
        for line in open(p, errors='ignore'):
            if 'bars' not in line or '5m' not in line: continue
            try: d = json.loads(line)
            except Exception: continue
            if d.get('type') == 'user': anda(d, pd.Timestamp(d.get('timestamp', '1970-01-01')).timestamp())
    for p in glob.glob(f'{home}/**/tool-results/*.txt', recursive=True): anda(open(p, errors='ignore').read(), os.path.getmtime(p))
    novas = {}
    for st, sym, b in sorted(achados, key=lambda x: x[0]):
        if not isinstance(b, dict) or not b.get('t') or not os.path.exists(os.path.join(REAL, pasta(sym), 'd.csv')): continue
        for r in zip(b['t'], b['o'], b['h'], b['l'], b['c'], b['v']):
            dia = dt.datetime.fromtimestamp(r[0], NY).date()
            if st >= dt.datetime.combine(dia, dt.time(16, 0), NY).timestamp(): novas.setdefault(pasta(sym), {})[int(r[0])] = r
    for s, R in novas.items():
        f = os.path.join(REAL, s, 'm5_tv.csv')
        if os.path.exists(f): R = {**{int(r[0]): tuple(r) for r in pd.read_csv(f).itertuples(index=False)}, **R}
        pd.DataFrame([R[t] for t in sorted(R)], columns=list('tohlcv')).to_csv(f, index=False)
    return novas

def lote_do_fechamento(dia):
    """True se há nos logs um lote de cotações obtido depois do fechamento de `dia`. Sem ele, o diário do dia pode ser o parcial do scan 'fim'"""
    corte = dt.datetime.combine(dia, dt.time(16, 0), NY).timestamp(); home = os.path.expanduser('~/.claude/projects')
    for p in glob.glob(f'{home}/**/*.jsonl', recursive=True):
        if os.path.getmtime(p) < corte: continue
        for line in open(p, errors='ignore'):
            if 'missing_count' not in line or 'NASDAQ:AAPL' not in line: continue
            try: d = json.loads(line)
            except Exception: continue
            if d.get('type') == 'user' and pd.Timestamp(d.get('timestamp', '1970-01-01')).timestamp() >= corte: return True
    return any(os.path.getmtime(p) >= corte and 'missing_count' in (x := open(p, errors='ignore').read()) and 'NASDAQ:AAPL' in x
               for p in glob.glob(f'{home}/**/tool-results/*.txt', recursive=True))

def horas_m5(sym, dia, arquivo):
    """horas (timestamp) das barras do dia, ou None se faltam ou estão incompletas"""
    f = os.path.join(os.environ.get('INTRA_REAL') or REAL, pasta(sym), arquivo)
    if not os.path.exists(f): return None
    t = pd.read_csv(f, usecols=['t']).t.values
    a, b = (dt.datetime.combine(dia, x, NY).timestamp() for x in (dt.time(9, 30), dt.time(16, 0)))
    t = t[(t >= a) & (t < b)]
    fim = dt.datetime.combine(dia, dt.time(12, 30), NY).timestamp()   # meio pregão fecha às 13:00
    return t if len(t) >= 20 and t[0] <= a + 1800 and t[-1] >= fim else None

# ---------- um pregão ----------
def roda(ate, arquivo='m5_tv.csv', como_backtest=False, verboso=True):
    """processa os pregões fechados até `ate`; devolve [(símbolo, dia)] do 5 min que falta para seguir"""
    E = estado(); ini = pd.Timestamp(E['inicio']).date(); feito = pd.Timestamp(E['ate']).date() if E.get('ate') else None
    tmp = tempfile.mkdtemp(prefix='robo_'); TD, TI = os.path.join(tmp, 'data'), os.path.join(tmp, 'intra')
    os.environ.update(DATA_ROOT=TD, INTRA_ROOT=TI, MONTHS='ALL')   # antes de importar alerta: ele só vê os dados até t-1
    import alerta as A, pool as PL, campanhas as C
    assert A.DATA_ROOT == TD and C.INTRA_ORDEM and C.CANCELA, 'robo.py precisa rodar em processo próprio, com as regras padrão'
    A.DIR, A.POS, A.TRD = DIR, arq('posicoes.csv'), arq('trades.csv')
    syms = PL.SYMS.split(); full = {}
    try:
        for s in syms:
            df = pd.read_csv(os.path.join(REAL, pasta(s), 'd.csv')); df['date'] = pd.to_datetime(df.t, unit='s').dt.date; full[s] = df
            os.makedirs(os.path.join(TD, pasta(s))); os.makedirs(os.path.join(TI, pasta(s)))
            f = os.path.join(os.environ.get('INTRA_REAL') or REAL, pasta(s), arquivo)
            if os.path.exists(f): shutil.copy(f, os.path.join(TI, pasta(s), C.INTRA))
        cal = list(full['AAPL'].date)
        for t in [d for d in cal if d >= ini and (feito is None or d > feito) and d <= ate]:
            ant = max(d for d in cal if d < t)
            velhas = [s for s in syms if full[s].date.iloc[-1] < t]
            if velhas: print(f'ROBO: {t} pendente, sem o diário de {", ".join(velhas)}'); break
            for s in syms: f = full[s]; f[f.date <= ant].drop(columns='date').to_csv(os.path.join(TD, pasta(s), 'd.csv'), index=False)
            r = A.scan('pos', dt.datetime.combine(ant, dt.time(16, 30), NY), quieto=True)
            falta, linhas, reg = _pregao(t, r, full, A, C, arquivo, como_backtest)
            if falta: return falta
            if linhas:
                pd.DataFrame(linhas, columns=['data', 'aviso']).to_csv(arq('avisos.csv'), mode='a', header=not os.path.exists(arq('avisos.csv')), index=False)
            if reg:
                O = pd.DataFrame(reg, columns=OCOLS).sort_values('sym', kind='stable')
                O.to_csv(arq('ordens.csv'), mode='a', header=not os.path.exists(arq('ordens.csv')), index=False)
            E['ate'] = str(t); grava_estado(E)
            if verboso:
                livre, P, T = A.caixa(); print(f'ROBO: {t} ok, posições {", ".join(P.sym) or "nenhuma"}, {len(T)} trades, caixa {livre:,.2f}')
                for _, w in linhas: print('  -', w)
        return []
    finally: shutil.rmtree(tmp)

def _pregao(t, r, full, A, C, arquivo, como_backtest):
    linhas = []; diz = lambda x: linhas.append([str(t), x]); f2 = lambda x: f'{x:,.2f}'
    dia = {s: df[df.date == t].iloc[0] for s, df in full.items()}
    livre, P, _ = A.caixa(); hits, lista = {}, list(full); reg, tem = [], list(P.sym)
    def anota(sym, kind, px, plano, est, n=0, canc=None):   # uma linha por ordem do scan, em ordens.csv
        reg.append([str(t), sym, kind, px, plano, est, n, round(livre, 2), canc, ' '.join(tem)])
    for sym in r['pool']:
        if sym not in tem and sym not in {o[0] for o in r['ordens']}: anota(sym, None, None, 0, 'sem ordem')
    for sym, kind, px, st, q, _, _, canc in r['ordens']:
        x, i = dia[sym], lista.index(sym)   # i: ordem fixa das ações, desempate do backtest
        if sym in set(P.sym): continue
        if x.h < px or (kind == 'gap' and not x.o < px - 0.01): anota(sym, kind, px, q, 'não atingida', canc=canc); continue
        hits.setdefault(sym, []).append((max(float(x.o), px), C.KINDS.index(kind), kind, px, st, q, canc, i))
    for sym in [s for s, L in hits.items() if livre < min(x[0] for x in L)]:   # nem uma ação cabe: o 5 min não mudaria nada
        for y in hits[sym]: anota(sym, y[2], y[3], y[5], 'sem caixa', canc=y[6])
        diz(f'{sym}: {A.NOME[min(hits.pop(sym))[2]]} atingida, sem caixa ({f2(livre)} livres)')
    falta = [(('NYSE:' if s in A.NYSE else 'NASDAQ:') + s, t) for s in hits if horas_m5(s, t, arquivo) is None]
    if falta: return falta, [], []
    compras, D = [], {}
    for sym, L in hits.items():
        df = full[sym][full[sym].date <= t]; d = D[sym] = _dados(df, sym, C); e = len(df) - 1
        B = d['h1'][t]; hs = horas_m5(sym, t, arquivo); vivos = []
        for fill, ki, kind, px, st, q, canc, i in L:
            y = C.entry_1h(B, px); hk = y[0] if y else int(np.argmax(B[:, 1]))
            if y is None: diz(f'{sym}: o 5 min não mostra o preço de {f2(px)} que o diário mostra; hora da compra aproximada pela máxima')
            if kind != 'gap':
                hk, fora = C.ordem_cancelada(d, e, px, canc, B, hk)
                b = B[hk]
                if canc is not None and d['o'][e] >= canc and b[2] < canc <= b[0] < px and not (hk and B[:hk, 2].min() < canc):
                    diz(f'{sym}: {A.NOME[kind]} tocou o gatilho e perdeu a mínima na mesma barra de 5 min; pela convenção do backtest, {"cancelada" if fora else "comprada"}')
                elif fora: diz(f'{sym}: {A.NOME[kind]} de {f2(px)} cancelada, perdeu a mínima do sinal ({f2(canc)}) antes')
                if fora: anota(sym, kind, px, q, 'cancelada', canc=canc); continue
            vivos.append((fill, ki, kind, px, st, q, hk, i))
        if vivos:
            fill, _, kind, px, st, q, hk, i = min(vivos, key=lambda x: x[:2])
            if st < fill: compras.append((i if como_backtest else hs[min(hk, len(hs) - 1)], i, sym, kind, fill, px, st, q, hk))
    no_dia = []
    for hora, _, sym, kind, fill, px, st, q, hk in sorted(compras):
        n = min(q, int(livre // fill))
        if n < 1: anota(sym, kind, px, q, 'sem caixa'); diz(f'{sym}: {A.NOME[kind]} sem caixa ({f2(livre)} livres)'); continue
        if n < q: diz(f'{sym}: {A.NOME[kind]} com {n} de {q} ações, pelo caixa')
        anota(sym, kind, px, q, 'comprada', n); tem.append(sym)
        A.registra_compra(sym, n, round(fill, 4), round(st, 4), kind, str(t)); livre -= n * fill
        d = D[sym]; e = len(d['c']) - 1; B = d['h1'][t]
        x = C.sim(d, e, fill, st, None, A.SAIDA, {}, hk, kind != 'gap')
        if B[hk][2] <= st and not (len(B) > hk + 1 and B[hk + 1:, 2].min() <= st) and d['l'][e] <= st and B[hk][0] > st:
            diz(f'{sym}: compra e stop na mesma barra de 5 min; pela convenção do backtest, {"saiu no stop" if x else "segue aberta"}')
        if x is not None: no_dia.append((sym, float(x[1])))
    # vendas das posições de antes de hoje
    for p in P.itertuples():
        x = dia[p.sym]; st = float(p.stop); g, hi, g_gap = r['vendas'].get(p.sym, (None, np.inf, st))
        nivel = max([st] + ([g] if g is not None else []) + ([g_gap] if x.o > hi else [])); mot = 'stop' if nivel == st else 'sinal'
        if x.o <= nivel:
            if como_backtest: A.registra_venda(p.sym, float(x.c), str(t), mot)
            else:
                A.registra_venda(p.sym, float(x.o), str(t), mot + ' na abertura')
                diz(f'{p.sym}: abriu em {f2(x.o)}, abaixo da venda de {f2(nivel)}; vendida na abertura. O backtest venderia no fechamento, {f2(x.c)} ({p.qtd * (x.c - x.o):+,.0f} USD)')
        elif x.l <= nivel: A.registra_venda(p.sym, round(float(nivel), 4), str(t), mot)
        elif int(((full[p.sym].date > pd.Timestamp(p.data).date()) & (full[p.sym].date <= t)).sum()) >= C.MAXBARS: A.registra_venda(p.sym, float(x.c), str(t), 'tempo')
    for sym, px in no_dia: A.registra_venda(sym, round(px, 4), str(t), 'stop no dia')
    return [], linhas, reg

def _dados(df, sym, C):
    """C.prep sem o filtro do LENS: aqui só interessam os preços e o 5 min do dia (o filtro já foi aplicado pelo scan)"""
    f, C.FILTRO = C.FILTRO, 'mm50'
    try: g = df.drop(columns='date').reset_index(drop=True); g.attrs['sym'] = pasta(sym); return C.prep(g)
    finally: C.FILTRO = f

# ---------- você x robô ----------
_n = lambda v: f'{v:,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.')
_d = lambda s: f'{s[8:10]}/{s[5:7]}'
_e = lambda L: ' e '.join([', '.join(L[:-1]), L[-1]] if len(L) > 1 else L)

def _tinha(X, sym, dia):
    """trade de X em `sym` que já estava aberto na abertura de `dia`"""
    return next((x for x in X if x['sym'] == sym and x['data'] < dia and (not x['data_saida'] or x['data_saida'] >= dia)), None)

def _livre(X, dia, banca):
    """caixa na abertura de `dia` (o dinheiro das vendas do próprio dia não conta)"""
    return banca + sum(x['pnl'] if x['data_saida'] and x['data_saida'] < dia else -x['qtd'] * x['entrada'] for x in X if x['data'] < dia)

def porque(p, xm, xr, O, A):
    """por que o robô fez diferente de você neste trade, a partir do que ele anotou em ordens.csv"""
    v, r, sym, dia = p['voce'], p['robo'], p['sym'], p['data']; out = []
    L = O[(O.sym == sym) & (O.data == dia)] if len(O) else O; houve = len(O) and (O.data == dia).any()
    nome = lambda g: A.NOME.get(g, g); preso = lambda o: f', o resto estava em {_e(o.posicoes.split())}' if isinstance(o.posicoes, str) and o.posicoes else ''
    if not r:
        t = _tinha(xr, sym, dia)
        if t: return [f"já tinha {sym} desde {_d(t['data'])} ({t['gatilho']} a {_n(t['entrada'])}) e só compra de novo depois de vender"]
        if not houve: return []
        L = L[L.estado != 'comprada']
        if not len(L): return [f'{sym} não estava no pool do scan para esse dia, então não havia ordem']
        # a do mesmo gatilho que você usou; senão, a que chegou mais perto de virar compra
        o = min(L.itertuples(), key=lambda o: (nome(o.gatilho) != v['gatilho'], ['sem caixa', 'cancelada', 'não atingida', 'sem ordem'].index(o.estado)))
        if o.estado == 'sem caixa': return [f'sem caixa: a ordem {nome(o.gatilho)} de {_n(o.preco)} foi atingida, mas só havia {_n(o.livre)} USD livres{preso(o)}']
        if o.estado == 'cancelada': return [f'ordem {nome(o.gatilho)} de {_n(o.preco)} cancelada: perdeu a mínima do sinal ({_n(o.cancela)}) antes do gatilho']
        if o.estado == 'não atingida': return [f'a ordem {nome(o.gatilho)} de {_n(o.preco)} não foi atingida' + (' como gap' if o.gatilho == 'gap' else '')]
        return ['o scan não deu ordem de compra (filtro de tendência ou sem gatilho)']
    o = next((o for o in L.itertuples() if o.estado == 'comprada'), None) if len(L) else None
    if not v:
        t = f"a ordem {r['gatilho']} do scan foi atingida e ele comprou a {_n(r['entrada'])}"
        s, lv = _tinha(xm, sym, dia), _livre(xm, dia, A.BANCA)
        dep = next((m for m in sorted(xm, key=lambda m: m['data']) if m['sym'] == sym and m['data'] > dia and (not r['data_saida'] or m['data'] <= r['data_saida'])), None)
        if s: t += f"; você já tinha {sym} desde {_d(s['data'])}"
        elif lv < r['entrada']: t += f'; seu caixa ({_n(lv)} USD) não pagava 1 ação'
        elif dep: t += f"; você só entrou em {_d(dep['data'])}, por {dep['gatilho']} a {_n(dep['entrada'])}"
        else: t += '; você não registrou compra nesse dia'
        return [t]
    if v['gatilho'] != r['gatilho']: out.append(f"entrou por {r['gatilho']}, a primeira ordem do scan atingida no dia")
    if v['qtd'] != r['qtd'] and o is not None:
        out.append(f'levou {r["qtd"]} de {o.plano}: só havia {_n(o.livre)} USD livres{preso(o)}' if r['qtd'] < o.plano else
                   f'levou as {o.plano} ações que o scan pedia')
    if abs(v['entrada'] / r['entrada'] - 1) > 0.001 and o is not None:
        out.append(f'comprou no preço da ordem do scan ({_n(o.preco)})' if abs(r['entrada'] - o.preco) < 0.006 else
                   f'a ação abriu acima da ordem ({_n(o.preco)}) e ele comprou na abertura ({_n(r["entrada"])})')
    como = {'stop': 'no stop', 'stop no dia': 'no stop, no dia da compra', 'sinal': 'na venda stop por sinal', 'tempo': 'por tempo, no fechamento',
            'stop na abertura': 'na abertura, já abaixo do stop', 'sinal na abertura': 'na abertura, já abaixo da venda stop por sinal'}
    if v['data_saida'] != r['data_saida'] or (v['saida'] and abs(v['saida'] / r['saida'] - 1) > 0.001):
        out.append(f"vendeu em {_d(r['data_saida'])} a {_n(r['saida'])}, {como.get(r['motivo'], r['motivo'])}" if r['data_saida'] else
                   'segue comprado: o preço ainda não chegou no stop nem na venda stop por sinal')
    return out

def compara(D, fech):
    """comparação desde o início do robô, para o painel e o e-mail; None se ele ainda não rodou"""
    E = estado()
    if not E or not E.get('ate'): return None
    import alerta as A, painel as PN
    ini, ate = pd.Timestamp(E['inicio']).date(), min(fech, pd.Timestamp(E['ate']).date()); antes = max(d for d in D['AAPL'].date if d < ini)
    def lado(pos, trd):
        P, T = A.le(pos, A.PCOLS), A.le(trd, A.TCOLS)
        cv = PN.curva_real(D, P, T, ate, antes, A.BANCA); base = cv[0][1]
        fora = T[T.data_saida.astype(str) > str(ate)]   # vendida depois da data da comparação: nela ainda estava aberta
        T, P = T.drop(fora.index), pd.concat([x for x in (P, fora[A.PCOLS]) if len(x)] or [P])
        X = [dict(sym=t.sym, gatilho=A.NOME.get(t.gatilho, t.gatilho), data=str(t.data), entrada=float(t.entrada), qtd=int(t.qtd),
                  data_saida=str(t.data_saida), saida=float(t.saida), motivo=t.motivo if isinstance(t.motivo, str) else '', pnl=float(t.pnl)) for t in T.itertuples()]
        X += [dict(sym=p.sym, gatilho=A.NOME.get(p.gatilho, p.gatilho), data=str(p.data), entrada=float(p.entrada), qtd=int(p.qtd), data_saida=None,
                   saida=None, motivo='aberta', pnl=round(PN._mtm(D, p.sym, ate, p.entrada, p.qtd), 2)) for p in P.itertuples()]
        return [[d, round(v - base, 2)] for d, v in cv], [x for x in X if str(ini) <= x['data'] <= str(ate)]
    O = pd.read_csv(arq('ordens.csv'), dtype={'data': str}) if os.path.exists(arq('ordens.csv')) else pd.DataFrame(columns=OCOLS)
    cm, xm = lado(A.POS, A.TRD); cr, xr = lado(arq('posicoes.csv'), arq('trades.csv'))
    pares, resto = [], list(xm)
    for r in xr:
        m = next((m for m in resto if m['sym'] == r['sym'] and m['data'] == r['data']), None)
        if m: resto.remove(m)
        pares.append(dict(sym=r['sym'], data=r['data'], voce=m, robo=r))
    pares += [dict(sym=m['sym'], data=m['data'], voce=m, robo=None) for m in resto]
    for p in pares:
        v, r = p['voce'], p['robo']; dif = []
        if not v: dif = ['só o robô']
        elif not r: dif = ['só você']
        else:
            if v['gatilho'] != r['gatilho']: dif.append('gatilho')
            if v['qtd'] != r['qtd']: dif.append('quantidade')
            if abs(v['entrada'] / r['entrada'] - 1) > 0.001: dif.append('preço de compra')
            if v['data_saida'] != r['data_saida']: dif.append('dia da saída')
            elif v['saida'] and abs(v['saida'] / r['saida'] - 1) > 0.001: dif.append('preço de venda')
        p['dif'] = ', '.join(dif) or 'igual'
        p['porque'] = '; '.join(porque(p, xm, xr, O, A)) if dif else ''
    pares.sort(key=lambda p: (p['data'], p['sym']), reverse=True)
    ret = [float(df[df.date <= ate].c.iloc[-1] / df[df.date <= antes].c.iloc[-1] - 1) for df in D.values() if len(df[df.date <= antes])]
    av = pd.read_csv(arq('avisos.csv')).tail(15).values.tolist()[::-1] if os.path.exists(arq('avisos.csv')) else []
    return dict(inicio=str(ini), ate=str(ate), atrasado=ate < fech, voce=cm[-1][1], robo=cr[-1][1], benchmark=round(A.BANCA * sum(ret) / len(ret), 2),
                curva_voce=cm, curva_robo=cr, trades=pares, avisos=av)

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if not estado(): sys.exit('ROBO: desligado (falta carteira_robo/estado.json)')
    if cmd == 'avanca':
        importa_m5(); ag = dt.datetime.now(NY)
        fechou = ag.time() >= dt.time(16, 0) and lote_do_fechamento(ag.date())
        if ag.time() >= dt.time(16, 0) and not fechou: print('ROBO: sem lote de cotações depois do fechamento, o pregão de hoje fica pendente')
        falta = roda(ag.date() if fechou else ag.date() - dt.timedelta(days=1))
        for s, d in falta: print(f'BUSCAR 5m {s} {d}')
        if not falta: print('ROBO EM DIA' if estado().get('ate') else 'ROBO: nenhum pregão processado')
    elif cmd == 'situacao': print(json.dumps(estado()))
    else: sys.exit(__doc__.split('uso:')[1])
