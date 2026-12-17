# Instruções para o Claude

- Responda em português.
- Este repositório implementa o método descrito no README e na skill `setup-slowstoch-sobrevenda`. Antes de mudar uma regra, leia o README.
- **Backtests usam todo o período** (`MONTHS=ALL`), por decisão do usuário em 14/12/2026: passe `MONTHS=ALL` sempre (o padrão de `src/config.py` continua `D`, para os resultados antigos não mudarem). Não há mais amostra reservada: os números do topo de uma varredura estão superestimados (sobreajuste); prefira setups cujos riscos e saídas vizinhos também vão bem. Antes de 14/12/2026 as escolhas usavam só os meses D.
- **Resultados em banca de 5.000 USD com risco de ~70 USD por trade (59,5–80,5)**, a banca e o risco da carteira real desde 15/12/2026 (setup padrão: Inside + Trap MM50 + Gap, saída `sinal`; desde 17/12/2026 a compra, menos a do gap, é cancelada se o preço perde a mínima do candle do sinal antes do gatilho, pelo 5 min: padrões `CAMP_GAP=5m` e `CAMP_CANCELA=1`) (`CARTEIRA_BANCA=5000`, `varredura_risco.py --bancas 5000`, risco 70). Os padrões do código continuam 10.000 USD: passe a banca explicitamente. Antes de 14/12/2026 os resultados eram em 10.000 USD com ~100 USD (`src/bank.py`) ou 90 USD. Não reportar em R.
- Dados de mercado vêm do conector TradingView (`mcp-tv-get-ohlcv`, diário, `date_from: 2000-01-01`, `count: 7000`, `format: columns`). Depois de buscar, rode `python src/import_tv.py --claude-logs`. Nunca digite preços à mão.
- `data/` e `results/` não vão para o git.
- Cada mudança de regra em um commit próprio, com o resultado (meses D) na mensagem.
- Cunhas ainda estão em estudo: não adicionar à skill até o usuário pedir.
- **Carteira real** (desde 14/12/2026): dados, posições e LENS ficam no repositório privado `remor61/trade-alert-dados`, clonado ao lado deste. Quando o usuário informar uma execução ("comprei 32 WMT a 126,55..."), registre com `scripts/nuvem.sh registra compra SYM QTD PRECO STOP GATILHO [data]` ou `registra venda SYM PRECO [data] [motivo]` e depois `scripts/nuvem.sh commit "registro: ..."`. Confirme os números com o usuário antes de gravar.
