"""E-mail do scan em HTML (src/alerta.py chama html() e assunto() com os dados do scan).
Só HTML com estilos inline e tabelas, sem imagens nem CSS externo: é o que o Gmail mostra igual no celular e no computador.
O conector do Gmail apaga "background:" e mantém "background-color:" e bgcolor (testado em 15/12/2026): use só esses dois.
enxuga() encurta o HTML, porque quem envia é um agente que precisa copiá-lo inteiro.
Assunto: [AÇÃO] quando há algo a fazer (ordens a enviar, venda, stop a conferir, compra a registrar); [ok] quando não há;
[ERRO] quando faltam dados. Depois a etiqueta, o momento (Pré, Fim, Pós), a data e o resumo em poucas palavras."""
import html as H, re

AZUL_ESC, CINZA, CINZA_CL, FUNDO, BORDA = '#0f172a', '#64748b', '#94a3b8', '#f1f5f9', '#e2e8f0'
VERDE, VERMELHO, AMBAR, AZUL, ROXO = '#16a34a', '#dc2626', '#d97706', '#2563eb', '#7c3aed'
FONTE = "font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
MOMENTO = {'pre': ('Pré', 'Antes da abertura'), 'fim': ('Fim', 'Antes do fechamento'), 'pos': ('Pós', 'Depois do fechamento')}
DIA = 'seg ter qua qui sex sáb dom'.split()
COR_SETUP = {'Inside': AMBAR, 'Trap MM50': AZUL, 'Gap': '#0891b2'}

def f2(x): return f'{x:,.2f}'
def f0(x): return f'{x:,.0f}'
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
    st = f'color:{cor};background-color:#ffffff;border:1px solid {cor}' if claro else f'color:#ffffff;background-color:{cor}'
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

def cartao(corpo, borda=BORDA, fundo='#ffffff'):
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
                      'Se executou, registre a compra.'))
    if not ctx['parcial'] and O:
        quando = 'antes da abertura de hoje' if m == 'pre' else 'para amanhã, antes da abertura'
        n = sum(not x['gap'] for x in O); g = sum(x['gap'] for x in O)
        txt = ', '.join(s for s in (f"{n} {'ordem' if n == 1 else 'ordens'} de compra stop" if n else '',
                                    f"{g} {'ordem' if g == 1 else 'ordens'} de gap (condicionais à abertura)" if g else '') if s)
        L.append((selo('ENVIAR', VERDE), f'{txt} {quando}. Detalhes abaixo.'))
    nada = not L
    if nada: L.append((selo('NADA', CINZA_CL), 'Nada a fazer agora.'))
    rows = ''.join(f'<tr><td style="padding:6px 10px 6px 0;vertical-align:top;width:1%">{s}</td>'
                   f'<td style="padding:6px 0;font-size:14px;color:{AZUL_ESC};line-height:1.45">{t}</td></tr>' for s, t in L)
    return cartao(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>',
                  BORDA if nada else '#fde68a', '#ffffff' if nada else '#fffbeb')

