"""E-mail do scan em HTML (src/alerta.py chama html() e assunto() com os dados do scan).
Só HTML com estilos inline e tabelas, sem imagens nem CSS externo: é o que o Gmail mostra igual no celular e no computador.
O conector do Gmail apaga "background:" e mantém "background-color:" e bgcolor (testado em 15/12/2026): use só esses dois.
enxuga() encurta o HTML, porque quem envia é um agente que precisa copiá-lo inteiro.
Assunto: [AÇÃO] quando há algo a fazer (ordens a enviar, venda, stop a conferir, compra a registrar); [ok] quando não há;
[ERRO] quando faltam dados. Depois a etiqueta, o momento (Pré, Fim, Pós), a data e o resumo em poucas palavras."""
import html as H, re

# paleta escura: página, corpo do e-mail, cartão, faixa dentro do cartão e topo
PAGINA, CORPO, CARTAO, FUNDO, TOPO = '#060a13', '#0d1424', '#151f33', '#1e2a42', '#03060d'
TEXTO, CINZA, CINZA_CL, BORDA, ESCURO = '#e8edf5', '#a9b6ca', '#8593aa', '#2c3b57', '#0b1120'   # ESCURO: texto sobre selo colorido
VERDE, VERMELHO, AMBAR, AZUL, ROXO, CIANO = '#4ade80', '#f87171', '#fbbf24', '#60a5fa', '#a78bfa', '#22d3ee'
FONTE = "font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
MOMENTO = {'pre': ('Pré', 'Antes da abertura'), 'fim': ('Fim', 'Antes do fechamento'), 'pos': ('Pós', 'Depois do fechamento')}
DIA = 'seg ter qua qui sex sáb dom'.split()
COR_SETUP = {'Inside': AMBAR, 'Trap MM50': AZUL, 'Gap': CIANO}

def f2(x): return f'{x:,.2f} USD'
def f0(x): return f'{x:,.0f} USD'
def e(x): return H.escape(str(x))

# ---------- assunto ----------
def _partes(ctx):
    P, O = ctx['posicoes'], ctx['ordens']
    p = []
    for x in P:
        if x['alerta'] == 'stop': p.append(f"stop? {x['sym']}")
    for x in P:
        if x['alerta'] == 'vender': p.append(f"vender {x['sym']}")
        elif x['alerta'] == 'saida': p.append(f"sair {x['sym']}")
    vs = [x['sym'] for x in P if x['venda'] and x['venda']['preco'] is not None]
    if vs: p.append('venda stop ' + ', '.join(vs))
    reg = [x['sym'] for x in O if x['atingida']]
    if reg: p.append('registrar ' + ', '.join(dict.fromkeys(reg)))
    canc = [x['sym'] for x in O if x['estado'] == 'cancelada']
    if canc: p.append('cancelar ' + ', '.join(dict.fromkeys(canc)))
    if not ctx['parcial']:   # pre e pos: ordens a enviar (no fim as ordens já são as de hoje)
        n, g = sum(not x['gap'] for x in O), sum(x['gap'] for x in O)
        o = ' + '.join(s for s in (f"{n} {'ordem' if n == 1 else 'ordens'}" if n else '', f"{g} {'gap' if g == 1 else 'gaps'}" if g else '') if s)
        if o: p.append(o)
    return p

def assunto(ctx):
    p = _partes(ctx)
    tag = 'ERRO' if ctx['atras'] else ('AÇÃO' if p else 'ok')
    if ctx['atras']: p = ['dados incompletos'] + p
    return f"[{tag}] {MOMENTO[ctx['momento']][0]} {ctx['agora']:%d/%m} · " + (' · '.join(p) if p else 'nada a fazer')

