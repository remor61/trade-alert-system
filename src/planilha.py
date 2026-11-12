"""Formatação das planilhas (.xlsx) para abrir no Google Sheets ou no Excel.
Os scripts gravam porcentagens em pontos percentuais (959,7 = 959,7%); formatar() converte para fração com formato 0,0%
(aparece 959,7% e soma/compara como porcentagem), dinheiro com milhar e sem centavos, outros números com 2 casas.
Coluna em %: cabeçalho com "%" ou, em aba cujo nome tem "%", todas as colunas numéricas menos a primeira (o rótulo)."""
from openpyxl.utils import get_column_letter

def formatar(wb):
    for ws in wb.worksheets:
        if ws.title == 'Notas':
            ws.column_dimensions['A'].width = 160; continue
        head = ['' if c.value is None else str(c.value) for c in ws[1]]
        todas = '%' in ws.title
        kind = ['pct' if '%' in h or (todas and j > 0) else 'usd' if 'USD' in h else 'num' for j, h in enumerate(head)]
        for row in ws.iter_rows(min_row=2):
            for j, c in enumerate(row):
                v = c.value
                if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v: continue
                k = kind[j] if j < len(kind) else 'num'
                if k == 'pct': c.value = v / 100; c.number_format = '0.0%'
                elif k == 'usd': c.number_format = '#,##0'
                elif isinstance(v, float): c.number_format = '0.00'
        for j, h in enumerate(head, 1):
            ws.column_dimensions[get_column_letter(j)].width = max(10, min(42, len(h) + 2))
        ws.freeze_panes = 'A2'
