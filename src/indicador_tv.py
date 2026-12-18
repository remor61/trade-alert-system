"""Gera o indicador "Campanhas ao vivo" (tradingview/campanhas_ao_vivo.pine) com o LENS e o pool embutidos.
O LENS (estado de cada dia, do cache results/lens) entra em blocos de dias seguidos com o mesmo estado e o pool como
intervalos, os dois desde LENS_DESDE (antes disso o indicador não mostra filtro) (em pool no fechamento de A até B). Saída: results/campanhas_ao_vivo.pine (o arquivo do
repositório fica com o bloco DADOS vazio). Use o pool já calculado pelo scan (src/alerta.py) para não repetir a conta.
Depois do último dia embutido (DADOS_ATE) o indicador anda o pool sozinho, com o LENS portado para Pine: a versão que está no
gráfico não precisa ser trocada.
uso: python src/indicador_tv.py [--desde AAAA-MM-DD]"""
import os, sys, datetime as dt
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import pandas as pd
from config import RESULTS
import lens_estados as LE
import pool as PL

ROOT = os.path.dirname(here)
TEMPLATE = os.path.join(ROOT, 'tradingview', 'campanhas_ao_vivo.pine')
SAIDA = os.path.join(RESULTS, 'campanhas_ao_vivo.pine')
LENS_DESDE = dt.date(2026, 1, 1)   # o código vai inteiro na atualização diária: quanto menor, melhor

NYSE = set('CAT GE LLY MA IBM JPM BRK.B V NET'.split())   # as outras são da NASDAQ (igual a src/alerta.py)

def ymd(d): return d.year * 10000 + d.month * 100 + d.day

def bloco(PM, desde=LENS_DESDE, atualizado=None):
    syms = PL.SYMS.split(); dias = sorted(x for x in PM if x >= desde)
    linhas = []
    for s in syms:
        E = LE.carrega(s.replace('.', '_')) or {}
        runs, prev = [], None
        for d in sorted(x for x in E if x >= desde):
            if E[d] != prev: runs.append(f'{ymd(d)}:{int(E[d])}'); prev = E[d]
        if E: runs.append(f'{ymd(max(E) + dt.timedelta(days=1))}:99')
        iv, a = [], None
        for d in dias:
            if s in PM[d] and a is None: a = d
            if s not in PM[d] and a is not None: iv.append(f'{ymd(a)}-{ymd(prev_d)}'); a = None
            prev_d = d
        if a is not None: iv.append(f'{ymd(a)}-99999999')
        L, P = ';'.join(runs), ';'.join(iv)
        quebra = lambda x: ' + '.join(f'"{x[i:i + 3000]}"' for i in range(0, len(x), 3000)) or '""'
        linhas.append((f'        "{s}" => {quebra(L)}', f'        "{s}" => {quebra(P)}'))
    ult = max(dias); atual = ', '.join(sorted(PM[ult]))
    return ('// ==== DADOS (gerado) ====\n'
            f'string ATUALIZADO = "{atualizado or ult.strftime("%d/%m/%Y")}"\n'
            f'string POOL_ATUAL = "{atual}"\n'
            f'int DADOS_ATE = {ymd(ult)}\n'
            f'string ACOES = "{",".join(("NYSE:" if s in NYSE else "NASDAQ:") + s for s in syms)}"\n'
            'lensDe(string t) =>\n    switch t\n' + '\n'.join(a for a, _ in linhas) + '\n        => ""\n'
            'poolDe(string t) =>\n    switch t\n' + '\n'.join(b for _, b in linhas) + '\n        => ""\n// ==== FIM DOS DADOS ====')

def gera(PM, desde=LENS_DESDE, atualizado=None):
    src = open(TEMPLATE).read()
    a, b = src.index('// ==== DADOS (gerado) ===='), src.index('// ==== FIM DOS DADOS ====') + len('// ==== FIM DOS DADOS ====')
    out = src[:a] + bloco(PM, desde, atualizado) + src[b:]
    open(SAIDA, 'w').write(out)
    return SAIDA, len(out)

if __name__ == '__main__':
    a = sys.argv[1:]; desde = pd.Timestamp(a[a.index('--desde') + 1]).date() if '--desde' in a else LENS_DESDE
    PM, _ = PL.calcula()
    print(*gera(PM, desde))