# ---------- peças ----------
def selo(txt, cor, claro=False):
    st = f'color:{cor};border:1px solid {cor}' if claro else f'color:{ESCURO};background-color:{cor}'
    return (f'<span style="{st};border-radius:4px;padding:2px 7px;font-size:11px;font-weight:700;'
            f'letter-spacing:.4px;white-space:nowrap">{e(txt)}</span>')

def barra(partes, altura=10):
    """partes = [(fração 0-1, cor)]; o resto fica cinza claro"""
    tds, tot = '', 0.0
    for fr, cor in partes:
        fr = max(0.0, min(1.0 - tot, fr))
        if fr >= 0.003: tds += f'<td style="width:{100 * fr:.1f}%;background-color:{cor or BORDA};height:{altura}px;font-size:0;line-height:0">&nbsp;</td>'
        tot += fr
    if tot < 0.995: tds += f'<td style="width:{100 * (1 - tot):.1f}%;background-color:{BORDA};height:{altura}px;font-size:0;line-height:0">&nbsp;</td>'
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="border-collapse:separate;border-radius:5px;overflow:hidden"><tr>{tds}</tr></table>')

def secao(titulo, corpo, extra=''):
    return (f'<tr><td style="padding:22px 24px 0 24px">'
            f'<div style="font-size:12px;font-weight:700;color:{CINZA};letter-spacing:1px;text-transform:uppercase;'
            f'margin-bottom:10px">{e(titulo)}{extra}</div>{corpo}</td></tr>')

def cartao(corpo, borda=BORDA, fundo=CARTAO):
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:{fundo};'
            f'border:1px solid {borda};border-radius:10px;margin-bottom:10px"><tr><td style="padding:12px 14px">{corpo}</td></tr></table>')

# ---------- seções ----------
def _porque(x):
    if x['nivel'] is not None and x['abertura'] <= x['nivel']:
        return f"(abriu em {f2(x['abertura'])}, abaixo {'do stop' if x['por'] == 'stop' else 'da venda stop por sinal'} de {f2(x['nivel'])})."
    return '(260 pregões: saída por tempo).'

def _acoes(ctx):
    P, O, m = ctx['posicoes'], ctx['ordens'], ctx['momento']
    L = []
    for x in P:
        if x['alerta'] == 'stop':
            L.append((selo('STOP?', VERMELHO), f"<b>{e(x['sym'])}</b>: a mínima ({f2(x['minima'])}) chegou {'no stop' if x['por'] == 'stop' else 'na venda stop por sinal'} ({f2(x['nivel'])}). "
                      'Confira se a ordem executou e registre a venda.'))
        elif x['alerta'] == 'vender':
            L.append((selo('VENDER', VERMELHO), f"<b>{e(x['sym'])}</b> no fechamento de hoje, {x['qtd']} ações "
                      + _porque(x)))
        elif x['alerta'] == 'saida':
            L.append((selo('SAIR', VERMELHO), f"<b>{e(x['sym'])}</b> {_porque(x)} "
                      'O backtest vende no fechamento; se não vendeu, venda na abertura.'))
    quando_v = 'amanhã' if m == 'pos' else 'hoje'
    for x in P:
        v = x['venda']
        if v and v['preco'] is not None:
            L.append((selo('VENDA STOP', VERMELHO), f"<b>{e(x['sym'])}</b>: venda stop {f2(v['preco'])} só para {quando_v}, {x['qtd']} "
                      f"{'ação' if x['qtd'] == 1 else 'ações'} (sinal: {e(', '.join(v['sinais']))})."))
    for x in O:
        if x['atingida']:
            L.append((selo('REGISTRAR', AMBAR), f"<b>{e(x['sym'])}</b> {e(x['setup'])}: a ordem de {f2(x['preco'])} foi atingida hoje. "
                      + (f"A ação também perdeu a mínima de {f2(x['cancela'])}: pela regra, só vale se a compra veio antes. " if x['estado'] == 'duvida' else '')
                      + 'Se executou, registre a compra.'))
        elif x['estado'] == 'cancelada':
            L.append((selo('CANCELAR', VERMELHO), f"<b>{e(x['sym'])}</b> {e(x['setup'])}: perdeu a mínima de {f2(x['cancela'])} antes do gatilho. "
                      f"Cancele a compra de {f2(x['preco'])} se ainda estiver na corretora."))
    if not ctx['parcial'] and O:
        quando = 'antes da abertura de hoje' if m == 'pre' else 'para amanhã, antes da abertura'
        n = sum(not x['gap'] for x in O); g = sum(x['gap'] for x in O)
        txt = ', '.join(s for s in (f"{n} {'ordem' if n == 1 else 'ordens'} de compra stop" if n else '',
                                    f"{g} {'ordem' if g == 1 else 'ordens'} de gap (condicionais à abertura)" if g else '') if s)
        L.append((selo('ENVIAR', VERDE), f'{txt} {quando}. Detalhes abaixo.' + (' Inside e Trap MM50: cancele a ordem se a ação perder a mínima indicada antes da compra.'
                  if any(x['cancela'] is not None for x in O) else '')))
    nada = not L
    if nada: L.append((selo('NADA', CINZA_CL), 'Nada a fazer agora.'))
    rows = ''.join(f'<tr><td style="padding:6px 10px 6px 0;vertical-align:top;width:1%">{s}</td>'
                   f'<td style="padding:6px 0;font-size:14px;color:{TEXTO};line-height:1.45">{t}</td></tr>' for s, t in L)
    return cartao(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>',
                  BORDA if nada else '#8a6d1f', CARTAO if nada else '#2a2310')

