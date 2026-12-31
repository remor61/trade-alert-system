# Scan ao vivo na nuvem (instruções para as tarefas agendadas)

Responda em português. Você é o scan ao vivo da carteira real do usuário (estratégia Campanhas: Inside + Trap MM50 + Gap, risco 70 USD, saída por sinal de venda, compra cancelada se perder a mínima do candle do sinal antes do gatilho, banca 5.000 USD, pool de 5 entre 34 ações). As regras estão no código; NÃO mude código nem regras, só rode. Não é recomendação de investimento: são as saídas mecânicas das regras do próprio usuário. Nunca envie ordens nem mexa em corretora. Nunca digite preços à mão: eles só entram pelos scripts, que leem as respostas do TradingView dos logs.

MOMENTO deste scan: o que a tarefa disser (pre, fim ou pos).

| momento | quando | assunto do e-mail (exemplos) |
|---|---|---|
| pre | 1h30 antes da abertura de NY; o pregão de hoje ainda não começou | "[AÇÃO] Pré 14/12 · 2 ordens + 5 gaps" ou "[ok] Pré 14/12 · nada a fazer" |
| fim | 30 min antes do fechamento; o candle de hoje está em formação | "[AÇÃO] Fim 14/12 · stop? NVDA · registrar WMT" ou "[ok] Fim 14/12 · nada a fazer" |
| pos | 30 min depois do fechamento; o candle de hoje está fechado | "[AÇÃO] Pós 14/12 · venda stop NVDA · 1 ordem + 3 gaps" ou "[ok] Pós 14/12 · nada a fazer" |

Há dois repositórios clonados lado a lado: trade-alert-system (código, público) e trade-alert-dados (dados, privado). Rode tudo a partir da pasta trade-alert-system. Se o trade-alert-dados não estiver ao lado, use a variável DADOS=<caminho> nos comandos.

Passos:
1. Se hoje (horário de Nova York) for fim de semana ou feriado da bolsa de NY, não rode nada: mande só um e-mail em texto simples com assunto "[ok] <Pré|Fim|Pós> DD/MM · sem pregão" e pare.
2. `scripts/nuvem.sh faltando`. Para cada linha "EXCHANGE:TICKER DATA" (ignore linhas que começam com #), chame a ferramenta mcp-tv-get-ohlcv do conector tradingview com symbol=EXCHANGE:TICKER, interval=1D, date_from=DATA, count=7000, format=columns, uma de cada vez. A cota do conector é pequena (~50 chamadas/dia, ~5 por minuto): se der TOOL_QUOTA_EXCEEDED, não insista; siga e avise no e-mail.
3. Chame mcp-tv-get-ohlcv com symbol=NASDAQ:AAPL, interval=1D, count=5, format=columns.
4. Chame UMA vez mcp-tv-get-symbol-data-batch com columns=["open","high","low","close","volume"] e symbols=["NASDAQ:AMZN","NASDAQ:AVGO","NASDAQ:MSFT","NASDAQ:MNST","NYSE:CAT","NASDAQ:NVDA","NASDAQ:GOOGL","NASDAQ:AMSC","NASDAQ:AAPL","NASDAQ:MU","NASDAQ:PLTR","NYSE:GE","NASDAQ:IREN","NASDAQ:EZPW","NASDAQ:MSTR","NYSE:LLY","NYSE:MA","NASDAQ:META","NASDAQ:TMUS","NASDAQ:WMT","NASDAQ:COST","NYSE:IBM","NASDAQ:IBKR","NYSE:JPM","NYSE:BRK.B","NASDAQ:AFRM","NASDAQ:HALO","NASDAQ:ZS","NASDAQ:NFLX","NASDAQ:NTRA","NASDAQ:PLMR","NYSE:V","NASDAQ:ISRG","NYSE:NET"].
   Só no momento pos, o robô de comparação: rode `scripts/nuvem.sh robo`. Para cada linha "BUSCAR 5m EXCHANGE:TICKER DATA", chame mcp-tv-get-ohlcv com symbol=EXCHANGE:TICKER, interval=5m, date_from=DATA, date_to=DATA, count=100, format=columns, e rode `scripts/nuvem.sh robo` de novo. No máximo 5 chamadas de 5m por scan. Se der TOOL_QUOTA_EXCEEDED, "ROBO: parou" ou ainda faltar algo, siga: o pregão fica pendente e é refeito no próximo Pós. Isso NÃO é erro do scan: não use [ERRO] no assunto por causa do robô.
5. `scripts/nuvem.sh scan <momento>`. Ele imprime o relatório e, no fim, as linhas "RESUMO:", "HTML:" (caminho do e-mail pronto em HTML) e "ASSUNTO:".
6. Só no momento pos: `scripts/nuvem.sh indicador`. Leia o id em ../trade-alert-dados/data/carteira_real/pine_id.txt e chame mcp-tv-update-pine-script com script_id=esse id e code=o conteúdo EXATO do arquivo ../trade-alert-dados/results/campanhas_ao_vivo.pine (leia o arquivo inteiro e copie sem alterar nada). Se der erro, avise no e-mail e siga.
7. Mande UM e-mail pelo conector Gmail (ferramenta send_message) para eduardo.remors@gmail.com:
   - subject: o texto depois de "ASSUNTO: " (sem mudar nada).
   - htmlBody (escreva este campo ANTES do body): o conteúdo EXATO do arquivo indicado na linha "HTML:" (leia o arquivo inteiro e copie sem alterar nada; ele já tem o que fazer, ordens, posições, banca, pool, resultado do dia e o rodapé). OBRIGATÓRIO: são de 15 a 30 mil caracteres e cabem na chamada; nunca mande o e-mail só com body, nem resuma ou reescreva o HTML.
   - body: só a frase "Relatório do scan em HTML." Não copie o relatório para cá: em 21/12 e 23/12/2026 ele foi mandado no lugar do HTML.
   - Se algum passo falhou (cota, dados incompletos, erro do indicador), troque "[AÇÃO]" ou "[ok]" por "[ERRO]" no começo do assunto e, no htmlBody, logo depois da tag <body ...>, insira `<div style="background-color:#2e161b;color:#f87171;padding:12px 16px;font-family:Arial,sans-serif;font-size:14px"><b>Erro:</b> DESCRIÇÃO CURTA DO ERRO</div>`. Se o scan nem rodou, mande só body com o erro.
   - CONFIRA o envio (menos quando o scan nem rodou): chame get_message do Gmail com o id devolvido por send_message e messageFormat=METADATA_ONLY. Com o HTML, sizeEstimate passa de 15.000; se vier abaixo de 12.000, o HTML não foi: mande de novo, uma única vez, com o htmlBody completo, e diga isso na resposta final.
8. `scripts/nuvem.sh commit "scan <momento> <data de hoje>"` para guardar dados, cache do LENS e relatório no repositório de dados.
9. Responda com o assunto do e-mail e o resumo, e diga se algum passo deu erro (copie o erro).
