"""Scan ao vivo da carteira real (desde 14/12/2026): BVI + SSI + Trap MM50 + Gap, saída stoch95_14, risco 40 USD (34–46),
banca de 5.000 USD (até 14/12/2026 de manhã: SSI + Trap MM50 + Gap, risco 90, banca 10.000), pool de 5 entre as 34 ações de src/pool.py, filtro MM50 + LENS fora de baixa. Mesmas regras do backtest
(src/campanhas.py, src/carteira.py); só os dados mudam: todos os meses valem (MONTHS=ALL).

Momentos (horário de Nova York; o padrão vem do relógio):
  pre  antes da abertura: pool do último fechamento, ordens de compra do dia (stop 0,01 acima do gatilho) com sizing,
       ordem condicional do gap, stops e alvos de saída das posições abertas.
  fim  meia hora antes do fechamento: candle do dia ainda em formação. Ordens que já foram atingidas hoje, posições
       com sinal de saída se fechar perto do preço atual (vender no fechamento) e o pool provisório.
  pos  depois do fechamento: pool atualizado com o fechamento do dia e as ordens de amanhã.

Posições reais: o usuário informa cada execução (o scan não assume nada).
  python src/alerta.py compra SYM QTD PRECO STOP GATILHO [AAAA-MM-DD]   (GATILHO: bvi, ssi, trapmm ou gap)
  python src/alerta.py venda SYM PRECO [AAAA-MM-DD] [motivo]
  python src/alerta.py posicoes
Arquivos em DATA_ROOT/carteira_real/ (fora do git): posicoes.csv (abertas) e trades.csv (encerradas).
Relatório: results/alertas/<data>_<momento>.md, o e-mail em HTML ao lado (.html, src/email_alerta.py) e as linhas
"RESUMO: ...", "HTML: <arquivo>" e "ASSUNTO: ..." (assunto curto do e-mail).
uso: python src/alerta.py [--momento pre|fim|pos]"""
import os, sys, datetime as dt
os.environ.setdefault('MONTHS', 'ALL')   # ao vivo todos os meses valem; o split D/R é só para escolher regras
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import numpy as np, pandas as pd
from zoneinfo import ZoneInfo
from config import DATA_ROOT, RESULTS
import lens_estados as LE
import pool as PL
import campanhas as C
from sizing import shares

NY = ZoneInfo('America/New_York')
NYSE = set('CAT GE LLY MA IBM JPM BRK.B V NET'.split())   # as outras 25 são da NASDAQ (símbolos do TradingView)
KINDS = ('bvi', 'ssi', 'trapmm', 'gap')
NOME = {'bvi': 'BVI', 'ssi': 'SSI', 'trapmm': 'Trap MM50', 'gap': 'Gap'}
SAIDA, RISCO, RLO, RHI = 'stoch95_14', 40, 34, 46
BANCA, POS_MAX = 5_000, 10_000   # posição máxima por trade: 10.000 USD, como no backtest (o caixa limita antes)
INICIO = dt.date(2026, 12, 14)
DIR = os.path.join(DATA_ROOT, 'carteira_real')
POS, TRD = os.path.join(DIR, 'posicoes.csv'), os.path.join(DIR, 'trades.csv')
PCOLS = ['sym', 'gatilho', 'data', 'entrada', 'stop', 'qtd', 'k_ref']
TCOLS = ['sym', 'gatilho', 'data', 'entrada', 'stop', 'qtd', 'data_saida', 'saida', 'motivo', 'pnl']

def le(f, cols):
    return pd.read_csv(f) if os.path.exists(f) else pd.DataFrame(columns=cols)

def grava(df, f):
    os.makedirs(DIR, exist_ok=True); df.to_csv(f, index=False)

def caixa():
    """caixa livre: banca + lucro realizado - valor das posições abertas (como em carteira.py)"""
    P, T = le(POS, PCOLS), le(TRD, TCOLS)
    return BANCA + T.pnl.astype(float).sum() - (P.entrada.astype(float) * P.qtd.astype(float)).sum(), P, T

def fmt(x): return f'{x:,.2f}'

# ---------- dados ----------
def carrega_d(sym):
    df = pd.read_csv(os.path.join(DATA_ROOT, sym.replace('.', '_'), 'd.csv'))
    df['date'] = pd.to_datetime(df.t, unit='s').dt.date
    return df