def _banca(ctx):
    P = ctx['posicoes']; banca = ctx['banca'] + ctx['realizado']
    cores = [VERDE, AZUL, ROXO, AMBAR, CIANO, '#db2777']
    partes = [(x['qtd'] * x['entrada'] / banca, cores[i % len(cores)]) for i, x in enumerate(P)]
    aberto = sum(x['qtd'] * (x['ultimo'] - x['entrada']) for x in P)
    kpi = lambda rot, val, cor=TEXTO: (f'<td style="padding:0 8px 0 0;vertical-align:top"><div style="font-size:11px;color:{CINZA}">{rot}</div>'
                                         f'<div style="font-size:15px;font-weight:700;color:{cor};white-space:nowrap">{val}</div></td>')
    cr = VERDE if ctx['realizado'] > 0 else VERMELHO if ctx['realizado'] < 0 else TEXTO
    ca = VERDE if aberto > 0 else VERMELHO if aberto < 0 else TEXTO
    k = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
         + kpi('Caixa livre', f"{f0(ctx['livre'])}") + kpi('Realizado', f"{ctx['realizado']:+,.0f} USD", cr)
         + kpi('Em aberto', f"{aberto:+,.0f} USD", ca) + kpi('Sem as abertas', f0(banca)) + '</tr></table>')
    leg = ''.join(f'<span style="font-size:12px;color:{CINZA};margin-right:12px;white-space:nowrap">'
                  f'<span style="display:inline-block;width:9px;height:9px;border-radius:2px;background-color:{c}"></span> '
                  f"{e(x['sym'])} {f0(x['qtd'] * x['entrada'])}</span>" for (fr, c), x in zip(partes, P))
    leg += (f'<span style="font-size:12px;color:{CINZA};white-space:nowrap"><span style="display:inline-block;width:9px;'
            f'height:9px;border-radius:2px;background-color:{BORDA}"></span> caixa {f0(ctx["livre"])}</span>')
    return cartao(k + f'<div style="height:12px"></div>{barra(partes, 14)}<div style="margin-top:7px">{leg}</div>'
                  f'<div style="font-size:11px;color:{CINZA_CL};margin-top:6px">Banca {f0(ctx["banca"])} + realizado; caixa = banca − posições pelo preço de entrada.</div>')