def _banca(ctx):
    P = ctx['posicoes']; banca = ctx['banca'] + ctx['realizado']
    cores = [VERDE, AZUL, ROXO, AMBAR, '#0891b2', '#db2777']
    partes = [(x['qtd'] * x['entrada'] / banca, cores[i % len(cores)]) for i, x in enumerate(P)]
    aberto = sum(x['qtd'] * (x['ultimo'] - x['entrada']) for x in P)
    kpi = lambda rot, val, cor=AZUL_ESC: (f'<td style="padding:0 8px 0 0;vertical-align:top"><div style="font-size:11px;color:{CINZA}">{rot}</div>'
                                         f'<div style="font-size:20px;font-weight:700;color:{cor}">{val}</div></td>')
    cr = VERDE if ctx['realizado'] > 0 else VERMELHO if ctx['realizado'] < 0 else AZUL_ESC
    ca = VERDE if aberto > 0 else VERMELHO if aberto < 0 else AZUL_ESC
    k = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
         + kpi('Caixa livre', f"{f0(ctx['livre'])}") + kpi('Realizado', f"{ctx['realizado']:+,.0f}", cr)
         + kpi('Em aberto', f"{aberto:+,.0f}", ca) + kpi('Banca', f0(banca)) + '</tr></table>')
    leg = ''.join(f'<span style="font-size:12px;color:{CINZA};margin-right:12px;white-space:nowrap">'
                  f'<span style="display:inline-block;width:9px;height:9px;border-radius:2px;background-color:{c}"></span> '
                  f"{e(x['sym'])} {f0(x['qtd'] * x['entrada'])}</span>" for (fr, c), x in zip(partes, P))
    leg += (f'<span style="font-size:12px;color:{CINZA};white-space:nowrap"><span style="display:inline-block;width:9px;'
            f'height:9px;border-radius:2px;background-color:{BORDA}"></span> caixa {f0(ctx["livre"])}</span>')
    return cartao(k + f'<div style="height:12px"></div>{barra(partes, 14)}<div style="margin-top:7px">{leg}</div>'
                  f'<div style="font-size:11px;color:{CINZA_CL};margin-top:6px">USD. Banca {f0(ctx["banca"])} + realizado; caixa = banca − posições pelo preço de entrada.</div>')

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
        dia = 'amanhã' if ctx['momento'] == 'pos' else 'hoje'; cels = cx('stop', f2(x['stop']), VERMELHO)
        if v:
            cels += cx(f'venda stop {dia}', f2(v['preco']) if v['preco'] is not None else 'só o stop', VERMELHO if v['preco'] is not None else CINZA)
            cels += cx(f'se abrir acima de {f2(v["maxima"])}', f'venda stop {f2(v["gap"])}', '#0891b2')
        elif x['nivel'] is not None: cels += cx('venda stop de hoje', f2(x['nivel']), VERMELHO)
        saida = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:10px;background-color:{FUNDO};border-radius:6px"><tr>{cels}</tr></table>')
        alerta = {'stop': selo('STOP?', VERMELHO), 'vender': selo('VENDER HOJE', VERMELHO), 'saida': selo('SAIR', VERMELHO)}.get(x['alerta'], '')
        corpo = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                 f'<td style="font-size:17px;font-weight:700;color:{AZUL_ESC}">{e(x["sym"])} '
                 f'{selo(x["setup"], COR_SETUP.get(x["setup"], CINZA), True)} {alerta}</td>'
                 f'<td align="right" style="font-size:17px;font-weight:700;color:{cor}">{pnl:+,.0f} USD</td></tr>'
                 f'<tr><td style="font-size:12px;color:{CINZA};padding-top:2px">{x["qtd"]} {"ação" if x["qtd"] == 1 else "ações"} a {f2(x["entrada"])} desde {e(x["data"][8:10] + "/" + x["data"][5:7])} '
                 f'· {x["pregoes"]} pregões · stop {f2(x["stop"])}</td>'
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
        if x['atingida'] is not None: st = ' ' + (selo('ATINGIDA', AMBAR) if x['atingida'] else selo('não atingida', CINZA_CL, True))
        cond = (f'<div style="font-size:12px;color:#0891b2;margin-top:3px">só vale se abrir abaixo de {f2(x["preco"] - 0.01)}</div>' if x['gap'] else '')
        caixa = ''
        if q2 < q: caixa = (f'<div style="font-size:12px;color:{AMBAR};margin-top:3px">' +
                            (f'o caixa livre só paga {q2} {"ação" if q2 == 1 else "ações"}' if q2 >= 1 else 'sem caixa livre para 1 ação') + '</div>')
        corpo = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                 f'<td style="vertical-align:top"><span style="font-size:17px;font-weight:700;color:{AZUL_ESC}">{e(x["sym"])}</span> '
                 f'{selo(x["setup"], COR_SETUP.get(x["setup"], CINZA), True)}{st}{cond}{caixa}</td>'
                 f'<td align="right" style="vertical-align:top;white-space:nowrap">'
                 f'<div style="font-size:11px;color:{CINZA}">compra stop</div><div style="font-size:17px;font-weight:700;color:{VERDE}">{f2(x["preco"])}</div></td></tr></table>'
                 f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:8px;background-color:{FUNDO};border-radius:6px"><tr>'
                 + ''.join(f'<td style="padding:6px 8px"><div style="font-size:10px;color:{CINZA};text-transform:uppercase;letter-spacing:.5px">{r}</div>'
                           f'<div style="font-size:14px;font-weight:700;color:{c}">{v}</div></td>'
                           for r, v, c in (('stop', f2(x['stop']), VERMELHO), ('qtd', f'{q}', AZUL_ESC),
                                           ('risco', f0(q * (x['preco'] - x['stop'])), AZUL_ESC), ('posição', f0(pos), AZUL_ESC)))
                 + '</tr></table>')
        out += cartao(corpo)
    if len(O) > 1:
        out += (f'<div style="font-size:11px;color:{CINZA};margin:-2px 2px 0">Caixa compartilhado: se mais de uma ordem executar, '
                'a segunda usa o caixa que sobrar. Valores em USD.</div>')
    return out