def lens_incremental(sym, ate):
    """completa o cache do LENS (results/lens) com os pregões fechados até `ate` (inclusive)"""
    sys.path.insert(0, LE.LENS_PATH); import lens
    df = carrega_d(sym); E = LE.carrega(sym.replace('.', '_')) or {}
    ult = max(E) if E else None
    novos = []
    X = df[['o', 'h', 'l', 'c']].reset_index(drop=True)
    for j in range(lens.MINIMO - 1, len(df)):
        d = df.date.iloc[j]
        if d > ate or (ult is not None and d <= ult): continue
        novos.append((str(d), lens.agora(X.iloc[j - lens.MINIMO + 1: j + 1].reset_index(drop=True))['estado']))
    if novos:
        f = LE.arquivo(sym)
        old = pd.read_csv(f) if os.path.exists(f) else pd.DataFrame(columns=['date', 'estado'])
        pd.concat([old, pd.DataFrame(novos, columns=['date', 'estado'])]).to_csv(f, index=False)
    return len(novos)

def lens_parcial(sym):
    """estado do LENS lendo também o candle em formação (só em memória, nunca vai para o cache)"""
    sys.path.insert(0, LE.LENS_PATH); import lens
    df = carrega_d(sym); X = df[['o', 'h', 'l', 'c']].iloc[-lens.MINIMO:].reset_index(drop=True)
    return df.date.iloc[-1], lens.agora(X)['estado']

def instala_lens(extra):
    """o pool e o filtro leem o cache + estados do candle em formação (extra: {sym_arquivo: {data: estado}})"""
    orig = LE.carrega
    def carrega(sym):
        E = orig(sym)
        if E is not None and sym in extra: E = {**E, **extra[sym]}
        return E
    LE.carrega = carrega; PL.carrega = carrega

# ---------- regras ----------
def k14(df):
    ll, hh = df.l.rolling(14).min(), df.h.rolling(14).max()
    return (100 * (df.c - ll) / (hh - ll)).rolling(3).mean().values

def nivel_saida(k_ref): return 95 if k_ref >= 70 else 80

def ordens(sym, d, s):
    """ordens de compra para o pregão seguinte a s (último candle fechado): [(gatilho, preço de entrada, stop, condição)]"""
    o, h, l = d['o'], d['h'], d['l']
    out = []
    for kind, s0, trig, stop, win in C.signals(d, 1):   # d só tem candles fechados: s é o último
        if kind in KINDS and kind != 'gap' and s0 == s: out.append((kind, trig, stop, ''))
    trig = l[s] + 0.01   # gap: só se abrir abaixo da mínima de hoje; compra quando voltar à mínima + 0,01
    out.append(('gap', trig, trig * 0.99, f'só se abrir abaixo de {fmt(l[s])}'))
    return sorted(out, key=lambda x: x[1])