def _posicoes(ctx):
    P = ctx['posicoes']
    if not P: return cartao(f'<span style="font-size:14px;color:{CINZA}">Nenhuma posição aberta.</span>')
    out = ''
    for x in P:
        risco = x['entrada'] - x['stop']; R = (x['ultimo'] - x['entrada']) / risco if risco > 0 else 0
        pnl = x['qtd'] * (x['ultimo'] - x['entrada']); cor = VERDE if pnl >= 0 else VERMELHO
        # régua de -1R (stop) a +4R
        fr = (max(-1, min(4, R)) + 1) / 5
        regua = barra([(fr, cor)], 8)
        v = x['venda']; cx = lambda rot, val, cor: (f'<td style="padding:6px 8px;vertical-align:top"><div style="font-size:10px;color:{CINZA};text-transform:uppercase;'
            f'letter-spacing:.5px">{rot}</div><div style="font-size:14px;font-weight:700;color:{cor}">{val}</div></td>')
        dia = 'amanhã' if ctx['momento'] == 'pos' else 'hoje'; cels = cx('stop', f2(x['stop']), VERMELHO + ';white-space:nowrap')
        if v:
            cels += cx(f'venda stop {dia}', f2(v['preco']) if v['preco'] is not None else 'só o stop', VERMELHO if v['preco'] is not None else CINZA)
            cels += cx(f'se abrir acima de {f2(v["maxima"])}', f'venda stop {f2(v["gap"])}', CIANO)
        elif x['nivel'] is not None: cels += cx('venda stop de hoje', f2(x['nivel']), VERMELHO)
        saida = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:10px;background-color:{FUNDO};border-radius:6px"><tr>{cels}</tr></table>')
        alerta = {'stop': selo('STOP?', VERMELHO), 'vender': selo('VENDER HOJE', VERMELHO), 'saida': selo('SAIR', VERMELHO)}.get(x['alerta'], '')
        corpo = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                 f'<td style="font-size:17px;font-weight:700;color:{TEXTO}">{e(x["sym"])} '
                 f'{selo(x["setup"], COR_SETUP.get(x["setup"], CINZA), True)} {alerta}</td>'
                 f'<td align="right" style="font-size:17px;font-weight:700;color:{cor};white-space:nowrap">{pnl:+,.0f} USD</td></tr>'
                 f'<tr><td style="font-size:12px;color:{CINZA};padding-top:2px">{x["qtd"]} {"ação" if x["qtd"] == 1 else "ações"} a {f2(x["entrada"])} desde {e(x["data"][8:10] + "/" + x["data"][5:7])} '
                 f'· {x["pregoes"]} {"pregão" if x["pregoes"] == 1 else "pregões"} · stop {f2(x["stop"])}</td>'
                 f'<td align="right" style="font-size:12px;color:{CINZA}">último {f2(x["ultimo"])} ({100 * (x["ultimo"] / x["entrada"] - 1):+.1f}%)</td></tr></table>'
                 f'<div style="font-size:11px;color:{CINZA};margin:10px 0 3px">Resultado em R: <b style="color:{cor}">{R:+.1f}R</b> '
                 f'<span style="color:{CINZA_CL}">(régua do stop, −1R, até +4R)</span></div>{regua}'
                 + saida)
        out += cartao(corpo, VERMELHO if x['alerta'] else BORDA)
    return out