def _pool(ctx):
    chips = ''
    entrou = {a for a, t, _ in ctx['pool_ev'] if t == 'entra'}
    for s in ctx['pool']:
        cor = VERDE if s in entrou else AZUL_ESC
        chips += (f'<span style="display:inline-block;border:1px solid {cor};color:{cor};border-radius:16px;padding:4px 12px;'
                  f'font-size:13px;font-weight:700;margin:0 6px 6px 0">{e(s)}{" ▲" if s in entrou else ""}</span>')
    ev = ''.join(f'<div style="font-size:12px;color:{VERDE if t == "entra" else VERMELHO};margin-top:2px">'
                 f'{"▲" if t == "entra" else "▼"} {e(a)} {"entrou" if t == "entra" else "saiu"}: {e(m)}</div>' for a, t, m in ctx['pool_ev'])
    prov = ''
    if ctx['pool_prov']:
        prov = (f'<div style="font-size:12px;color:{AMBAR};margin-top:6px">Se fechar como está agora, o pool fica: '
                f'{e(", ".join(ctx["pool_prov"]))}</div>')
    return cartao(chips + ev + prov)

def enxuga(h):
    h = h.replace(' role="presentation"', '').replace('#ffffff', '#fff')
    h = re.sub(r'(#)([0-9a-f])\2([0-9a-f])\3([0-9a-f])\4(?=[;" ])', r'\1\2\3\4', h)
    return h.replace('padding:0 8px 0 0;vertical-align:top', 'padding-right:8px').replace(';font-weight:700', ';font-weight:bold')

def html(ctx):
    m = ctx['momento']; ag = ctx['agora']; tag = assunto(ctx)[1:].split(']')[0]
    cor_tag = {'AÇÃO': AMBAR, 'ok': VERDE, 'ERRO': VERMELHO}[tag]
    dados = f"dados até {ctx['ult']:%d/%m}" + (' (candle em formação)' if ctx['parcial'] else ' (fechado)')
    topo = (f'<tr><td bgcolor="{AZUL_ESC}" style="background-color:{AZUL_ESC};padding:20px 24px;border-radius:12px 12px 0 0">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td><div style="margin-bottom:10px"><span style="background-color:{cor_tag};color:#ffffff;border-radius:6px;'
            f'padding:4px 10px;font-size:12px;font-weight:700">{e(tag)}</span></div>'
            f'<div style="font-size:11px;color:{CINZA_CL};letter-spacing:2px;font-weight:700">CAMPANHAS · INSIDE + TRAP MM50 + GAP · RISCO 70</div>'
            f'<div style="font-size:22px;color:#ffffff;font-weight:700;margin-top:4px">{MOMENTO[m][1]}</div>'
            f'<div style="font-size:13px;color:{CINZA_CL};margin-top:3px">{DIA[ag.weekday()]} {ag:%d/%m/%Y} · {ag:%H:%M} Nova York · {dados}</div></td>'
            f'</tr></table></td></tr>')
    erro = ''
    if ctx['atras']:
        erro = secao('Atenção', cartao(f'<span style="font-size:14px;color:{VERMELHO}">Dados incompletos em <b>{e(", ".join(ctx["atras"]))}</b>. '
                                       'O pool pode estar errado e essas ações ficam sem ordens.</span>', VERMELHO, '#fef2f2'))
    s_ord = 'Ordens para amanhã' if m == 'pos' and not ctx['parcial'] else 'Ordens de hoje'
    corpo = (topo + erro + secao('O que fazer', _acoes(ctx)) + secao(s_ord, _ordens(ctx))
             + secao('Posições abertas', _posicoes(ctx)) + secao('Banca', _banca(ctx))
             + secao(f"Pool no fechamento de {ctx['fech']:%d/%m}", _pool(ctx)))
    rodape = (f'<tr><td style="padding:18px 24px 22px 24px;font-size:11px;color:{CINZA};line-height:1.5">'
              'Para registrar uma execução, escreva numa sessão do Claude Code (repositório trade-alert-system): '
              '<i>comprei QTD SYM a PRECO, stop STOP, gatilho inside|trapmm|gap</i> ou <i>vendi SYM a PRECO</i>.<br>'
              'Regras do backtest, não recomendação de investimento. Confira preços e quantidades antes de enviar as ordens.</td></tr>')
    return enxuga(f'<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>'
            f'<body style="margin:0;padding:0;background-color:{FUNDO}"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="background-color:{FUNDO};{FONTE}"><tr><td align="center" style="padding:16px 8px">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:640px;background-color:#ffffff;'
            f'border-radius:12px">{corpo}{rodape}</table></td></tr></table></body></html>')