def qtd(px, st, livre):
    q = int(shares(px, st, RISCO, RLO, RHI, POS_MAX))
    q2 = min(q, int(livre // px))
    return q, q2

# ---------- scan ----------
def scan(momento, agora=None, quieto=False):
    """devolve dict(pool, livre, ordens=[(sym, gatilho, preço, stop, qtd, qtd_caixa, condição, %K)], saidas=[sym], stops=[sym])"""
    agora = agora or dt.datetime.now(NY); hoje = agora.date()
    saidas, stops = [], []
    pos_info, ord_info = [], []   # para o e-mail em HTML (src/email_alerta.py)
    syms = PL.SYMS.split()
    D = {s: carrega_d(s) for s in syms}
    ult = max(df.date.iloc[-1] for df in D.values())
    atras = [s for s in syms if D[s].date.iloc[-1] < ult or len(D[s]) < 300]   # sem o último pregão ou sem histórico
    parcial = momento in ('pre', 'fim') and ult == hoje and agora.time() < dt.time(16, 0)
    if momento == 'pre' and ult == hoje: parcial = True   # não deveria haver candle de hoje antes da abertura
    fech = ult if not parcial else max(x for df in D.values() for x in df.date if x < ult)
    linhas, resumo = [], []
    linhas.append(f'# Scan {momento} — {agora:%d/%m/%Y %H:%M} (Nova York)\n')
    linhas.append(f'Último pregão nos dados: {ult:%d/%m/%Y}' + (' (candle em formação)' if parcial else ' (fechado)') +
                  f'. Último fechamento usado para pool e sinais: {fech:%d/%m/%Y}.')
    if atras:
        linhas.append(f'**Atenção: dados incompletos em {", ".join(atras)}** (sem o pregão de {ult:%d/%m/%Y} ou sem histórico). '
                      'O pool abaixo pode estar errado e essas ações ficam sem ordens.')
        resumo.append('DADOS INCOMPLETOS: ' + ', '.join(atras))
    if momento == 'pre' and ult < hoje and hoje.weekday() < 5:
        linhas.append(f'Pregão de hoje ({hoje:%d/%m/%Y}) ainda não começou.')
    # LENS: cache até o último fechamento; candle em formação só em memória
    for s in syms: lens_incremental(s, fech)
    extra = {}
    if parcial:
        for s in syms:
            dd, e = lens_parcial(s)
            if dd == ult: extra[s.replace('.', '_')] = {dd: e}
    instala_lens(extra)
    # pool
    PM, ev = PL.calcula(syms)
    pool_f = sorted(PM[max(x for x in PM if x <= fech)])
    linhas.append(f'\n## Pool no fechamento de {fech:%d/%m/%Y}\n\n{", ".join(pool_f)}')
    evf = [e for e in ev if e[0] == fech]
    if evf: linhas += [f'- {a} **{"entrou" if t == "entra" else "saiu"}** no fechamento de {d:%d/%m}: {m}' for d, a, t, m in evf]
    if parcial and ult in PM:
        pv = sorted(PM[ult])
        if pv != pool_f:
            linhas.append(f'\nSe fechar como está agora, o pool fica: {", ".join(pv)} ' +
                          '; '.join(f'({a} {"entra" if t == "entra" else "sai"}: {m})' for d, a, t, m in ev if d == ult))
            resumo.append('pool pode mudar no fechamento')
    if evf and not parcial: resumo.append('pool: ' + ', '.join(f'{a} {"entrou" if t == "entra" else "saiu"}' for _, a, t, _ in evf))
    livre, P, T = caixa()
    linhas.append(f'\n## Caixa\n\nBanca {fmt(BANCA)} + realizado {fmt(T.pnl.astype(float).sum() if len(T) else 0)} − posições '
                  f'{fmt((P.entrada * P.qtd).sum() if len(P) else 0)} = **{fmt(livre)} USD livres**.')
    # posições abertas
    linhas.append('\n## Posições abertas\n')
    if not len(P): linhas.append('Nenhuma registrada.')
    for _, p in P.iterrows():
        df = D[p.sym]; k = k14(df); lv = nivel_saida(p.k_ref)
        i_e = int(np.searchsorted(df.date.values, pd.Timestamp(p.data).date()))
        bars = len(df) - 1 - i_e
        c, kk = df.c.iloc[-1], k[-1]
        txt = f'- **{p.sym}** ({NOME.get(p.gatilho, p.gatilho)}, {p.qtd} ações a {fmt(p.entrada)} desde {p.data}): stop {fmt(p.stop)}; '
        txt += f'último {fmt(c)} ({100 * (c / p.entrada - 1):+.1f}%, {p.qtd * (c - p.entrada):+,.0f} USD); %K 14/3 {kk:.1f} (sai com ≥ {lv}).'
        if df.l.iloc[-1] <= p.stop and df.date.iloc[-1] > pd.Timestamp(p.data).date():
            txt += f' **A mínima ({fmt(df.l.iloc[-1])}) chegou no stop: confira se a ordem foi executada e registre a venda.**'
            resumo.append(f'{p.sym}: stop atingido?'); stops.append(p.sym)
        elif df.date.iloc[-1] > pd.Timestamp(p.data).date() and kk >= lv:
            if parcial and momento == 'fim':
                txt += f' **Saída: %K em {kk:.1f}; se fechar perto de {fmt(c)}, vender no fechamento de hoje.**'
                resumo.append(f'VENDER {p.sym} no fechamento'); saidas.append(p.sym)
            elif not parcial:
                txt += f' **Saída: %K fechou em {kk:.1f} ≥ {lv}. O backtest vende no fechamento; se não vendeu, vender na abertura.**'
                resumo.append(f'{p.sym}: sinal de saída'); saidas.append(p.sym)
        if bars >= C.MAXBARS - 5: txt += f' Saída por tempo em {C.MAXBARS - bars} pregões.'
        al = 'stop' if p.sym in stops else ('vender' if p.sym in saidas and parcial else 'saida' if p.sym in saidas else None)
        pos_info.append(dict(sym=p.sym, setup=NOME.get(p.gatilho, p.gatilho), qtd=int(p.qtd), entrada=float(p.entrada),
                             stop=float(p.stop), data=str(p.data), ultimo=float(c), k=float(kk), nivel=lv, pregoes=bars,
                             alerta=al, minima=float(df.l.iloc[-1])))
        if bars >= C.MAXBARS and p.sym not in saidas: saidas.append(p.sym)   # o backtest sai no fechamento do 260º pregão
        linhas.append(txt)
    # ordens de compra
    s_txt = 'amanhã' if not parcial and momento == 'pos' else 'hoje'
    linhas.append(f'\n## Ordens de compra para {s_txt}\n')
    ped = []
    abertas = set(P.sym) if len(P) else set()
    for sym in pool_f:
        if sym in abertas: continue
        if sym in atras: linhas.append(f'- {sym}: sem ordem (dados incompletos).'); continue
        df = D[sym]; df = df[df.date <= fech].reset_index(drop=True); df.attrs['sym'] = sym.replace('.', '_')
        d = C.prep(df); s = len(df) - 1
        if not d['trend'][s]:
            linhas.append(f'- {sym}: sem ordem (filtro: MM50 não sobe ou LENS em baixa no fechamento de {fech:%d/%m}).'); continue
        k = k14(df)[s]
        for kind, px, st, cond in ordens(sym, d, s):
            if st >= px: continue
            q, q2 = qtd(px, st, livre)
            ped.append((sym, kind, px, st, q, q2, cond, k))
    if not ped: linhas.append('Nenhuma.')
    for sym, kind, px, st, q, q2, cond, k in ped:
        lv = nivel_saida(k)
        txt = f'- **{sym} — {NOME[kind]}**: compra stop {fmt(px)}' + (f' ({cond})' if cond else '') + f', stop {fmt(st)}, '
        txt += f'**{q} ações** (risco {q * (px - st):.0f} USD, posição {fmt(q * px)} USD)'
        if q2 < q: txt += f'; caixa livre só paga **{q2}**' if q2 >= 1 else '; **sem caixa para 1 ação**'
        txt += f'. Saída: %K 14/3 ≥ {lv} no fechamento (%K hoje {k:.1f}).'
        hit = None
        if parcial and ult > fech:   # já tem candle do dia: foi atingida?
            row = D[sym][D[sym].date == ult].iloc[0]
            hit = row.h >= px and (kind != 'gap' or row.o < px - 0.01)
            txt += f' Hoje: máx. {fmt(row.h)}' + (' → **ordem atingida, registre a compra se executou**' if hit else ' (não atingida)')
            if hit: resumo.append(f'{sym} {NOME[kind]} atingida')
        linhas.append(txt)
        ord_info.append(dict(sym=sym, setup=NOME[kind], gap=kind == 'gap', preco=px, stop=st, qtd=q, qtd_caixa=q2,
                             condicao=cond, k=float(k), nivel=lv, atingida=hit))
    novos = [p for p in ped if p[1] != 'gap']
    if novos and not parcial: resumo.append('ordens: ' + ', '.join(f'{p[0]} {NOME[p[1]]} {fmt(p[2])} x{p[4]}' for p in novos))
    if len(ped) > 1: linhas.append('\nCaixa compartilhado: se mais de uma ordem executar, a segunda usa o caixa que sobrar (o backtest reduz a quantidade).')
    gaps = [p[0] for p in ped if p[1] == 'gap']
    if gaps: resumo.append(f'gap armado em {len(gaps)}')
    linhas.append('\n_Regras do backtest, não recomendação de investimento. Confira preços e quantidades antes de enviar as ordens._')
    txt = '\n'.join(linhas)
    out = dict(pool=pool_f, livre=livre, ordens=ped, saidas=saidas, stops=stops, fech=fech)
    if quieto: return out
    os.makedirs(os.path.join(RESULTS, 'alertas'), exist_ok=True)
    f = os.path.join(RESULTS, 'alertas', f'{agora:%Y-%m-%d_%H%M}_{momento}.md'); open(f, 'w').write(txt)
    print(txt); print(f'\narquivo: {f}')
    print('RESUMO: ' + (f'{momento} {agora:%d/%m %H:%M} NY — ' + ('; '.join(resumo) if resumo else 'sem novidades')))
    import email_alerta as EM
    ctx = dict(momento=momento, agora=agora, ult=ult, fech=fech, parcial=parcial, atras=atras, pool=pool_f,
               pool_ev=[(a, t, m) for _, a, t, m in evf] if not parcial else [],
               pool_prov=sorted(PM[ult]) if parcial and ult in PM and sorted(PM[ult]) != pool_f else None,
               banca=BANCA, realizado=float(T.pnl.astype(float).sum()) if len(T) else 0.0, livre=float(livre),
               posicoes=pos_info, ordens=ord_info)
    fh = f[:-3] + '.html'; open(fh, 'w').write(EM.html(ctx))
    print(f'HTML: {fh}')
    print('ASSUNTO: ' + EM.assunto(ctx))
    return out

def registra_compra(sym, q, px, st, g, data):
    df = carrega_d(sym); i = int(np.searchsorted(df.date.values, pd.Timestamp(data).date())); k_ref = float(k14(df)[i - 1])
    P = le(POS, PCOLS); assert sym not in set(P.sym), f'{sym} já tem posição aberta'
    P = pd.concat([P, pd.DataFrame([[sym, g, data, px, st, q, round(k_ref, 2)]], columns=PCOLS)]); grava(P, POS)
    return k_ref

def registra_venda(sym, px, data, mot=''):
    P, T = le(POS, PCOLS), le(TRD, TCOLS); p = P[P.sym == sym]; assert len(p), f'{sym} sem posição aberta'
    p = p.iloc[0]; pnl = round(p.qtd * (px - p.entrada), 2)
    T = pd.concat([T, pd.DataFrame([[p.sym, p.gatilho, p.data, p.entrada, p.stop, p.qtd, data, px, mot, pnl]], columns=TCOLS)])
    grava(T, TRD); grava(P[P.sym != sym], POS)
    return p, pnl

def momento_padrao():
    t = dt.datetime.now(NY).time()
    return 'pre' if t < dt.time(9, 30) else ('fim' if t < dt.time(16, 0) else 'pos')

if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['compra']:
        sym, q, px, st, g = a[1].upper(), int(a[2]), float(a[3]), float(a[4]), a[5].lower(); data = a[6] if len(a) > 6 else str(dt.date.today())
        k_ref = registra_compra(sym, q, px, st, g, data)
        print(f'compra registrada: {sym} {q} x {px} stop {st} ({g}); %K 14/3 antes da entrada {k_ref:.1f} -> sai com >= {nivel_saida(k_ref)}')
    elif a[:1] == ['venda']:
        sym, px = a[1].upper(), float(a[2]); data = a[3] if len(a) > 3 else str(dt.date.today()); mot = a[4] if len(a) > 4 else ''
        p, pnl = registra_venda(sym, px, data, mot); print(f'venda registrada: {sym} {p.qtd} x {px} -> {pnl:+,.2f} USD')
    elif a[:1] == ['faltando']:   # ações que precisam de get-ohlcv (sem histórico ou mais de 1 pregão atrás do AAPL)
        ref = carrega_d('AAPL').date.values; out = []
        for s in PL.SYMS.split():
            df = carrega_d(s); ex = 'NYSE' if s in NYSE else 'NASDAQ'
            atras = int((ref > df.date.iloc[-1]).sum())
            if len(df) < 300: out.append(f'{ex}:{s} 2000-01-01')
            elif atras > 1: out.append(f'{ex}:{s} {df.date.iloc[-1]}')
        LIM = 4   # cota do conector: ~5 chamadas por minuto e ~50 por dia; o resto fica para os próximos scans
        print('\n'.join(out[:LIM]) if out else 'nada: use o lote')
        if len(out) > LIM: print(f'# mais {len(out) - LIM} ações ficam para os próximos scans (continuam sem ordens até completar)')
    elif a[:1] == ['posicoes']:
        livre, P, T = caixa(); print(P.to_string(index=False) if len(P) else 'sem posições'); print(f'caixa livre: {livre:,.2f}')
        if len(T): print(T.to_string(index=False))
    else:
        m = a[a.index('--momento') + 1] if '--momento' in a else momento_padrao()
        scan(m)