def _ordens(ctx):
    O = ctx['ordens']
    if not O: return cartao(f'<span style="font-size:14px;color:{CINZA}">Nenhuma ordem.</span>')
    out = ''
    for x in sorted(O, key=lambda x: (x['gap'], x['sym'])):
        q, q2 = x['qtd'], x['qtd_caixa']; pos = q * x['preco']
        st = ''
        if x['atingida'] is not None: st = ' ' + (selo('ATINGIDA', AMBAR) if x['atingida'] else selo('CANCELADA', VERMELHO) if x['estado'] == 'cancelada' else selo('não atingida', CINZA_CL, True))
        cond = (f'<div style="font-size:12px;color:{CIANO};margin-top:3px">só vale se abrir abaixo de {f2(x["preco"] - 0.01)}</div>' if x['gap'] else '')
        if x['cancela'] is not None:
            cond = f'<div style="font-size:12px;color:{AMBAR};margin-top:3px">cancele se perder {f2(x["cancela"])} antes da compra</div>'
        caixa = ''
        if q2 < q: caixa = (f'<div style="font-size:12px;color:{AMBAR};margin-top:3px">' +
                            (f'o caixa livre só paga {q2} {"ação" if q2 == 1 else "ações"}' if q2 >= 1 else 'sem caixa livre para 1 ação') + '</div>')
        corpo = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                 f'<td style="vertical-align:top"><span style="font-size:17px;font-weight:700;color:{TEXTO}">{e(x["sym"])}</span> '
                 f'{selo(x["setup"], COR_SETUP.get(x["setup"], CINZA), True)}{st}{cond}{caixa}</td>'
                 f'<td align="right" style="vertical-align:top;white-space:nowrap">'
                 f'<div style="font-size:11px;color:{CINZA}">compra stop</div><div style="font-size:17px;font-weight:700;color:{VERDE}">{f2(x["preco"])}</div></td></tr></table>'
                 f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:8px;background-color:{FUNDO};border-radius:6px"><tr>'
                 + ''.join(f'<td style="padding:6px 8px"><div style="font-size:10px;color:{CINZA};text-transform:uppercase;letter-spacing:.5px">{r}</div>'
                           f'<div style="font-size:14px;font-weight:700;color:{c}">{v}</div></td>'
                           for r, v, c in (('stop', f2(x['stop']), VERMELHO), ('qtd', f'{q}', TEXTO),
                                           ('risco', f0(q * (x['preco'] - x['stop'])), TEXTO), ('posição', f0(pos), TEXTO)))
                 + '</tr></table>')
        out += cartao(corpo)
    if len(O) > 1:
        out += (f'<div style="font-size:11px;color:{CINZA};margin:-2px 2px 0">Caixa compartilhado: se mais de uma ordem executar, '
                'a segunda usa o caixa que sobrar.</div>')
    return out

def _trocas(ev):
    """painel saiu -> entrou, uma linha por troca"""
    S, N = [(a, m) for a, t, m in ev if t != 'entra'], [(a, m) for a, t, m in ev if t == 'entra']
    def lado(x, rot, cor, fundo):
        if not x: return '<td style="width:46%"></td>'
        return (f'<td style="width:46%;background-color:{fundo};border:1px solid {cor};border-radius:8px;padding:10px 12px;vertical-align:top">'
                f'<div style="font-size:10px;font-weight:700;color:{cor};letter-spacing:1px">{rot}</div>'
                f'<div style="font-size:20px;font-weight:700;color:{TEXTO}">{e(x[0])}</div>'
                f'<div style="font-size:11px;color:{CINZA};line-height:1.4">{e(x[1])}</div></td>')
    out = ''
    for i in range(max(len(S), len(N))):
        sai, entra = S[i] if i < len(S) else None, N[i] if i < len(N) else None
        out += (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:separate;margin-bottom:10px"><tr>'
                + lado(sai, 'SAIU', VERMELHO, '#2e161b')
                + f'<td align="center" style="font-size:20px;color:{CINZA_CL}">{"&#8594;" if sai and entra else ""}</td>'
                + lado(entra, 'ENTROU', VERDE, '#10291d') + '</tr></table>')
    return out

