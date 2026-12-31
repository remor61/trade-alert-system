"""Scan ao vivo da carteira real (desde 14/12/2026): Inside + Trap MM50 + Gap, saída por sinal de venda, risco 70 USD (59,5–80,5),
banca de 5.000 USD (só em 14/12/2026: BVI + SSI + Trap MM50 + Gap, risco 40, saída stoch95_14), pool de 5 entre as 34 ações de src/pool.py, filtro MM50 + LENS fora de baixa. Mesmas regras do backtest
(src/campanhas.py, src/carteira.py); só os dados mudam: todos os meses valem (MONTHS=ALL).

Momentos (horário de Nova York; o padrão vem do relógio):
  pre  antes da abertura: pool do último fechamento, ordens de compra do dia (stop 0,01 acima do gatilho) com sizing,
       ordem condicional do gap, stop e venda stop do dia (saída por sinal) das posições abertas.
  fim  meia hora antes do fechamento: candle do dia ainda em formação. Ordens de compra e de venda que já foram
       atingidas hoje, posições a vender no fechamento (abriu abaixo da venda stop) e o pool provisório.
  pos  depois do fechamento: pool atualizado com o fechamento do dia e as ordens de compra e de venda de amanhã.

Cancelamento (desde 17/12/2026, campanhas.CANCELA): a compra do Inside e do Trap MM50 é cancelada se o preço perde a mínima do
candle do sinal antes de chegar ao gatilho (também se abrir abaixo dela). O gap não muda. O scan só vê o candle diário: quando
o dia chegou ao gatilho e também perdeu a mínima, sem abrir fora da faixa, ele avisa que não sabe o que veio primeiro.

Saída por sinal (campanhas.sim_after): qualquer gatilho de venda espelhado (os 7 de campanhas.py) formado num candle desde
o da entrada vira uma venda stop 0,01 abaixo da mínima desse candle, válida só no pregão seguinte (no trap, dois). Gap de
alta: se abrir acima da máxima da véspera, a venda stop sobe para essa máxima - 0,01. Vale a mais alta entre elas e o stop.
Se a ação abre no preço da venda stop ou abaixo, o backtest vende no fechamento desse pregão.

Posições reais: o usuário informa cada execução (o scan não assume nada).
  python src/alerta.py compra SYM QTD PRECO STOP GATILHO [AAAA-MM-DD]   (GATILHO: inside, trapmm ou gap)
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
KINDS = ('inside', 'trapmm', 'gap')
NOME = {'123': '123', 'inside': 'Inside', 'trap': 'Trap', 'bvi': 'BVI', 'ssi': 'SSI', 'trapmm': 'Trap MM50', 'gap': 'Gap'}
SAIDA, RISCO, RLO, RHI = 'sinal', 70, 59.5, 80.5
BANCA, POS_MAX = 5_000, 10_000   # posição máxima por trade: 10.000 USD, como no backtest (o caixa limita antes)
INICIO = dt.date(2026, 12, 14)
DIR = os.path.join(DATA_ROOT, 'carteira_real')
POS, TRD = os.path.join(DIR, 'posicoes.csv'), os.path.join(DIR, 'trades.csv')
PCOLS = ['sym', 'gatilho', 'data', 'entrada', 'stop', 'qtd']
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
def venda_stop(d, e, s):
    """saída por sinal no pregão seguinte a s (candle fechado) de uma posição comprada no pregão e:
    (preço da venda stop | None, [gatilhos], máxima de s, preço se abrir acima dessa máxima)"""
    h, l = d['h'], d['l']; px = []
    for kind, s0, g, _, win in C.signals(d, -1):
        if s0 < e or kind == 'gap': continue
        if s0 == s or (kind == 'trap' and s0 == s - 1 and l[s] >= l[s0] and h[s] <= h[s0]): px.append((g, kind))
    g = max(px)[0] if px else None
    return g, [NOME[k] for k in C.KINDS if (g, k) in px], h[s], h[s] - 0.01

def nivel_venda(d, e, j, st):
    """venda que valeu no pregão j > e: (preço, 'stop' | 'sinal')"""
    corte = {k: d[k][:j] for k in ('o', 'h', 'l', 'c', 'ema', 'sma')}
    g, _, hi, g_gap = venda_stop(corte, e, j - 1)
    down = max([st] + ([g] if g is not None else []) + ([g_gap] if d['o'][j] > hi else []))
    return down, 'stop' if down == st else 'sinal'

def ordens(sym, d, s):
    """ordens de compra para o pregão seguinte a s (último candle fechado): [(gatilho, preço de entrada, stop, condição, cancelamento | None)]"""
    o, h, l = d['o'], d['h'], d['l']
    out = []
    for kind, s0, trig, stop, win in C.signals(d, 1):   # d só tem candles fechados: s é o último
        if kind in KINDS and kind != 'gap' and s0 == s: out.append((kind, trig, stop, '', float(l[s]) if C.CANCELA else None))
    trig = l[s] + 0.01   # gap: só se abrir abaixo da mínima de hoje; compra quando voltar à mínima + 0,01
    out.append(('gap', trig, trig * 0.99, f'só se abrir abaixo de {fmt(l[s])}', None))
    return sorted(out, key=lambda x: x[1])

def estado_ordem(x, kind, px, canc):
    """ordem de compra no candle diário x (o, h, l): 'atingida', 'cancelada', 'duvida' (chegou ao gatilho e perdeu a mínima, ordem
    desconhecida) ou 'nao'"""
    if kind == 'gap': return 'atingida' if x.h >= px and x.o < px - 0.01 else 'nao'
    if x.o >= px: return 'atingida'
    perdeu = canc is not None and x.l < canc
    if canc is not None and x.o < canc: return 'cancelada'
    if x.h >= px: return 'duvida' if perdeu else 'atingida'
    return 'cancelada' if perdeu else 'nao'

def qtd(px, st, livre):
    q = int(shares(px, st, RISCO, RLO, RHI, POS_MAX))
    q2 = min(q, int(livre // px))
    return q, q2

# ---------- resumo do pregão para o e-mail de depois do fechamento ----------
LENS_NOME = {1: 'alta', 2: 'alta suave', -1: 'baixa', -2: 'baixa suave', 0: 'lateral', 9: 'ruído'}

def cotacoes(syms, D, fech):
    """[(ação, LENS, fechamento, variação % do dia)] no pregão fech"""
    out = []
    for s in syms:
        c = D[s][D[s].date <= fech].c.values; E = LE.carrega(s.replace('.', '_')) or {}
        out.append(dict(sym=s, lens=LENS_NOME.get(E.get(fech), '?'), ultimo=float(c[-1]), dia=100 * float(c[-1] / c[-2] - 1)))
    return out

def resultado_dia(D, PM, fech, P, T):
    """o que foi registrado no pregão fech: vendas, compras, variação das posições abertas e ordens atingidas sem registro"""
    dia = str(fech); V = T[T.data_saida.astype(str) == dia]
    vendas = [dict(sym=t.sym, setup=NOME.get(t.gatilho, t.gatilho), qtd=int(t.qtd), entrada=float(t.entrada), saida=float(t.saida),
                   motivo=t.motivo if isinstance(t.motivo, str) else '', pnl=float(t.pnl)) for _, t in V.iterrows()]
    abertas = []
    for _, p in P.iterrows():   # variação do dia: desde o fechamento anterior, ou desde a compra se foi hoje
        df = D[p.sym][D[p.sym].date <= fech]; nova = str(p.data) == dia
        abertas.append(dict(sym=p.sym, nova=nova, pnl=float(p.qtd * (df.c.iloc[-1] - (p.entrada if nova else df.c.iloc[-2])))))
    vistos = set(P.sym) | set(V.sym); sem = []
    ant = max((x for x in PM if x < fech), default=None)
    for sym in sorted(PM[ant]) if ant else []:   # ordens de ontem para hoje
        df = D[sym]
        if sym in vistos or len(df) < 300 or df.date.iloc[-1] < fech: continue
        x = df[df.date == fech].iloc[0]; c = df[df.date < fech].reset_index(drop=True); c.attrs['sym'] = sym.replace('.', '_')
        d = C.prep(c)
        if not d['trend'][len(c) - 1]: continue
        for kind, px, st, _, canc in ordens(sym, d, len(c) - 1):
            est = estado_ordem(x, kind, px, canc)
            if st < px and qtd(px, st, 1e9)[0] >= 1 and est in ('atingida', 'duvida'):
                sem.append(dict(sym=sym, setup=NOME[kind], preco=float(px), cancela=canc if est == 'duvida' else None)); break
    return dict(data=fech, vendas=vendas, abertas=abertas, sem_registro=sem)

# ---------- scan ----------
def scan(momento, agora=None, quieto=False, painel_so=False):
    """devolve dict(pool, livre, ordens=[(sym, gatilho, preço, stop, qtd, qtd_caixa, condição)], saidas=[sym], stops=[sym],
    vendas={sym: venda_stop()})"""
    agora = agora or dt.datetime.now(NY); hoje = agora.date()
    saidas, stops, vendas = [], [], {}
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
    prox = 'amanhã' if momento == 'pos' and not parcial else 'hoje'
    for _, p in P.iterrows():
        df = D[p.sym].copy(); df.attrs['sym'] = p.sym.replace('.', '_'); d = C.prep(df)
        e = int(np.searchsorted(df.date.values, pd.Timestamp(p.data).date())); j = len(df) - 1
        bars, c, st = j - e, df.c.iloc[-1], float(p.stop)
        txt = f'- **{p.sym}** ({NOME.get(p.gatilho, p.gatilho)}, {p.qtd} ações a {fmt(p.entrada)} desde {p.data}): stop {fmt(st)}; '
        txt += f'último {fmt(c)} ({100 * (c / p.entrada - 1):+.1f}%, {p.qtd * (c - p.entrada):+,.0f} USD).'
        al, nivel, por, vd = None, None, None, None
        if bars > 0 and not p.sym in atras:   # o último candle chegou na venda stop ou no stop?
            nivel, por = nivel_venda(d, e, j, st); rot = 'no stop' if por == 'stop' else 'na venda stop por sinal'
            if d['o'][j] <= nivel:
                al = 'vender' if parcial else 'saida'
                txt += f' **Abriu ({fmt(d["o"][j])}) abaixo d{rot[1:]} ({fmt(nivel)}): o backtest vende no fechamento ' + \
                       ('de hoje. Se a ordem já executou na abertura, registre a venda.**' if parcial else f'de {ult:%d/%m}. Registre a venda; se ainda não vendeu, vender na abertura.**')
                resumo.append(f'VENDER {p.sym} no fechamento' if parcial else f'{p.sym}: saída no fechamento'); saidas.append(p.sym)
            elif d['l'][j] <= nivel:
                al = 'stop'
                txt += f' **A mínima ({fmt(d["l"][j])}) chegou {rot} ({fmt(nivel)}): confira se a ordem foi executada e registre a venda.**'
                resumo.append(f'{p.sym}: chegou {rot}'); stops.append(p.sym)
        if al is None and bars >= C.MAXBARS:   # o backtest sai no fechamento do 260º pregão
            al = 'vender' if parcial else 'saida'; saidas.append(p.sym); resumo.append(f'{p.sym}: saída por tempo')
            txt += f' **Saída por tempo ({C.MAXBARS} pregões): vender no fechamento.**'
        elif bars >= C.MAXBARS - 5 and al is None: txt += f' Saída por tempo em {C.MAXBARS - bars} pregões.'
        if not parcial and al is None and p.sym not in atras:   # ordem de venda do próximo pregão
            g, ks, hi, g_gap = venda_stop(d, e, j); vendas[p.sym] = (g, hi, g_gap)
            sobe = g is not None and g > st
            txt += f'\n  - Venda para {prox}: ' + (f'**venda stop {fmt(g)}** (sinal: {", ".join(ks)}; só vale nesse pregão)' if sobe else
                    f'sem sinal novo, fica o stop {fmt(st)}')
            txt += f'. Se abrir acima de {fmt(hi)} (máxima de {fech:%d/%m}): venda stop {fmt(g_gap)}.'
            if sobe: resumo.append(f'{p.sym}: venda stop {fmt(g)}')
            vd = dict(preco=float(g) if sobe else None, sinais=ks if sobe else [], maxima=float(hi), gap=float(g_gap))
        elif parcial and al is None and nivel is not None:
            txt += f' Venda stop de hoje: {fmt(nivel)} ({"o próprio stop" if por == "stop" else "sinal de venda"}), não atingida.'
        pos_info.append(dict(sym=p.sym, setup=NOME.get(p.gatilho, p.gatilho), qtd=int(p.qtd), entrada=float(p.entrada),
                             stop=st, data=str(p.data), ultimo=float(c), pregoes=bars, alerta=al, minima=float(d['l'][j]),
                             abertura=float(d['o'][j]), nivel=None if nivel is None else float(nivel), por=por, venda=vd))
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
        for kind, px, st, cond, canc in ordens(sym, d, s):
            if st >= px: continue
            q, q2 = qtd(px, st, livre)
            ped.append((sym, kind, px, st, q, q2, cond, canc))
    if not ped: linhas.append('Nenhuma.')
    for sym, kind, px, st, q, q2, cond, canc in ped:
        txt = f'- **{sym} — {NOME[kind]}**: compra stop {fmt(px)}' + (f' ({cond})' if cond else '') + f', stop {fmt(st)}, '
        txt += f'**{q} ações** (risco {q * (px - st):.0f} USD, posição {fmt(q * px)} USD)'
        if q2 < q: txt += f'; caixa livre só paga **{q2}**' if q2 >= 1 else '; **sem caixa para 1 ação**'
        txt += '.'
        if canc is not None: txt += f' Cancelar se perder {fmt(canc)} antes de comprar (ou se abrir abaixo).'
        hit = est = None
        if parcial and ult > fech:   # já tem candle do dia: foi atingida?
            row = D[sym][D[sym].date == ult].iloc[0]
            est = estado_ordem(row, kind, px, canc); hit = est in ('atingida', 'duvida')
            txt += f' Hoje: máx. {fmt(row.h)}, mín. {fmt(row.l)}' + {
                'atingida': ' → **ordem atingida, registre a compra se executou**', 'nao': ' (não atingida)',
                'duvida': ' → **chegou ao gatilho e também perdeu a mínima: só vale se a compra veio antes. Se executou, registre**',
                'cancelada': ' → **perdeu a mínima antes do gatilho: cancele a ordem se ainda está na corretora**'}[est]
            if hit: resumo.append(f'{sym} {NOME[kind]} atingida' + (' (conferir cancelamento)' if est == 'duvida' else ''))
            if est == 'cancelada': resumo.append(f'cancelar {sym} {NOME[kind]}')
        linhas.append(txt)
        ord_info.append(dict(sym=sym, setup=NOME[kind], gap=kind == 'gap', preco=px, stop=st, qtd=q, qtd_caixa=q2,
                             condicao=cond, atingida=hit, cancela=canc, estado=est))
    novos = [p for p in ped if p[1] != 'gap']
    if novos and not parcial: resumo.append('ordens: ' + ', '.join(f'{p[0]} {NOME[p[1]]} {fmt(p[2])} x{p[4]}' for p in novos))
    if len(ped) > 1: linhas.append('\nCaixa compartilhado: se mais de uma ordem executar, a segunda usa o caixa que sobrar (o backtest reduz a quantidade).')
    gaps = [p[0] for p in ped if p[1] == 'gap']
    if gaps: resumo.append(f'gap armado em {len(gaps)}')
    if ped or len(P): linhas.append('\nSaída por sinal: depois da compra, o scan diz a cada dia a venda stop do pregão seguinte (0,01 abaixo da mínima do candle com gatilho de venda).')
    linhas.append('\n_Regras do backtest, não recomendação de investimento. Confira preços e quantidades antes de enviar as ordens._')
    txt = '\n'.join(linhas)
    out = dict(pool=pool_f, livre=livre, ordens=ped, saidas=saidas, stops=stops, vendas=vendas, fech=fech)
    if quieto: return out
    ctx = dict(momento=momento, agora=agora, ult=ult, fech=fech, parcial=parcial, atras=atras, pool=pool_f,
               pool_ev=[(a, t, m) for _, a, t, m in evf] if not parcial else [],
               pool_prov=sorted(PM[ult]) if parcial and ult in PM and sorted(PM[ult]) != pool_f else None,
               banca=BANCA, realizado=float(T.pnl.astype(float).sum()) if len(T) else 0.0, livre=float(livre),
               posicoes=pos_info, ordens=ord_info)
    ctx['pool_info'] = cotacoes(pool_f, D, fech)
    ctx['dia'] = resultado_dia(D, PM, fech, P, T) if momento == 'pos' and not parcial else None
    try:   # você x robô (src/robo.py); um erro aqui não para o scan
        import robo; ctx['robo'] = robo.compara(D, fech)
    except Exception as e:
        ctx['robo'] = None; print(f'ROBO: erro na comparação, {type(e).__name__}: {e}')
    if not painel_so:
        os.makedirs(os.path.join(RESULTS, 'alertas'), exist_ok=True)
        f = os.path.join(RESULTS, 'alertas', f'{agora:%Y-%m-%d_%H%M}_{momento}.md'); open(f, 'w').write(txt)
        print(txt); print(f'\narquivo: {f}')
        print('RESUMO: ' + (f'{momento} {agora:%d/%m %H:%M} NY — ' + ('; '.join(resumo) if resumo else 'sem novidades')))
        import email_alerta as EM
        fh = f[:-3] + '.html'; open(fh, 'w').write(EM.html(ctx))
        print(f'HTML: {fh}')
        print('ASSUNTO: ' + EM.assunto(ctx))
    try:   # dados do painel web (src/painel.py); um erro aqui não para o scan
        import painel; painel.grava(ctx, D, ev, PM)
    except Exception as e:
        print(f'PAINEL: erro {type(e).__name__}: {e}')
    return out

def registra_compra(sym, q, px, st, g, data):
    assert g in KINDS, f'gatilho {g}: use {", ".join(KINDS)}'
    P = le(POS, PCOLS); assert sym not in set(P.sym), f'{sym} já tem posição aberta'
    P = pd.concat([P, pd.DataFrame([[sym, g, data, px, st, q]], columns=PCOLS)]); grava(P, POS)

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
        registra_compra(sym, q, px, st, g, data)
        print(f'compra registrada: {sym} {q} x {px} stop {st} ({g}); saída por sinal de venda a partir do próximo pregão')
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
