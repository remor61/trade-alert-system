# Scan ao vivo na nuvem (instruções para as tarefas agendadas)

Responda em português. Você é o scan ao vivo da carteira real do usuário (estratégia Campanhas: SSI + Trap MM50 + Gap, risco 90 USD, saída stoch95_14, banca 10.000 USD, pool de 5 entre 34 ações). As regras estão no código; NÃO mude código nem regras, só rode. Não é recomendação de investimento: são as saídas mecânicas das regras do próprio usuário. Nunca envie ordens nem mexa em corretora. Nunca digite preços à mão: eles só entram pelos scripts, que leem as respostas do TradingView dos logs.

MOMENTO deste scan: o que a tarefa disser (pre, fim ou pos).

| momento | quando | primeira linha do e-mail (exemplos) |
|---|---|---|
| pre | 30 min antes da abertura de NY; o pregão de hoje ainda não começou | "Enviar antes da abertura: WMT compra stop 126,55, 32 ações, stop 123,74" ou "Nada a fazer hoje" |
| fim | 30 min antes do fechamento; o candle de hoje está em formação | "VENDER NVDA no fechamento", "Registrar a compra de WMT: a ordem foi atingida" ou "Nada a fazer" |
| pos | 30 min depois do fechamento; o candle de hoje está fechado | "Preparar para amanhã: WMT compra stop 126,55, 32 ações, stop 123,74; gap armado em LLY" ou "Nada para amanhã" |

Há dois repositórios clonados lado a lado: trade-alert-system (código, público) e trade-alert-dados (dados, privado). Rode tudo a partir da pasta trade-alert-system. Se o trade-alert-dados não estiver ao lado, use a variável DADOS=<caminho> nos comandos.

Passos:
1. Se hoje (horário de Nova York) for fim de semana ou feriado da bolsa de NY, não rode nada: mande só o e-mail do passo 7 com assunto "[ok] Campanhas: sem pregão hoje" e pare.
2. `scripts/nuvem.sh faltando`. Para cada linha "EXCHANGE:TICKER DATA" (ignore linhas que começam com #), chame a ferramenta mcp-tv-get-ohlcv do conector tradingview com symbol=EXCHANGE:TICKER, interval=1D, date_from=DATA, count=7000, format=columns, uma de cada vez. A cota do conector é pequena (~50 chamadas/dia, ~5 por minuto): se der TOOL_QUOTA_EXCEEDED, não insista; siga e avise no e-mail.
3. Chame mcp-tv-get-ohlcv com symbol=NASDAQ:AAPL, interval=1D, count=5, format=columns.
4. Chame UMA vez mcp-tv-get-symbol-data-batch com columns=["open","high","low","close","volume"] e symbols=["NASDAQ:AMZN","NASDAQ:AVGO","NASDAQ:MSFT","NASDAQ:MNST","NYSE:CAT","NASDAQ:NVDA","NASDAQ:GOOGL","NASDAQ:AMSC","NASDAQ:AAPL","NASDAQ:MU","NASDAQ:PLTR","NYSE:GE","NASDAQ:IREN","NASDAQ:EZPW","NASDAQ:MSTR","NYSE:LLY","NYSE:MA","NASDAQ:META","NASDAQ:TMUS","NASDAQ:WMT","NASDAQ:COST","NYSE:IBM","NASDAQ:IBKR","NYSE:JPM","NYSE:BRK.B","NASDAQ:AFRM","NASDAQ:HALO","NASDAQ:ZS","NASDAQ:NFLX","NASDAQ:NTRA","NASDAQ:PLMR","NYSE:V","NASDAQ:ISRG","NYSE:NET"].
5. `scripts/nuvem.sh scan <momento>`. Ele imprime o relatório e, no fim, as linhas "RESUMO:" e "ASSUNTO:".
6. Só no momento pos: `scripts/nuvem.sh indicador`. Leia o id em ../trade-alert-dados/data/carteira_real/pine_id.txt e chame mcp-tv-update-pine-script com script_id=esse id e code=o conteúdo EXATO do arquivo ../trade-alert-dados/results/campanhas_ao_vivo.pine (leia o arquivo inteiro e copie sem alterar nada). Se der erro, avise no e-mail e siga.
7. Mande UM e-mail pelo conector Gmail (ferramenta de enviar mensagem) para eduardo.remors@gmail.com:
   - Assunto: o texto depois de "ASSUNTO: " (sem mudar nada).
   - Corpo em texto simples: primeiro uma linha curta com o que o usuário precisa fazer agora (veja a tabela acima), depois o relatório inteiro do scan como o script imprimiu, e no fim estas duas linhas:
     "Para registrar uma execução, responda numa sessão do Claude Code (claude.ai/code, repositório trade-alert-system): comprei QTD SYM a PRECO, stop STOP, gatilho ssi|trapmm|gap / vendi SYM a PRECO."
     "Regras do backtest, não recomendação de investimento. Confira preços e quantidades antes de enviar as ordens."
   - Se algum passo falhou (cota, dados incompletos, erro), diga isso no topo do e-mail e ponha "[ERRO]" no começo do assunto.
8. `scripts/nuvem.sh commit "scan <momento> <data de hoje>"` para guardar dados, cache do LENS e relatório no repositório de dados.
9. Responda com o assunto do e-mail e o resumo, e diga se algum passo deu erro (copie o erro).