def _pool(ctx):
    prov = ''
    if ctx['pool_prov']:
        prov = (f'<div style="font-size:12px;color:{AMBAR};margin-top:6px">Se fechar como está agora, o pool fica: '
                f'{e(", ".join(ctx["pool_prov"]))}</div>')
    if ctx['parcial']:
        return cartao(''.join(f'<span style="display:inline-block;border:1px solid {TEXTO};color:{TEXTO};border-radius:16px;padding:4px 12px;'
                              f'font-size:13px;font-weight:700;margin:0 6px 6px 0">{e(s)}</span>' for s in ctx['pool']) + prov)
    entrou = {a for a, t, _ in ctx['pool_ev'] if t == 'entra'}; abertas = {x['sym'] for x in ctx['posicoes']}
    linhas = ''
    for i, x in enumerate(ctx['pool_info']):
        st = f'padding:8px 0;font-size:13px;color:{CINZA}' + (f';border-top:1px solid {BORDA}' if i else '')
        cl = VERDE if 'alta' in x['lens'] else VERMELHO if 'baixa' in x['lens'] else CINZA
        marca = (' ' + selo('NOVA', VERDE) if x['sym'] in entrou else '') + (' ' + selo('COMPRADA', AZUL, True) if x['sym'] in abertas else '')
        linhas += (f'<tr><td style="{st}"><b style="font-size:15px;color:{TEXTO}">{e(x["sym"])}</b>{marca}</td>'
                   f'<td style="{st}">LENS <b style="color:{cl}">{e(x["lens"])}</b></td><td align="right" style="{st};white-space:nowrap">{f2(x["ultimo"])}</td>'
                   f'<td align="right" style="{st};width:64px"><b style="color:{VERDE if x["dia"] >= 0 else VERMELHO}">{x["dia"]:+.1f}%</b></td></tr>')
    troca = _trocas(ctx['pool_ev']) if ctx['pool_ev'] else f'<div style="font-size:12px;color:{CINZA};margin-bottom:8px">Nenhuma troca neste fechamento.</div>'
    return troca + cartao(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{linhas}</table>')

def _dia(ctx):
    """resultado do pregão, só com o que o usuário já registrou"""
    D = ctx['dia']; V, A = D['vendas'], D['abertas']
    cor = lambda v: VERDE if v > 0 else VERMELHO if v < 0 else TEXTO
    aviso = ''.join(f'<div style="font-size:12px;color:{AMBAR};margin-top:8px"><b>{e(x["sym"])}</b> {e(x["setup"])}: a ordem de {f2(x["preco"])} foi atingida '
                    + (f'(e perdeu a mínima de {f2(x["cancela"])}: pela regra, só vale se a compra veio antes) ' if x['cancela'] is not None else '')
                    + 'e não há registro. Se executou, me avise e o resultado muda.</div>' for x in D['sem_registro'])
    if not V and not A:
        return cartao(f'<span style="font-size:14px;color:{CINZA}">Nenhuma operação registrada hoje.</span>{aviso}')
    real, ab = sum(x['pnl'] for x in V), sum(x['pnl'] for x in A)
    banca = ctx['banca'] + ctx['realizado'] + sum(x['qtd'] * (x['ultimo'] - x['entrada']) for x in ctx['posicoes'])
    kpi = lambda rot, val, c, sub: (f'<td style="padding:0 8px 0 0;vertical-align:top"><div style="font-size:11px;color:{CINZA}">{rot}</div>'
                                    f'<div style="font-size:17px;font-weight:700;color:{c};white-space:nowrap">{val}</div><div style="font-size:11px;color:{CINZA_CL}">{sub}</div></td>')
    n = lambda k, um, mais: f'{k} {um if k == 1 else mais}'
    k = ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
         + kpi('Realizado hoje', f'{real:+,.2f} USD', cor(real), n(len(V), 'venda', 'vendas'))
         + kpi('Abertas hoje', f'{ab:+,.2f} USD', cor(ab), n(len(A), 'posição', 'posições'))
         + kpi('Banca com abertas', f2(banca), TEXTO, 'no fechamento') + '</tr></table>')
    L = ''
    for x in V:
        L += (f'<tr><td style="padding:8px 0;border-top:1px solid {BORDA};font-size:13px;line-height:1.7;color:{CINZA}">{selo("VENDIDA", CINZA)} <b style="color:{TEXTO}">{e(x["sym"])}</b> '
              f'{e(x["setup"])}, {x["qtd"]} × {f2(x["entrada"])} → {f2(x["saida"])}{" (" + e(x["motivo"]) + ")" if x["motivo"] else ""}</td>'
              f'<td align="right" style="padding:8px 0;border-top:1px solid {BORDA};font-size:14px;white-space:nowrap"><b style="color:{cor(x["pnl"])}">{x["pnl"]:+,.2f} USD</b></td></tr>')
    for x in A:
        L += (f'<tr><td style="padding:8px 0;border-top:1px solid {BORDA};font-size:13px;line-height:1.7;color:{CINZA}">{selo("COMPRADA HOJE" if x["nova"] else "ABERTA", AZUL, True)} '
              f'<b style="color:{TEXTO}">{e(x["sym"])}</b> {"desde a compra" if x["nova"] else "desde o fechamento de ontem"}</td>'
              f'<td align="right" style="padding:8px 0;border-top:1px solid {BORDA};font-size:14px;white-space:nowrap"><b style="color:{cor(x["pnl"])}">{x["pnl"]:+,.2f} USD</b></td></tr>')
    return cartao(k + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:12px">{L}</table>{aviso}'
                  f'<div style="font-size:11px;color:{CINZA_CL};margin-top:6px">Sem corretagem. Só conta o que você já registrou.</div>')

def _robo(ctx):
    """você x robô (src/robo.py), desde o início da comparação"""
    X = ctx['robo']; cor = lambda v: VERDE if v > 0 else VERMELHO if v < 0 else TEXTO
    kpi = lambda rot, v: (f'<td style="padding:0 8px 0 0;vertical-align:top"><div style="font-size:11px;color:{CINZA}">{rot}</div>'
                          f'<div style="font-size:17px;font-weight:700;color:{cor(v)};white-space:nowrap">{v:+,.0f} USD</div></td>')
    k = ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>' + kpi('Você', X['voce']) + kpi('Robô', X['robo'])
         + kpi('34 ações paradas', X['benchmark']) + '</tr></table>')
    lado = lambda t: '—' if t is None else f"{t['qtd']} × {f2(t['entrada'])} <b style=\"color:{cor(t['pnl'])}\">{t['pnl']:+,.0f}</b>"
    st = f'padding:7px 0;border-top:1px solid {BORDA};font-size:12px;color:{CINZA}'
    L = ''.join(f'<tr><td style="{st}"><b style="color:{TEXTO}">{e(t["sym"])}</b> {t["data"][8:10]}/{t["data"][5:7]}<br>{e(t["dif"])}</td>'
                f'<td style="{st}">você<br>{lado(t["voce"])}</td><td style="{st}">robô<br>{lado(t["robo"]) if t["robo"] else "não entrou"}</td></tr>'
                + (f'<tr><td colspan="3" style="padding:0 0 8px 0;font-size:12px;line-height:1.45;color:{CINZA}"><b>Robô:</b> {e(t["porque"])}.</td></tr>' if t.get('porque') else '') for t in X['trades'][:6])
    return cartao(k + (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:12px">{L}</table>' if L else
                       f'<div style="font-size:12px;color:{CINZA};margin-top:10px">Nenhuma compra desde o início.</div>')
                  + f'<div style="font-size:11px;color:{CINZA_CL};margin-top:6px">Desde {X["inicio"][8:10]}/{X["inicio"][5:7]}, com as abertas a mercado. O robô segue o scan à risca, refeito com o 5 min depois do fechamento.' + (f' Falta o 5 min: processado só até {X["ate"][8:10]}/{X["ate"][5:7]}.' if X['atrasado'] else '') + ' Lista completa no painel.</div>')

def enxuga(h):
    h = h.replace(' role="presentation"', '').replace('#ffffff', '#fff')
    h = re.sub(r'(#)([0-9a-f])\2([0-9a-f])\3([0-9a-f])\4(?=[;" ])', r'\1\2\3\4', h)
    return h.replace(';font-weight:700', ';font-weight:bold')

def html(ctx):
    m = ctx['momento']; ag = ctx['agora']; tag = assunto(ctx)[1:].split(']')[0]
    cor_tag = {'AÇÃO': AMBAR, 'ok': VERDE, 'ERRO': VERMELHO}[tag]
    dados = f"dados até {ctx['ult']:%d/%m}" + (' (candle em formação)' if ctx['parcial'] else ' (fechado)')
    topo = (f'<tr><td bgcolor="{TOPO}" style="background-color:{TOPO};padding:20px 24px;border-radius:12px 12px 0 0">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td><div style="margin-bottom:10px"><span style="background-color:{cor_tag};color:{ESCURO};border-radius:6px;'
            f'padding:4px 10px;font-size:12px;font-weight:700">{e(tag)}</span></div>'
            f'<div style="font-size:11px;color:{CINZA_CL};letter-spacing:2px;font-weight:700">CAMPANHAS · INSIDE + TRAP MM50 + GAP · RISCO 70 USD</div>'
            f'<div style="font-size:22px;color:{TEXTO};font-weight:700;margin-top:4px">{MOMENTO[m][1]}</div>'
            f'<div style="font-size:13px;color:{CINZA_CL};margin-top:3px">{DIA[ag.weekday()]} {ag:%d/%m/%Y} · {ag:%H:%M} Nova York · {dados}</div></td>'
            f'</tr></table></td></tr>')
    erro = ''
    if ctx['atras']:
        erro = secao('Atenção', cartao(f'<span style="font-size:14px;color:{VERMELHO}">Dados incompletos em <b>{e(", ".join(ctx["atras"]))}</b>. '
                                       'O pool pode estar errado e essas ações ficam sem ordens.</span>', VERMELHO, '#2e161b'))
    s_ord = 'Ordens para amanhã' if m == 'pos' and not ctx['parcial'] else 'Ordens de hoje'
    fazer, pool = secao('O que fazer', _acoes(ctx)), secao(f"Pool no fechamento de {ctx['fech']:%d/%m}", _pool(ctx))
    resto = secao(s_ord, _ordens(ctx)) + secao('Posições abertas', _posicoes(ctx)) + secao('Banca', _banca(ctx))
    if ctx['dia']: corpo = topo + erro + fazer + secao('Resultado do dia', _dia(ctx)) + (secao('Você × robô', _robo(ctx)) if ctx.get('robo') else '') + pool + resto   # depois do fechamento
    else: corpo = topo + erro + fazer + resto + pool
    rodape = (f'<tr><td style="padding:18px 24px 22px 24px;font-size:11px;color:{CINZA};line-height:1.5">'
              'Para registrar uma execução, escreva numa sessão do Claude Code (repositório trade-alert-system): '
              '<i>comprei QTD SYM a PRECO, stop STOP, gatilho inside|trapmm|gap</i> ou <i>vendi SYM a PRECO</i>.<br>'
              'Regras do backtest, não recomendação de investimento. Confira preços e quantidades antes de enviar as ordens.</td></tr>')
    return enxuga(f'<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="color-scheme" content="dark"><meta name="viewport" content="width=device-width,initial-scale=1"></head>'
            f'<body style="margin:0;padding:0;background-color:{PAGINA}"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'bgcolor="{PAGINA}" style="background-color:{PAGINA};{FONTE}"><tr><td align="center" style="padding:16px 8px">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:640px;background-color:{CORPO};'
            f'border-radius:12px">{corpo}{rodape}</table></td></tr></table></body></html>')
