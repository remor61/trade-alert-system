# trade-alert-system

Backtest e monitoramento do setup de compra em sobrevenda do **Slow Stochastic 8/3/3 semanal**, com gatilhos 123, inside bar, trap, rompimento e cunhas, stop no último fundo e alvos por estrutura. Os dados vêm do TradingView.

## Estrutura

| Pasta / arquivo | O que é |
|---|---|
| `src/config.py` | Caminhos (`data/`, `results/`), ativos excluídos do pool e o filtro de meses (`MONTHS`). |
| `src/import_tv.py` | Monta `data/<TICKER>/d.csv` e `w.csv` a partir das respostas do TradingView (`mcp-tv-get-ohlcv`), juntando com o arquivo atual. |
| `src/import_batch.py` | Junta o candle do dia das 34 ações a partir de uma chamada `mcp-tv-get-symbol-data-batch` (scan ao vivo). |
| `src/alerta.py` | Scan ao vivo da carteira real: pool, ordens com sizing, saídas das posições registradas (`compra`, `venda`, `posicoes`, `faltando`). |
| `src/robo.py`, `src/testa_robo.py` | Robô de comparação: depois do fechamento, refaz o pregão seguindo o scan à risca, com o 5 min do TradingView. O teste confere trade a trade contra o backtest. |
| `src/painel.py`, `web/`, `scripts/painel_backtest.sh` | Painel web privado e só leitura da carteira real (Cloudflare Pages, login com senha + autenticador): o scan grava `results/painel.json` no repositório de dados e o site lê esse arquivo com um token só leitura. O backtest do painel roda no computador local, com o 5 min (`scripts/painel_backtest.sh`). Deploy e segurança em `web/README.md`. |
| `src/indicador_tv.py` | Gera o indicador `tradingview/campanhas_ao_vivo.pine` com o LENS e o pool embutidos. |
| `src/stoch.py` | Slow Stoch 8/3/3. |
| `src/bt.py` | Backtest base: episódios do Slow Stoch, gatilhos 123 / inside / trap / rompimento (semanal e diário), stop no último fundo, alvos, simulador com barras diárias. Grava `data/<TICKER>/trades.csv`. |
| `src/ob.py` | Order blocks (zonas de interesse, não gatilho). |
| `src/one.py`, `src/report.py` | Situação atual de um ativo e tabelas por ativo. |
| `src/wedge2.py` | Detector de cunhas sem olhar o futuro (descendente; ascendente pelo espelho da série). |
| `src/bt_wedge.py` | Testes das cunhas: T1 (gatilho dentro do episódio), T2 (cunha ascendente bloqueia compra), T3 (sem Slow Stoch). Grava `wedge_trades.csv`. |
| `src/split.py` | Sorteio fixo dos meses de desenvolvimento (D) e reservados (R): blocos de 3 meses (trimestres), 2 de 4 em D por ano; `SPLIT_MODO=mes` = sorteio antigo mês a mês. |
| `src/bank.py` | Relatório padrão: banca de 10.000 USD, risco de ~100 USD por trade. |
| `src/pool_wedge.py` | Análise exploratória das cunhas (versão antiga, em R). |
| `src/run_all.py` | Roda `bt_wedge.py` (que inclui `bt.py`) em todos os ativos em paralelo. |
| `src/export_vis.py`, `vis/` | Página interativa com cunhas, sinais e trades de um ativo. |
| `vis/campanhas_page.py` | Gráfico interativo da Campanhas para um ativo: candles, sinais coloridos por gatilho e trades de cada teste e saída (`python vis/campanhas_page.py MSFT --desde 2020-01-01` → `results/campanhas_MSFT.html`). |
| `vis/campanhas_editor.py` | Editor interativo de trades da Campanhas (os 4 setups da carteira de 5k com redução listados em "Setups do editor desde 14/12/2026", desde 11/2011, período todo, com a quantidade da simulação, reduzidos marcados e benchmark por ativo; o painel mostra o Slow Stoch 14/3 ou 8/3 do setup e os níveis da saída): remover, adicionar ou mudar a saída de trades com recálculo na hora do ativo, do total e por ano (`python vis/campanhas_editor.py` → `results/campanhas_editor.html`). |
| `src/campanhas.py`, `src/sizing.py` | Estratégia **Campanhas** (independente do setup Slow Stoch): backtest por ativo de cada gatilho e de todos juntos, com as 14 saídas. `sizing.py` é o sizing comum às duas estratégias. |
| `src/carteira.py` | Campanhas em carteira: uma banca única de 10.000 USD para todos os ativos, sem alavancagem, com os sizings de risco 100 (85–115) e 50 (40–60); 127 combinações × 14 saídas (`results/campanhas_carteira10k_<sizing>_*`). |
| `src/varredura_risco.py` | Varredura do risco por trade (30–200 USD) na carteira com redução, bancas de 10k, 15k e 20k: CSV de tudo e uma planilha por banca (`results/campanhas_carteira<banca>k_risco_<nome>.xlsx`), com benchmark (`python src/varredura_risco.py --desde 2011-11-11 --nome 15anos`). |
| `src/benchmark.py` | Benchmark de todo teste: quanto cada ação rendeu, comprada e mantida, só nos meses do teste (soma dos retornos mensais e composto), por ação e todas com peso igual. |
| `src/lens_estados.py` | Estado do indicador LENS (pacote externo em `LENS_PATH`, padrão `~/Downloads/LENS`, fora do git) em cada pregão, lendo só as 300 velas até o dia; cache em `results/lens/`. Usado pelo filtro padrão (`mm50_lens`) e por `CAMP_FILTRO=lens`. |
| `src/pool.py` | Pool de 5 ações ativas entre as 34 da lista US Stocks (sem VOO, QQQ e FIW; sem RDVT, KO, PM e DELL desde 12/12/2026): sai com LENS em baixa e 3 fechamentos abaixo da MM50; entra a de maior alta da MM50 em 4 semanas com MM50 subindo, preço acima e LENS em ALTA (senão ALTA SUAVE). Padrão de `carteira.py` e `varredura_risco.py` desde 07/12/2026 (`CARTEIRA_POOL=0` desliga); PLTR e MSTR só podem entrar a partir de 01/03/2026 (`POOL_LIBERA`); `python src/pool.py` grava `results/pool_5.csv`. |
| `src/planilha.py` | Formatação das planilhas para o Google Sheets: colunas com "%" viram porcentagem de verdade, USD com milhar. |
| `tradingview/campanhas.pine` | Indicador do TradingView com os 7 gatilhos da Campanhas: candles coloridos por gatilho (mesma paleta do gráfico; o 123 pinta os 3 candles; o gap só quando fecha; label com todos os sinais quando o candle tem mais de um), compras executadas e, opcional, sinais de venda. |
| `watchlist.txt` | Ativos da watchlist "US Stocks" do TradingView. |

## Como rodar

```bash
pip install -r requirements.txt

# 1. dados: salve as respostas do TradingView (mcp-tv-get-ohlcv, interval 1D, format columns, date_from 2000-01-01, count 7000)
#    em arquivos, ou deixe o Claude Code buscar e depois importe dos logs da sessão:
python src/import_tv.py --claude-logs        # ou: python src/import_tv.py respostas/*.json

# 2. backtest em todos os ativos
python src/run_all.py

# 3. relatório (meses de desenvolvimento por padrão)
python src/bank.py

# 4. gráfico de um ativo
DATA=data/MSTR python src/export_vis.py MSTR
python vis/build_page.py MSTR 2021-06-02     # abre results/cunhas_MSTR.html
```

## Regras do método

### Meses de desenvolvimento e reservados
Metade dos meses de cada ano foi sorteada para **desenvolvimento** (seed 20261102, ver `src/split.py`). Todo ajuste de filtro, gatilho, stop ou alvo usa só esses meses (`MONTHS=D`, padrão). Os meses **reservados** (`MONTHS=R`) só são usados na validação final, uma vez, quando a configuração estiver fechada. Cada trade é classificado pelo mês da entrada. Desde 11/11/2026 o sorteio é por blocos de 3 meses seguidos (trimestres do calendário; 2 dos 4 trimestres de cada ano em D); o sorteio antigo, mês a mês, fica em `SPLIT_MODO=mes`. Com a troca, 42 dos 96 meses R desde nov/2011 (17 de 42 desde 2020) eram D no sorteio antigo e já foram vistos nos testes até 11/11/2026: a reserva não está limpa nesses meses. As decisões tomadas antes de 02/11/2026 (filtro MM50, order blocks, gatilhos atuais, cunhas) já viram todos os meses.

**Uso da reserva (Campanhas):** em 10/11/2026, por decisão do usuário, a otimização da estratégia Campanhas (127 combinações de gatilhos × 5 saídas, 15 ativos, desde 2020) foi rodada com todos os meses (D + R). A partir daí a Campanhas não tem mais amostra reservada para validação fora da otimização; o setup Slow Stoch continua com a reserva intacta. Em 14/12/2026, também por decisão do usuário, todas as análises e escolhas passaram a usar todo o período (`MONTHS=ALL`): não há mais amostra reservada em nenhuma estratégia.

### Medida de resultado
Banca de 10.000 USD, risco de ~100 USD por trade: quantidade = ⌊100 ÷ (entrada − stop)⌋ ou ⌈100 ÷ (entrada − stop)⌉, a que deixar o risco mais perto de 100 USD dentro de 85–115 USD (se nenhuma cabe, a de baixo; mínimo 1), sem alavancagem (posição máxima de 10.000 USD), sem custos e sem juros compostos. Reportar acerto, retorno total e por trade em % da banca, ganho e perda médios, risco/retorno (ganho médio ÷ perda média), profit factor e drawdown máximo. Não usar R.

### Setup
- **Toque**: %K lento semanal cruza para ≤ 20. O episódio dura enquanto ficar ≤ 20.
- **Filtro de tendência**: MM50 semanal subindo (MM50 > MM50 de 4 semanas atrás).
- **Gatilhos**: 123, inside bar (stop na mínima do candle-mãe), trap (sem filtro do estocástico), rompimento simples; no semanal e no diário (diário só com o semanal ≤ 20).
- **Cunha descendente no diário**: gatilho à parte, sem toque do Slow Stoch. O único filtro é a MM50 semanal subindo, medida na última semana fechada antes do rompimento. Entrada no fechamento do primeiro candle diário acima da linha superior da cunha (regra da cunha abaixo). Mesmo stop e alvos dos outros gatilhos. No código é o `ns` diário (`bt_wedge.py`, T3).
- **Stop**: último fundo semanal abaixo da entrada (pivô de 2 candles de cada lado; mínima da correção ou pivô não violado mais recente).
- **Alvos**: último topo, 2× o risco, Fibonacci 100% e 161,8%, saída por tempo (13 e 26 semanas).
- **Order blocks**: só zonas de interesse; não melhoraram o resultado como filtro.

### Cunhas (gatilho no diário; ainda fora da skill)
- Linhas por 2 pivôs de alta e 2 de baixa, ≥ 2 toques em cada linha, convergentes. Formato: inclinação inferior ÷ superior ≥ 0,0485 (limite definido pela cunha da TSLA dez/2024–abr/2025).
- Entrada no fechamento do primeiro candle acima da linha superior, sem olhar o futuro.
- O rompimento consome a estrutura: uma cunha nova só vale se o topo de origem vier depois do último rompimento aceito, separadamente no diário e no semanal.
- Volume no rompimento (≥ 1,2× a média de 20) não ajudou.

## Estratégia Campanhas

Estratégia própria, sem relação com o setup Slow Stoch. Só compras, tudo no diário. Mesma banca, sizing e regra de meses D/R acima.

- **Filtro** (padrão desde 06/12/2026, `CAMP_FILTRO=mm50_lens`): MM50 diária subindo (MM50 > MM50 de 4 pregões atrás) e o indicador LENS fora de BAIXA, os dois medidos no último candle fechado antes da entrada; sem leitura do LENS (menos de 300 velas) vale só a MM50. O preço não precisa estar acima da média. Precisa do pacote LENS (`LENS_PATH`) e do cache em `results/lens/`: depois de atualizar os dados, rode `python src/lens_estados.py` (o backtest para com erro se o cache estiver atrasado). Só a MM50, o padrão anterior: `CAMP_FILTRO=mm50`.
- **Entrada**: ordem stop 0,01 USD acima do preço de gatilho, sempre (desde 08/12/2026; antes 1 tick = 0,01, ou 0,05% do preço abaixo de 20 USD), no candle seguinte ao sinal.
- **Gatilhos**:
  1. **123 de compra**: mínima do 2º candle abaixo das do 1º e do 3º; gatilho na máxima do 3º; stop na mínima do 2º.
  2. **Inside bar**: candle dentro do anterior; gatilho na máxima do inside; stop na mínima do candle-mãe.
  3. **Trap**: candle que perde o último fundo de 123 ainda não violado, até 50 candles atrás; gatilho na máxima dele, no candle seguinte (ou no segundo, se o primeiro for inside); stop na mínima do candle da armadilha.
  4. **Barra vermelha ignorada**: único candle vermelho depois de pelo menos 3 brancos; gatilho na máxima dele, que precisa estar acima da MME8; stop na mínima.
  5. **Sombra superior ignorada**: sombra superior ≥ 50% da amplitude do candle; gatilho na máxima, acima da MME8; stop na mínima.
  6. **Trap na MM50**: mínima toca ou fura a MM50 e o candle fecha acima dela (sombra inferior), vindo de fechamento acima; gatilho na máxima; stop na mínima.
  7. **Gap de compra**: abertura abaixo da mínima anterior; compra quando o preço volta à mínima anterior + 0,01 USD no próprio candle do gap (o que abriu abaixo); stop 1% abaixo da entrada (padrão desde 06/12/2026; antes, mínima do candle que fechou o gap conhecida até a entrada, ou a abertura no candle de baixa, regra `atual`, que usa a cor do candle e olha o futuro). Testado e descartado em 11/11/2026: stop no último pivô de baixa abaixo da mínima do candle da entrada (ver Carteira).
  - **Preço do stop** (todos os gatilhos, desde 11/11/2026): sai no preço exato do stop; se o candle abre abaixo dele (pulou o preço), sai no fechamento desse candle (antes: na abertura). Vale também para o stop da saída por sinal. ~18% dos stops são pulados.
  - **Folga de Fibonacci no stop** (todos os gatilhos, padrão desde 12/11/2026; `CAMP_FIB=0.14`, `CAMP_FIB=0` desliga): em vez da mínima exata do candle de referência, o stop fica em mínima − 0,14 × (máxima − mínima) desse candle. Ex.: NVDA 29/07/2026, mínima 190,01 e máxima 197,07 → stop 189,02. O stop padrão do gap (entrada − 1%) não usa folga.
  - **Regras de stop do gap em teste** (`CAMP_GAP_STOP`, padrão `pct1` = entrada − 1% desde 06/12/2026; antes `atual`): `atr05` / `atr1` (entrada − 0,5 / 1 ATR14 do dia anterior), `pct1` (entrada − 1%), `min5` (menor mínima dos 5 pregões anteriores com a folga, se abaixo da abertura; senão abertura − 1%), `fases` (dia da entrada: abertura − 1 ATR; depois mínima do candle do gap com a folga), `fech` (dia da entrada: sai no fechamento se fechar abaixo da abertura; depois mínima do gap com a folga), `intra` (mínima real até a entrada em barras de 1h, com folga de 0,14 da faixa até a entrada; só desde jan/2023). A regra `atual` usa a cor do candle do gap, que só se conhece no fechamento: é a única que olha o futuro.
- **Saídas** (cada teste roda com todas): topo anterior (último topo diário acima da entrada; sem topo, 2R), 2R, 3R, sinal de venda (qualquer gatilho espelhado formado depois da entrada) e Slow Stoch 14/3 com %K > 80 no fechamento. O stop vale sempre; saída por tempo após 260 pregões.
- **Variantes do Slow Stoch** (14/3 e 8/3, %K no fechamento; o %K "na entrada" é o do último candle fechado antes dela):
  - `stoch` (14/3) e `stoch_8`: %K > 80.
  - `stoch85_*` e `stoch90_*`: %K ≥ 85 e %K ≥ 90.
  - `stoch95_*`: entrada com %K ≥ 70 sai com %K ≥ 95; entrada com %K < 70 sai com %K ≥ 80.
  - `stochcx_*`: entrada com %K ≥ 70 sai no primeiro fechamento abaixo de 80 depois de o %K ter ficado ≥ 80 (vale o da entrada); entrada com %K < 70 sai com %K ≥ 80.
  - Otimização nos meses D (10/11/2026; 15 ativos desde 2020, 127 combinações × 14 saídas, bancas somadas). Melhor setup comum: 123 + Inside + Trap + Trap MM50 + Gap com `stoch95_8`, +581% (15 de 15 ativos positivos, 949 trades, DD combinado 42,9%). Antes das variantes, o melhor era Inside + Trap + SSI + Trap MM50 + Gap com 3R, +397%. O melhor sem gap é 123 + Inside + Trap + BVI + Trap MM50 com `stoch95_8`, +338%. A `stoch95_8` lidera os 12 primeiros e é a saída do melhor setup em 5 dos 15 ativos. Escolher entre 1.778 combinações superestima o resultado.
- **Execução**: uma posição por vez por ativo; com posição aberta, novos sinais são ignorados. Banca independente por ativo.
- **Gap e dado diário**: o stop do gap fica muito perto da entrada (~0,4–0,7% do preço, mediana) e o resultado depende da ordem dos preços dentro do dia. Na convenção do repositório (candle de alta: abertura → mínima → máxima → fechamento) o gap é o melhor gatilho; no limite pessimista (`CAMP_GAP=pior`: a mínima sempre veio depois da entrada) é o pior. Por isso o teste "todos sem gap" existe à parte. `CAMP_GAP=1h` ou `15m` resolve o dia da entrada com barras intradiárias (`data/<TICKER>/h1.csv`, desde jan/2023; `m15.csv`, desde fev/2026); o sufixo `_pior` dá o limite pessimista dentro da barra. Nos 15 ativos do estudo, com o gap fechando no próprio candle: 1h desde 2023 +86% a +157% (pior dentro da hora −16% a −94%); 15 min desde fev/2026 +12% a +23% (pior dentro da barra −8% a +5%). A vantagem do gap existe, mas é bem menor do que o diário sugere e a amostra intradiária ainda é curta.
- Rodar: `python src/campanhas.py [--desde AAAA-MM-DD] [TICKER ...]` grava `results/campanhas_*.csv`.
- **Carteira com banca única** (`src/carteira.py`, 11/11/2026). Os backtests acima usam uma banca de 10.000 por ativo. Aqui uma só banca de 10.000 USD atende os 15 ativos, sem alavancagem:
  - Caixa = 10.000 + lucro realizado − valor das posições abertas. O risco por trade não cresce com a banca.
  - Se a posição custa mais que o caixa, compra o que o caixa paga (trade reduzido). Sem caixa para 1 ação, o sinal é perdido.
  - O dinheiro de uma saída volta ao caixa no pregão seguinte. Entradas do mesmo dia seguem a ordem alfabética dos ativos.
  - Com caixa infinito, a carteira repete exatamente a soma dos backtests por ativo.
  - Resultado nos meses D, desde 2020, melhor setup de cada sizing:

    | Sizing | Setup | Retorno | % ao ano | DD máx | Trades | Reduzidos | Perdidos |
    |---|---|---|---|---|---|---|---|
    | Risco 100 (85–115) | Inside + Gap, `stoch95_14` | +251% | 36,7% | 15,3% | 590 | 306 | 316 |
    | Risco 50 (40–60) | SSI + Trap MM50 + Gap, `stoch95_14` | +191% | 28,0% | 11,3% | 646 | 234 | 215 |

  - Bancas maiores (`CARTEIRA_BANCA=15000` ou `20000`, só risco 100, posição máxima por trade ainda 10.000). Retorno em % da própria banca:

    | Banca | Melhor setup | Retorno | Lucro | % ao ano | DD máx | Trades |
    |---|---|---|---|---|---|---|
    | 10.000 | Inside + Gap, `stoch95_14` | +251% | 25.108 USD | 36,7% | 15,3% | 590 |
    | 15.000 | Inside + Gap, `stoch95_14` | +208% | 31.148 USD | 30,3% | 14,0% | 679 |
    | 20.000 | Trap + BVI + Gap, `stoch95_8` | +170% | 34.069 USD | 24,9% | 16,6% | 671 |

  - Com a banca única, o melhor setup por ativo (123 + Inside + Trap + Trap MM50 + Gap, `stoch95_8`) cai de +581% para +101% (risco 100) e +99% (risco 50): metade dos trades sai reduzida e 857 sinais se perdem por falta de caixa.
  - Sem redução (`CARTEIRA_SEM_REDUCAO=1`, arquivos `*_semreducao*`): se o caixa não paga a quantidade inteira, o trade não é feito. Meses D:

    | Banca / sizing | Melhor com redução | Melhor sem redução | Retorno mediano das 1.778 combinações (com → sem) | Top 20 médio (com → sem) |
    |---|---|---|---|---|
    | 10k risco 100 | +251%, DD 15,3% | 123 + Trap + Gap, `stoch95_8`: +356%, DD 27,3% | 79% → 64% | 204% → 227% |
    | 10k risco 50 | +191%, DD 11,3% | 123 + Inside + Gap, `stoch95_8`: +196%, DD 15,2% | 80% → 66% | 173% → 164% |
    | 15k risco 100 | +208%, DD 14,0% | 123 + Inside + Gap, `stoch95_8`: +211%, DD 16,2% | 83% → 70% | 184% → 190% |
    | 20k risco 100 | +170%, DD 16,6% | Trap + BVI + Trap MM50 + Gap, `stoch95_8`: +188%, DD 15,5% | 82% → 70% | 160% → 167% |

    Sem redução, o combinado típico piora (só ~1/3 das combinações melhora) e o DD sobe um pouco; o topo melhora porque o resultado fica mais sensível a quais sinais entram (mais dispersão), não porque a regra seja melhor. Na varredura de risco sem redução, riscos vizinhos variam ±50 pontos (10k: 284% em 90, 356% em 100, 311% em 110), sinal de dependência de caminho.
  - **Filtro LENS em vez da MM50** (19/11/2026; `CAMP_FILTRO=lens`: trade liberado só com o LENS em ALTA no último candle fechado; carteira com redução, 15 anos, meses D, folga de 0,14, bancas 10k e 15k; `results/campanhas_carteira_filtro_lens_x_mm50.xlsx`). O LENS libera 46% dos dias contra 66% da MM50 e precisa de 300 velas (APP só desde jun/2022, NTRA desde set/2016). ALTA SUAVE quase nunca aparece na última vela (0,1% dos dias).

    | 10k | MM50 subindo | LENS em alta |
    |---|---|---|
    | Melhor | +899% (DD 80%) | +548% (DD 36%) |
    | Melhor com DD até 30% | +739% (Inside + BVI + SSI + Gap `stoch95_8`, risco 90) | +507% (Trap + Trap MM50 + Gap 3R, risco 190) |
    | Top 20 médio | 838% | 508% |
    | Mediana de todas (DD mediano) | 249% (31%) | 174% (20%) |
    | Setups do editor | +423% a +490% | +200% a +285% |

    O LENS corta o DD, mas corta mais o retorno: no mesmo DD a MM50 rende mais (ex.: mediana com DD ~20%: MM50 no risco 60 = 267%; LENS no risco 110 = 186%). Só o 123 sozinho melhora com o LENS (melhor +353% x +294%). A 15k o quadro é o mesmo (melhor +502% x +812%).

    **MM50 + LENS fora de baixa** (`CAMP_FILTRO=mm50_lens`: MM50 subindo e o LENS diferente de BAIXA; sem leitura do LENS vale só a MM50; libera 58% dos dias; `results/campanhas_carteira_filtro_lens_mm50.xlsx`). 10k: melhor +842% (DD 54%), melhor com DD até 30% +622%, top 20 médio 739%, mediana 221% (DD 23%); setups do editor +326% a +364% com DD 12–18%. Fica entre os dois: corta o DD do pior ano (2020: −16% x −39% no melhor setup), mas no mesmo DD a MM50 sozinha ainda rende mais (mediana com DD ~23%: MM50 no risco 70 = 265%; MM50 + LENS no risco 100 = 230%).
  - **Folga de 0,14 no stop e regras de stop do gap** (12/11/2026; carteira com redução, meses D em blocos, risco 30–200, bancas 10k e 15k; `results/campanhas_carteira_gap_stops_comparacao.xlsx`, varredura padrão em `results/campanhas_carteira{10,15}k_risco_15anos_fib.xlsx`). Benchmark (ações com peso igual, soma dos meses D): 15 anos +222%; desde jan/2023 +94%.

    | Período | Regra do gap | Melhor 10k (DD) | Top 20 médio 10k | Mediana com gap 10k | Gap sozinho: acerto / R médio |
    |---|---|---|---|---|---|
    | 15 anos | atual sem folga (anterior) | +960% (47%) | 884% | 387% | 31% / +1,07R |
    | 15 anos | atual com folga (padrão) | +899% (80%) | 838% | 352% | 33% / +0,47R |
    | 15 anos | entrada − 1% | +758% (56%) | 712% | 311% | 33% / +0,53R |
    | 15 anos | entrada − 0,5 ATR | +720% (53%) | 663% | 259% | 32% / +0,42R |
    | 15 anos | 2 fases (entrada − 50% do candle anterior, mín. 1%; depois mínima do gap com folga) | +775% (64%) | 697% | 272% | — |
    | 15 anos | mínima de 5 dias | +802% (50%) | 745% | 236% | 44% / +0,37R |
    | 15 anos | entrada − 1 ATR | +845% (66%) | 757% | 219% | 44% / +0,26R |
    | desde jan/23 | atual com folga | +268% (14%) | 249% | 100% | 33% / +0,47R |
    | desde jan/23 | 1h: mínima real até a entrada | +274% (23%) | 240% | 86% | 30% / +0,32R |
    | desde jan/23 | entrada − 1% | +253% (18%) | 234% | 83% | 32% / +0,60R |
    | desde jan/23 | entrada − 1 ATR | +262% (29%) | 239% | 90% | 47% / +0,41R |
    | desde jan/23 | entrada − 0,5 ATR | +289% (24%) | 232% | 78% | 32% / +0,42R |
    | desde jan/23 | 2 fases (abertura − 1 ATR) | +268% (26%) | 232% | 73% | 40% / +0,18R |
    | desde jan/23 | 2 fases (fechamento) | +246% (24%) | 225% | 75% | 33% / +0,13R |
    | desde jan/23 | mínima de 5 dias | +246% (24%) | 223% | 73% | 46% / +0,40R |

    **Padrão desde 06/12/2026: entrada − 1%** (escolha do usuário; a regra `atual` olha o futuro). Meses D, 15 anos: 10k melhor +758% (DD 56%), top 20 712%, mediana 236%; 15k melhor +721% (DD 43%), mediana 211%; setups do editor de 10k: BVI + SSI + Gap r70 `stoch` +438% (DD 27%), SSI + Trap MM50 + Gap r60 `stoch` +388% (DD 24%), 123 + BVI + SSI + Trap MM50 + Gap r70 `stoch` +402% (DD 26%), Inside + BVI + SSI + Gap r50 `stoch95_8` +424% (DD 24%), Inside + BVI + SSI + Trap MM50 + Gap r100 `stoch95_8` +469% (DD 42%). Planilhas: `results/campanhas_carteira{10,15}k_risco_15anos_fib_gap_pct1.xlsx`. Os resultados anteriores a esta data usam a regra `atual`.

    Mediana sem gap (igual em todas as regras): 165% em 15 anos, 75% desde jan/23. Com a mínima real de 1h, o gap ainda soma (mediana com gap 86% x 75% sem gap), mas menos do que a regra atual mostra (100%); entrada − 1% fica perto do 1h (83%) sem olhar o futuro. Stop em 2 fases com 50% do candle anterior (`CAMP_GAP_STOP=meio`, 06/12/2026; `results/campanhas_carteira{10,15}k_risco_15anos_fib_gap_meio.xlsx`): no gap sozinho por ativo tem o maior acerto (26% x 25% da atual) e menos stops no dia da entrada (26% x 35%), mas na carteira fica abaixo da atual e da entrada − 1%: 15k melhor +705% (DD 53%), mediana de todas 220% (10k) e 197% (15k); setups do editor de 10k entre +312% e +436% (x +423% a +490% na atual e +388% a +469% com entrada − 1%). A folga de 0,14 reduz os 4 setups do editor de +536–599% para +423–490% (15 anos, 10k).
  - **Stop pulado no fechamento** (11/11/2026, regra atual). Carteira com redução, meses D. As tabelas acima são da regra anterior (stop pulado na abertura; cópia em `results/antes_stop_pivo/`):

    | Banca / sizing | Melhor setup | Retorno | Lucro | % ao ano | DD máx | Trades | Melhor sem gap |
    |---|---|---|---|---|---|---|---|
    | 10k risco 100 | Inside + Gap, `stoch95_14` | +298% | 29.832 USD | 43,6% | 14,0% | 607 | 123 + Trap + Trap MM50, `stoch95_8`: +197%, DD 27,4% |
    | 10k risco 50 | SSI + Trap MM50 + Gap, `stoch95_14` | +204% | 20.381 USD | 29,8% | 12,1% | 666 | Inside + BVI + SSI, `stoch95_8`: +132%, DD 11,0% |
    | 15k risco 100 | Inside + Gap, `stoch95_14` | +231% | 34.568 USD | 33,7% | 12,1% | 685 | Inside + BVI + SSI, `stoch95_8`: +170%, DD 13,1% |
    | 20k risco 100 | Trap + BVI + Gap, `stoch95_8` | +184% | 36.783 USD | 26,9% | 17,8% | 671 | Inside + BVI + SSI, `stoch95_8`: +129%, DD 11,0% |

    O retorno mediano das 1.778 combinações sobe de ~80% para ~87% em todas as bancas.
  - **15 anos, meses D em blocos de 3 meses** (11/11/2026; sorteio por blocos, hoje o padrão: trimestres do calendário, 2 de 4 em D por ano; desde 11/11/2011, APP desde 2021, NTRA desde 2015). Varredura de risco 30–200, carteira com redução, regras atuais de stop (`results/campanhas_carteira_risco_15anos_bloco3.xlsx`):

    | Banca | Melhor (risco 200) | Retorno | % ao ano | DD máx | Top 20 médio (risco 100 → 200) | Mediana das combinações (100 → 200) | Melhor retorno ÷ DD |
    |---|---|---|---|---|---|---|---|
    | 10k | SSI + Trap MM50 + Gap, `stoch95_14` | +960% | 64,0% | 47,3% | 723% → 836% | 265% → 317% | BVI + SSI + Gap `stoch95_8`, risco 30: +392%, DD 12,3% |
    | 15k | SSI + Trap MM50 + Gap, `stoch95_14` | +807% | 53,9% | 36,7% | 596% → 684% | 250% → 278% | Inside + BVI + SSI + Gap `stoch95_8`, risco 40: +363%, DD 10,3% |
    | 20k | BVI + SSI + Gap, `stoch95_8` | +686% | 45,8% | 31,7% | 484% → 609% | 225% → 257% | Inside + BVI + SSI + Gap `stoch95_8`, risco 40: +282%, DD 7,7% |

    Benchmark (`src/benchmark.py`): as 15 ações compradas e mantidas só nos meses D desse período, com peso igual, somam +222% (composto +708%); por ação, de +58% (WMT) a +434% (NVDA). Planilhas por banca: `results/campanhas_carteira{10,15,20}k_risco_15anos.xlsx`.
    O retorno cresce com o risco até o limite de 200 em todas as bancas, mas o DD cresce mais: o melhor retorno ÷ DD fica nos riscos 30–50. Todas as 20 melhores combinações de cada banca e risco têm gap; a `stoch95_8` é a saída em 70% delas.
  - **Stop do gap no pivô de baixa** (testado e descartado em 11/11/2026): mínima do último fundo de 3 candles abaixo da mínima do candle da entrada. O stop fica mais longe (risco médio do Gap sozinho ~40 → ~80 USD a 10k) e a vantagem do gap some: retorno mediano das combinações com gap 106% → 62% (10k risco 100), melhor setup +210% (10k), +197% (15k), +183% (20k). Nenhum dos 679 gaps ficou sem pivô nos 300 candles anteriores. Resultados em `results/stop_pivo/`.
  - **Stop do gap no fundo de até 30 pregões** (`CAMP_GAP_STOP=fundo30`, testado e descartado em 08/12/2026; carteira 10k com pool de 5, desde 11/11/2011): mínima com a folga de 0,14 do fundo de 3 candles mais recente, já confirmado antes do gap, até 30 pregões atrás e com mínima pelo menos 1% abaixo da abertura do gap; sem fundo assim, entrada − 1%. 94% dos gaps têm esse fundo, e o stop fica a 4,0% da entrada na mediana (10,6% no percentil 90), contra 1%. A posição do gap fica uns 4 vezes menor e o ganho do gap some: o retorno piora em 98–100% das combinações com gap. Média dos 20 melhores com DD até 35% (D / R / período todo): `pct1` 702 / 479 / 913%; `fundo30` 518 / 239 / 495%. Setups do editor no período todo: 972 → 298%, 917 → 396%, 899 → 332%. Sem gap o resultado não muda, e o benchmark é o mesmo (mesmo pool).

### Configuração final da Campanhas (06/12/2026)

Fechada pelo usuário em 06/12/2026. Carteira com banca única de 10.000 USD, com redução, risco 100 USD por trade (85–115), posição máxima 10.000 USD, desde 11/11/2011. Filtro MM50 subindo; stop com folga de 0,14 da amplitude do candle de referência; stop do gap entrada − 1%; stop pulado sai no fechamento; sorteio dos meses em blocos de 3 (`bloco3`). Setups no editor (`vis/campanhas_editor.py`):

| Gatilhos | Saída | Meses D | Meses R |
|---|---|---|---|
| Trap + Gap | `stoch_8` | +467% (31,1%/ano, DD 25,1%, PF 1,71, 1.392 trades) | +277% (18,5%/ano, DD 41,7%, PF 1,43, 1.302 trades) |
| SSI + Trap MM50 + Gap | 3R | +458% (30,6%/ano, DD 24,3%, PF 1,59, 1.431 trades) | +417% (27,8%/ano, DD 25,4%, PF 1,67, 1.256 trades) |
| BVI + SSI + Trap MM50 | `stoch95_8` | +421% (28,1%/ano, DD 27,9%, PF 1,92, 878 trades) | +297% (19,8%/ano, DD 28,1%, PF 1,76, 796 trades) |
| Inside + BVI + SSI | `stoch95_8` | +414% (27,6%/ano, DD 21,1%, PF 1,80, 1.075 trades) | +190% (12,6%/ano, DD 33,9%, PF 1,42, 980 trades) |
| Trap + SSI + Gap | `stoch_8` | +498% (33,2%/ano, DD 27,5%, PF 1,62, 1.790 trades) | +223% (14,9%/ano, DD 38,0%, PF 1,33, 1.572 trades) |

Benchmark (as 15 ações com peso igual, compradas e mantidas só nos meses do teste, retornos mensais somados): D +221,8%, R +189,1%. Varredura completa (127 combinações × 14 saídas × riscos 30–200): mediana D 236% (DD 33%), R 232% (DD 33%); todas as combinações positivas nos dois; os 20 melhores de D rendem em média 712% em D e 295% em R. Atenção: os meses R desta configuração foram vistos em 06/12/2026, antes de os setups finais Trap + SSI + Gap e a escolha do DD ≤ 28% serem feitos (`results/campanhas_carteira10k_D_x_R.xlsx`); a reserva não é totalmente limpa para essa escolha.

**Filtro MM50 + LENS fora de baixa como padrão (06/12/2026, depois da tabela acima; só meses D, 10k, 15 anos; `results/campanhas_carteira10k_filtros_mm50_lens.xlsx`).** Comparação dos três filtros:

| | Só MM50 | MM50 + LENS fora de baixa | Só LENS em alta |
|---|---|---|---|
| Retorno mediano (DD mediano) | 236% (33%) | 199% (26%) | 155% (22%) |
| Melhor com DD até 28% | +498% (SSI + Trap MM50 + Gap, 3R, risco 140) | **+622%** (Inside + Trap + BVI + Trap MM50, `stoch95_8`, risco 200) | +477% |
| Média dos 20 melhores com DD até 28% | 483% | 520% | 406% |
| Melhor com DD até 28%, sem gap / com gap | 476% / 498% | 622% / 410% | 425% / 477% |

O LENS ajuda os setups sem gap (mesmo retorno mediano, DD mediano de 28% para 20%; 76% dos setups melhoram) e atrapalha o gap (só 9% melhoram), porque o gap compra quedas, quando o LENS costuma marcar baixa. Escolha do usuário: MM50 + LENS como padrão, operando sem gap se preciso. Setups do editor com o filtro novo (risco 100): Trap + Gap `stoch_8` +299% (DD 33%), SSI + Trap MM50 + Gap 3R +348% (DD 31%), BVI + SSI + Trap MM50 `stoch95_8` +398% (DD 25%), Inside + BVI + SSI `stoch95_8` +369% (DD 19%), Trap + SSI + Gap `stoch_8` +351% (DD 31%). Inside + Trap + BVI + Trap MM50 `stoch95_8` por risco: 100 → +393% (DD 15%), 150 → +498% (DD 23%), 200 → +622% (DD 28%). Benchmark: +222%.

### Pool de 5 ações (07/12/2026, só meses D)

**Padrão da carteira desde 07/12/2026**, nas regras abaixo (`carteira.py`, `varredura_risco.py` e o editor usam o pool de 5 entre as 38 ações; `CARTEIRA_POOL=0` volta aos 15 ativos sem pool). Setups no editor: os 5 melhores com DD até 28%, todos com saída `stoch95_8`: Inside + SSI + Trap MM50 + Gap risco 130 (+755%), Inside + SSI + Gap risco 120 (+735%), Inside + Trap + SSI + Gap risco 110 (+725%), Inside + BVI + Trap MM50 + Gap risco 170 (+724%), Inside + Trap + SSI + Trap MM50 + Gap risco 110 (+721%).

38 ações da lista US Stocks do TradingView (sem VOO, QQQ e FIW); só 5 recebem entradas por vez, o mesmo pool para todos os setups (`src/pool.py`, `CARTEIRA_POOL=5`). Verificado em todo fechamento, também nos meses R (sem trades neles). Sai do pool: LENS em BAIXA e 3 fechamentos seguidos abaixo da MM50. Entra: MM50 subindo, preço acima da MM50 e LENS em ALTA (sem nenhuma, ALTA SUAVE); entre as candidatas, a de maior alta da MM50 em 4 semanas; sem candidata a vaga fica aberta. Trade aberto segue até a saída. Pool inicial (10/11/2011): ISRG, MNST, COST, WMT, V; ~19 trocas por ano. Carteira 10k, filtro MM50 + LENS, riscos 30–200 (`results/campanhas_carteira10k_pool5_comparacao.xlsx`):

| | Pool de 5 (38 ações) | 38 ações sem pool | 15 ações (anterior) |
|---|---|---|---|
| Retorno mediano (DD mediano) | 199% (25%) | 324% (35%) | 199% (26%) |
| Melhor com DD até 28% | **+755%** (Inside + SSI + Trap MM50 + Gap, `stoch95_8`, risco 130) | +642% | +622% |
| Média dos 20 melhores com DD até 28% | **705%** | 555% | 520% |
| Melhor com DD até 28%, sem gap / com gap | 561% / 755% | 542% / 642% | 622% / 410% |
| Sinais perdidos por falta de caixa (mediana) | 64 | 2.693 | 533 |
| Benchmark (soma dos meses D) | +292% (pool comprado e mantido) | +209% | +222% |

Com o pool, o gap volta a somar e a `stoch95_8` domina (92 dos 100 melhores com DD até 28%). No melhor setup, MSTR (+148%), META (+95%), AVGO (+86%) e PLTR (+81%) fazem 410 dos 755 pontos, e 2021 e 2024 rendem +155% e +218%. A lista de ações foi montada em 2026, sabendo quais subiram: o resultado tem viés de seleção.

### Validação final: pool de 5 com MM50 + LENS (07/12/2026)

Configuração validada, que é o padrão a partir desta data:
- Carteira de 10k com redução e pool de 5 entre as 38 ações (`CARTEIRA_POOL=5`).
- Filtro `mm50_lens`, stop do gap `pct1` e folga de 0,14.
- Sorteio `bloco3`, desde 11/11/2011.
- Os 5 setups do editor foram escolhidos só com os meses D.

Rodado depois em R e no período todo, com as 127 combinações × 14 saídas × riscos de 30 a 200 (`results/campanhas_carteira10k_pool5_D_R_todo.xlsx`). O período todo não é a soma de D e R: a carteira opera sem pausa.

| | D | R | Período todo |
|---|---|---|---|
| Retorno mediano (DD mediano) | 199% (25%) | 130% (33%) | 317% (37%) |
| Melhor com DD até 28% | +755% | +407% | +880% |
| Média dos 20 melhores com DD até 28% | 705% | 373% | 795% |
| Combinações positivas | 100% | 99,6% | 100% |
| Benchmark: pool comprado e mantido (soma dos meses) | +292% | +211% | +503% |
| Benchmark: 38 ações com peso igual (soma dos meses) | +209% | +179% | +388% |

Setups do editor, todos com saída `stoch95_8`. Cada célula traz o retorno e, entre parênteses, o DD:

| Setup | Risco | D | R | Período todo |
|---|---|---|---|---|
| Inside + SSI + Trap MM50 + Gap | 130 | +755% (27%) | +304% (45%) | +1.068% (45%) |
| Inside + SSI + Gap | 120 | +735% (26%) | +308% (44%) | +1.012% (46%) |
| Inside + Trap + SSI + Gap | 110 | +725% (27%) | +218% (49%) | +908% (51%) |
| Inside + BVI + Trap MM50 + Gap | 170 | +724% (28%) | +375% (45%) | +1.099% (49%) |
| Inside + Trap + SSI + Trap MM50 + Gap | 110 | +721% (27%) | +233% (43%) | +941% (48%) |

Leitura:
- O método se mantém fora da amostra: a correlação de ranking entre D e R é de 0,86, e o PF dos setups do editor fica em 1,4 a 1,7 nos meses R.
- O retorno nos meses R é de 30% a 50% do retorno em D, o efeito esperado de escolher o melhor resultado em D.
- O DD de 28% não se mantém fora do D. No período todo, o melhor setup do editor chega a 45%, com a pior fase em 2022–2023 (2022 fechou em −34%).
- No período todo, o melhor com DD até 28% é Inside + Trap MM50 + Gap, `stoch95_8`, risco 80: +880% (DD 25%).
- A lista de ações foi montada em 2026, sabendo quais subiram. O viés de seleção vale para os três períodos.
- Os meses R agora estão usados: a configuração não tem mais amostra reservada.

**Teste sem PLTR e MSTR antes de mar/2026 (07/12/2026, `POOL_LIBERA="PLTR:2026-03-01,MSTR:2026-03-01"`; **padrão desde 07/12/2026**, `POOL_LIBERA=` vazio desliga).** As duas só podem entrar no pool a partir de 01/03/2026 e, na prática, entram só em outubro de 2026. Isso tira parte do viés de seleção. Resultado em `results/campanhas_carteira10k_pool5_PLTR_MSTR_mar26.xlsx`:

| | D | R | Período todo |
|---|---|---|---|
| Melhor com DD até 28% | +658% (antes +755%) | +414% (antes +407%) | +765% (antes +880%) |
| Média dos 20 melhores com DD até 28% | 605% (antes 705%) | 385% (antes 373%) | 740% (antes 795%) |
| Benchmark do pool (soma dos meses) | +268% (antes +292%) | +199% (antes +211%) | +467% (antes +503%) |

Inside + SSI + Trap MM50 + Gap, `stoch95_8`, risco 130, continua o melhor em D: +658% (DD 27%), R +328% (DD 56%), período todo +960% (DD 49%).

**Teste da regra MM8 no pool (08/12/2026, `POOL_REGRA=mm8`; não adotada).**
- **Entrada:** MM50 e MM8 (média simples de 8) subindo, MM8 acima da MM50 e LENS em ALTA (senão ALTA SUAVE). Dentro do mesmo LENS, vêm primeiro as que fecham acima da MM8, depois as que fecham acima da MM50. Entre elas, entra a de maior distância entre MM8 e MM50.
- **Saída:** LENS em baixa, 5 fechamentos seguidos abaixo da MM50 e MM50 caindo.
- O pool troca menos: 411 eventos, contra 591 da regra atual.

Resultado em `results/campanhas_carteira10k_pool_mm8_x_mm50.xlsx`:

| Melhor com DD até 28% (média dos 20 melhores) | D | R | Período todo |
|---|---|---|---|
| Regra atual (MM50) | +658% (605%) | +414% (385%) | +765% (740%) |
| Regra MM8 | +637% (618%) | +259% (246%) | +684% (592%) |
| Benchmark do pool, atual / MM8 | +268% / +331% | +199% / +121% | +467% / +451% |

A regra MM8 melhora 68% dos setups em D, mas só 28% em R e 44% no período todo. Ela não se sustenta fora dos meses D.

**Teste de saídas do pool por volatilidade (08/12/2026; nenhuma adotada).** A entrada no pool é a padrão nos dois testes. Resultado em `results/campanhas_carteira10k_pool_saidas_atr.xlsx`.
- `POOL_REGRA=atr`, com K = 4:
  - **Saída rápida:** fechamento abaixo do maior fechamento desde a entrada − 4 × ATR14 (ATR de hoje, ou `POOL_ATR=pico` para o ATR do dia do maior fechamento) e abaixo da MM30. Depois dela, a ação só volta ao pool depois de fechar acima da MM30.
  - **Saída lenta:** LENS em baixa e 3 fechamentos abaixo de MM50 − 1 ATR.
- `POOL_REGRA=atrpct`: com o ATR14 acima da mediana de 252 pregões, vale a saída padrão. Senão, LENS em baixa, 5 fechamentos abaixo da MM50 e MM50 caindo.

| Média dos 20 melhores com DD até 35% (setups que melhoram contra a atual) | D | R | Período todo |
|---|---|---|---|
| Atual | 702% | 479% | 913% |
| K = 4, ATR de hoje | 652% (63%) | 460% (67%) | 934% (70%) |
| K = 4, ATR do pico | 628% (62%) | 334% (40%) | 822% (48%) |
| Percentil do ATR > 50 | 773% (90%) | 360% (4%) | 854% (33%) |

- **K = 4 com ATR de hoje** é a única regra que melhora a maioria dos setups em D e também em R. Mas os setups do editor pioram com ela, e o melhor com DD até 28% no período todo (+932%) vem de uma só família (Trap + Trap MM50 + Gap `stoch85_14`), com DD de 37% a 52% em R.
- **O percentil do ATR** repete o padrão da regra MM8: muito bom em D e ruim em R. Na queda, o ATR já está acima da mediana em 92% das saídas, então a regra quase sempre cai na saída padrão.
- **K = 3 e K = 5 com ATR de hoje** (`POOL_K`), testados em seguida:

  | Média dos 20 melhores com DD até 35% (setups que melhoram contra a atual) | D | R | Período todo |
  |---|---|---|---|
  | K = 3 | 632% (51%) | 393% (73%) | 818% (62%) |
  | K = 4 | 652% (63%) | 460% (67%) | 934% (70%) |
  | K = 5 | 662% (82%) | 402% (36%) | 972% (64%) |

  Nenhum K é melhor nos três períodos. K = 3 melhora 73% das combinações em R e só metade em D. K = 5 faz o contrário: 82% em D e 36% em R. Nos setups do editor, o retorno no período todo cai em 8 dos 9 casos, e o DD passa de 34–35% para 32–53%.

**Entrada sempre 1 centavo acima do gatilho (08/12/2026; padrão a partir desta data).** Antes a entrada ficava 1 tick acima, e o tick era menor que 1 centavo abaixo de 20 USD (preços antigos ajustados por splits). Escolha do usuário, por realismo; o resultado quase não muda. Média dos 20 melhores com DD até 35% (D / R / período todo): antes 702 / 479 / 913%; agora 675 / 495 / 894%. Mediana das combinações em D: 207 → 205%. Setups do editor no período todo: SSI + Trap MM50 + Gap r100 972 → 995% (DD 35%); 123 + Trap + Trap MM50 + Gap r120 917 → 888% (DD 35%); Inside + Gap r90 899 → 895% (DD 34%). Varreduras em `results/campanhas_carteira_varredura_risco_15anos_pool5_cent{,_R,_ALL}.csv`.

**Troca de setup por regime de mercado (08/12/2026; teste, não adotado).** `src/regime_setup.py`, planilha `results/campanhas_regime_setup.xlsx`. Dois setups: A = SSI + Gap r110 e B = 123 + Trap + Gap r120, os dois com saída `stoch95_14`. A cada entrada, o regime no fechamento anterior decide qual setup vale; os trades abertos seguem até a saída. Testadas 8 regras em D (4 regimes × 2 sentidos): LENS do VOO em ALTA, VOO acima da MM50 subindo, % do pool com LENS em alta acima da mediana de 1 ano, e ATR14% do VOO acima da mediana de 1 ano. A melhor em D foi **volatilidade alta → B, baixa → A**:

| Retorno (DD) | D | R | Período todo |
|---|---|---|---|
| Fixo A: SSI + Gap r110 | 456% (35%) | 367% (58%) | 951% (35%) |
| Fixo B: 123 + Trap + Gap r120 | 519% (30%) | 285% (51%) | 910% (35%) |
| Volatilidade alta → B, baixa → A | **581% (27%)** | **376% (43%)** | 912% (35%) |
| Benchmark (pool comprado e segurado, soma) | 268% | 199% | 467% |

Em D e em R ela fica acima dos dois setups fixos e com o menor DD. No período todo fica entre os dois (as simulações não se somam: o caixa e as posições abertas mudam de um período para outro). A vantagem é pequena e a regra foi escolhida entre 8; o ganho mais claro é no DD de R.

**Estudo amplo de alternância entre os dois setups (08/12/2026; nenhuma regra adotada).** `src/alternancia/`, planilha `results/campanhas_alternancia_setups.xlsx`. Mesmos A e B do teste acima. 580 regras, todas com dados até o fechamento anterior à entrada: 106 simples (VOO: LENS, MM50, MM200, volatilidade, retorno de 20 e 60 dias, distância do topo de 52 semanas, Stoch; QQQ contra VOO; amplitude do pool; e indicadores da própria ação), 264 pares (E / OU) e 210 com persistência (só troca depois de 5, 10 ou 20 pregões). Base de comparação: 300 alternâncias aleatórias.
- **As regras não são melhores que o acaso.** O desempenho em D não se repete em R (Spearman −0,29 nas simples, −0,44 nos pares). 8,3% das alternâncias aleatórias batem os dois fixos em D, em R e no período todo (~48 esperadas em 580); as regras conseguiram 11. No período todo, 26% das aleatórias passam de 951% (A fixo), contra 15–21% das regras.
- **De onde vem a diferença entre A e B:** a diferença anual acompanha a diferença dos gaps (correlação 0,91 em 15 anos). Os dois setups têm o gap; o que muda é qual trade de gap cada carteira consegue pegar (caixa e posição ocupada pelo outro gatilho). SSI e 123 + Trap pesam pouco, e o mercado do ano explica pouco (|correlação| ≤ 0,28 com retorno, volatilidade, LENS e MM200 do VOO).
- **Por trade (risco de 100 USD):** em D o SSI rendeu mal com o VOO abaixo da MM200 (t = −2,3) e depois de alta forte do pool em 60 dias (t = −3,1); em R os dois padrões se invertem (t = +0,7 e +1,6).
- **Escolha anual pela regra que foi melhor nos 1, 2 ou 3 anos anteriores:** 904%, 855% e 752%, contra 926%, 870% e 861% do A fixo nos mesmos períodos.
- Melhores casos que batem os fixos nos três períodos (dentro do esperado pelo acaso): vol. do VOO acima da mediana **e** VOO a menos de 3% do topo → B: D 532% (DD 35%), R 430% (41%), período todo 1.025% (35%); % do pool acima da MM50 acima da mediana, troca após 20 pregões → B: D 535% (30%), R 384% (53%), período todo 1.011% (34%).

**Prioridade do gap na carteira (09/12/2026; nenhuma regra adotada).** `src/alternancia/gap_prioridade.py`, planilha `results/campanhas_gap_prioridade.xlsx`. Mesmos A e B. Regras: reservar caixa para o gap (entradas que não são gap só usam o caixa acima de 1.000 a 6.000 USD), limitar as posições que não são gap (1 a 5 ao mesmo tempo), gap primeiro entre as entradas do mesmo pregão, e combinações.
- **Pela escolha em D, nada melhora.** A: a melhor em D é reserva 4.000 (467% contra 456%), que perde em R (364% contra 367%) e no período todo (940% contra 951%). B: a melhor em D é gap primeiro (542% contra 519%), que perde em R (275% contra 285%) e no período todo (880% contra 910%).
- "Máx. 2 não-gap" em B bate o atual nos três (D 529%, R 337%, período todo 999%), mas não é a escolhida em D, sobe o DD (período todo 44% contra 35%; R 56% contra 51%) e o efeito não segue o N (3 ajuda, 4 piora, 5 ≈ atual).
- **Por quê:** em D, quando um gap é perdido por falta de caixa, ~80% do caixa está preso em outros gaps; reservar caixa contra SSI ou 123 + Trap quase não recupera gaps (A: de 57 perdidos para 47–59). E os gaps perdidos valem pouco: 0 USD (A) e 29 USD (B) por trade com risco de 100, contra 117 e 152 dos gaps aceitos (os gaps se amontoam nas quedas fortes, e os últimos do amontoado rendem menos).
- Benchmark (ações do pool compradas e mantidas nos mesmos meses, soma): D 268%, R 199%, período todo 467%.

**Check do gap com barras de 1h (09/12/2026; não muda o padrão).** As 20 melhores da varredura atual (banca 10k, DD ≤ 35%, mesmos pools), desde 03/01/2023 (início do 1h), com o dia da entrada do gap resolvido hora a hora (`CAMP_GAP=1h_gap`: barra em que o preço chega ao gatilho e stop de −1% depois da entrada; os outros gatilhos seguem o diário). 1h das 38 ações do pool buscado em 09/12/2026.
- Média das 20, meses D: diário 111,3% (DD 22,9%) → 1h 87,7% (DD 25,5%); só os gaps 81,5% → 60,7%. Período todo (conferência): 144,9% → 106,7%; gaps 125,0% → 96,4%.
- Por trade de gap (sem repetir), risco de 100 USD: D 128 → 115 USD, período todo 129 → 119 USD. Stops no próprio dia da entrada: D 72 → 109 (37 a mais só no 1h; 2 só no diário). Na carteira a perda é maior que por trade, porque os stops do mesmo dia liberam caixa para outros gaps, que rendem menos.
- Benchmark (ações do pool compradas e mantidas nos mesmos meses, desde 03/01/2023, soma): D 112%, período todo 178%. Neste período curto, as 20 melhores ficam no nível do benchmark com o diário e abaixo dele com o 1h.
- Ressalva: em ações pequenas (RDVT, PLMR, AMSC, EZPW, NTRA, HALO, IREN) a máxima/mínima das barras de 1h (só pregão regular) difere do diário em mais de 0,2% em 23–74% dos dias; quando o 1h não chega ao gatilho, o dia segue a convenção diária.

**Sem gap (09/12/2026; comparação, não muda o padrão).** Mesma varredura atual (10k, pool de 5, desde 11/11/2011, entrada 0,01 USD acima do gatilho), só as combinações sem gap: as 20 melhores com DD até 35% em D são todas Inside + Trap (+ BVI / SSI / Trap MM50) com `stoch95_8`, risco 160–200.
- Média das 20 (D / R / período todo): sem gap 496% (DD 30%) / 116% (DD 71%) / 543% (DD 54%); com gap 675% (DD 33%) / 326% (DD 63%) / 963% (DD 54%). Benchmark: 268% / 199% / 467%.
- Desde 03/01/2023, com 1h no dia da entrada em todos os gatilhos (`CAMP_GAP=1h`): sem gap o 1h não muda nada (D 86,7% → 85,5%, DD 18%); com gap cai de 111,3% para 87,4% (DD 26%). Período todo: sem gap 84,4% → 84,9% (DD 31%); com gap 144,9% → 106,1% (DD 38%). Benchmark no período: D 112%, período todo 178%.
- Leitura: sem gap o resultado não depende da ordem dos preços dentro do dia, mas em 15 anos rende bem menos e vai muito mal nos meses R. Com o gap corrigido pelo 1h, em D ele empata com o sem gap e tem DD maior; no período todo ainda soma ~20 pontos.

**Gap com 5 min da IBKR, 15 anos (10/12/2026; padrão a partir desta data, escolha do usuário; `CAMP_GAP=diario` volta à convenção diária).** Exceção à regra dos dados, pedida pelo usuário em 09/12/2026: barras de 5 min (só pregão regular, negócios) baixadas da Interactive Brokers (`src/import_ibkr.py`, API só leitura) servem **só para a ordem** dos preços no dia da entrada do gap; preços, gatilho e stop continuam os do diário do TradingView (`CAMP_GAP=5m_gap`: stop no dia só se a mínima do diário chega ao stop **e** alguma barra de 5 min depois da entrada chega lá; os outros gatilhos seguem o diário).
- Dados: 38 ações desde 27/09/2011 ou desde a estreia; AVGO só desde 02/2016, MNST desde 06/2015, DELL desde 12/2018 e TMUS com ~2 anos a menos (contratos novos na IBKR). O diário montado com o 5 min bate com o TV: abertura, máxima e mínima iguais na mediana, fechamento a 0,01–0,17% (leilão de fechamento). IBM antes de 11/2021 vem ajustado pela cisão da Kyndryl (4,7%); o 5 min é posto na escala do diário do TV dia a dia. Cobertura dos gaps: 97% têm 5 min; os outros seguem a convenção diária.
- Média das 20 melhores (banca 10k, DD ≤ 35%, pool de 5, desde 11/11/2011), diário → 5 min: D 675% (DD 33%) → 481% (DD 39%); R 326% (DD 63%) → 195% (DD 71%); período todo 963% (DD 54%) → 680% (DD 58%). Só os gaps: D 385 → 218%, R 278 → 152%, período todo 698 → 444%.
- Por trade de gap com 5 min (sem repetir), risco de 100 USD: D 129 → 74 USD, R 110 → 59, período todo 141 → 91. Stops no próprio dia da entrada: D 1.578 → 2.565 (soma das 20). A convenção diária (candle de alta: mínima antes da máxima) esconde as quedas depois da entrada nos gaps que abrem abaixo do gatilho.
- Comparação: sem gap (seção acima) 496% / 116% / 543%; benchmark 268% / 199% / 467%. Com o 5 min, o gap ainda soma em D (481 contra 496 sem gap: empata, com DD maior) e em R (195 contra 116), e fica acima do benchmark em D e no período todo, mas abaixo dele em R.

**Varredura completa com o gap em 5 min (10/12/2026).** `python src/varredura_risco.py --desde 2011-11-11 --nome 15anos_pool5_5m --bancas 10000` (e `_R`, `_ALL` com `MONTHS=R` / `ALL`): 127 combinações x 14 saídas x 18 riscos, banca 10k, pool de 5, filtro MM50 + LENS, stop do gap −1%, entrada 1 centavo acima. Arquivos `results/campanhas_carteira{_varredura_risco_15anos_pool5_5m,10k_risco_15anos_pool5_5m}{,_R,_ALL}`.
- 20 melhores em D com DD até 35% (D / R / período todo): **500% (DD 31%) / 140% (DD 71%) / 594% (DD 53%)**; antes, com o gap no diário, 675 / 326 / 963%. Benchmark do pool nos mesmos meses (soma): 266% / 199% / 465%.
- O topo de D agora é quase todo **sem gap**: Inside + Trap + BVI (+ SSI / Trap MM50) com `stoch95_8`, risco 160–200 (até 558% em D), mas em R ficam em 78–135% com DD de 56–87%, abaixo do benchmark. As únicas com gap entre as 20 são Inside + Trap MM50 + Gap `stoch95_8` risco 150–190: 472–493% em D, 206–232% em R, 748–790% no período todo (DD 30–34% em D, 68–79% em R).
- Mediana de todas as combinações (D / R / período todo): 160 / 99 / 256% (antes 205 / 136 / 327%). Em D, mediana com gap 191% (antes 354%), sem gap 135% (igual).
- Setups do editor até 10/12/2026 (D / R / período todo, DD em D): SSI + Trap MM50 + Gap r100 `stoch95_14` 349 / 319 / 676% (32%), antes 511 / 400 / 995%; 123 + Trap + Trap MM50 + Gap r120 `stoch95_14` 328 / 234 / 574% (44%), antes 523 / 315 / 888%; Inside + Gap r90 `stoch95_8` 351 / 281 / 658% (31%), antes 415 / 436 / 895%.

**Setups do editor desde 11/12/2026** (escolhidos pelo usuário; gap pelo 5 min):

| Setup | Saída | Risco | D | R | Período todo |
|---|---|---|---|---|---|
| BVI + SSI + Trap MM50 + Gap | `stoch95_14` | 100 | +322% (29%) | +319% (58%) | +691% (35%) |
| Inside + Gap | `stoch95_8` | 80 | +312% (28%) | +263% (47%) | +590% (34%) |
| SSI + Trap MM50 + Gap | `stoch95_14` | 80 | +293% (25%) | +257% (46%) | +549% (30%) |
| 123 + Inside + SSI + Trap MM50 + Gap | `sinal` | 190 | +287% (26%) | +200% (37%) | +564% (33%) |

Benchmark do pool (soma dos meses): D 266%, R 199%, período todo 465%.

### Sem RDVT, KO, PM e DELL (12/12/2026; padrão a partir desta data)

O P&L por ação nas 1.778 combinações (127 gatilhos × 14 saídas, risco de 100 USD) mostra ações que perdem na maioria dos setups:

| Ação | Setups negativos, % (D / R / período todo) | Negativa nos 4 setups do editor em |
|---|---|---|
| RDVT | 81 / 95 / 96 | D, R e período todo |
| KO | 91 / 93 / 96 | D, R e período todo |
| PM | 77 / 63 / 69 | D |
| DELL | 9 / 81 / 38 | R |

O usuário mandou tirar as quatro do pool, que fica com 34 ações (`src/pool.py`). DELL foi escolhida olhando os meses R, e as outras três também perdem em R; por isso o R abaixo não é validação limpa. Além disso, as quatro saíram porque perderam nestes mesmos backtests, e o ganho tende a ser menor daqui para frente. Varredura completa em `results/campanhas_carteira10k_risco_15anos_pool5_5m_sem4{,_R,_ALL}.xlsx`.

| | D | R | Período todo |
|---|---|---|---|
| Mediana de todas as combinações, 38 → 34 ações | 159% → 175% | 98% → 124% | 256% → 289% |
| Combinações que melhoram | 77% | 83% | 84% |
| 20 melhores em D com DD até 35% | 500% (DD 30%) → 602% (DD 33%) | 140% (DD 71%) → 326% (DD 51%) | 594% (DD 53%) → 849% (DD 54%) |
| Benchmark do pool (soma dos meses) | 266% → 263% | 199% → 241% | 465% → 504% |

Os setups do editor, com 34 ações (retorno, DD):

| Setup | Saída | Risco | D | R | Período todo |
|---|---|---|---|---|---|
| BVI + SSI + Trap MM50 + Gap | `stoch95_14` | 100 | +510% (34%) | +382% (65%) | +929% (40%) |
| Inside + Gap | `stoch95_8` | 80 | +446% (33%) | +328% (47%) | +786% (40%) |
| SSI + Trap MM50 + Gap | `stoch95_14` | 80 | +433% (31%) | +314% (51%) | +751% (28%) |
| 123 + Inside + SSI + Trap MM50 + Gap | `sinal` | 190 | +322% (23%) | +234% (41%) | +628% (31%) |

Em D, o benchmark do pool quase não muda: o ganho vem de cortar os trades perdedores dessas ações, não de um pool melhor. O DD sobe um pouco nos três primeiros setups. O melhor em D passa a ser Inside + Trap MM50 + Gap, `stoch95_8`, risco 140: 646% em D (DD 34%), 309% em R (DD 64%) e 1034% no período todo.

### Setups do editor desde 14/12/2026 (escolhidos pelo usuário, banca de 5k)

Com o cancelamento (padrão desde 17/12/2026), no período todo, na ordem da tabela: +731% (29%), +691% (31%), +667% (34%) e +668% (29%). A tabela é da regra anterior.

Pool de 5 entre as 34 ações, banca única de 5.000 USD, quantidade pelo preço da ordem (retorno em % de 5.000, DD):

| Setup | Saída | Risco | D | R | Período todo |
|---|---|---|---|---|---|
| BVI + SSI + Trap MM50 + Gap | `stoch95_14` | 40 | +423% (27%) | +328% (56%) | +769% (32%) |
| Inside + Trap MM50 + Gap (entrou em 15/12/2026) | `sinal` | 70 | +347% (24%) | +275% (52%) | +679% (35%) |
| Inside + SSI + Gap | `sinal` | 70 | +309% (20%) | +291% (46%) | +664% (35%) |
| Inside + Gap | `sinal` | 70 | +314% (22%) | +278% (46%) | +646% (32%) |

Benchmark do pool: D 263%, R 241%, período todo 490% (desde 11/11/2011). Varredura completa com banca de 5k em `results/campanhas_carteira5k_risco_15anos_pool5_5m_sem4_qtdordem_5k*.xlsx`. A carteira real usa o Inside + Trap MM50 + Gap, risco 70, desde 15/12/2026.

### 5 min em todos os gatilhos e ordem cancelada (17/12/2026; padrão a partir desta data)

`CAMP_GAP=5m` usa o 5 min da IBKR para a ordem dos preços no dia da entrada em todos os gatilhos (antes só no gap, que fica igual). `CAMP_CANCELA=1`: menos no gap, a compra é cancelada se o preço perde a mínima do candle do sinal (no inside, o próprio inside) antes de chegar ao gatilho. Varredura completa (32.004 testes, banca 5k, período todo desde 11/11/2011, dados até 11/12/2026), arquivos com `_5mtodos_ALL` e `_5mtodos_cancela_ALL`.

| | Atual | Só 5 min em todos | 5 min + cancelamento |
|---|---|---|---|
| Mediana de todas (DD) | 460% (84%) | 462% (84%) | 461% (80%) |
| Mediana com gap / sem gap | 669 / 323% | 669 / 322% | 692 / 303% |
| 20 melhores com DD até 35% | 653% (32%) | 652% (32%) | 686% (32%) |
| Inside + Trap MM50 + Gap, `sinal`, r70 | 679% (35%) | 679% (35%) | 691% (31%) |
| BVI + SSI + Trap MM50 + Gap, `stoch95_14`, r40 | 769% (32%) | 765% (32%) | 731% (29%) |

Benchmark do pool: 490%. **Adotado pelo usuário em 17/12/2026** no backtest, no scan, no e-mail e no indicador (`CAMP_GAP=5m_gap CAMP_CANCELA=0` volta à regra antiga). O 5 min sozinho quase não muda nada; o efeito vem do cancelamento, que corta de 6% a 17% das entradas conforme o gatilho. Com saída `sinal` e risco 70, os trades cancelados de Inside perdiam (161 trades, −825 USD); os de 123 e Trap ganhavam.

Entradas entre 15/12 e 5/1 (15 janelas, 20 melhores com DD até 35% no teste novo): média de 9,6 USD por trade contra 20,6 no resto do ano, 7 janelas positivas e 8 negativas. Inside + Trap MM50 + Gap r70 `sinal`: −92 USD no total, por causa de 2018/19 (−733 USD).

### Volume (VPA) no setup padrão (21/12/2026; teste, não muda nada)

Volume Price Analysis (volume relativo, absorção, clímax, sem oferta/demanda, CMF, OBV, VWAP, perfil de volume, correlação preço-volume e outras: 39 medidas) no setup Inside + Trap MM50 + Gap, `sinal`, r70, banca 5k, período todo (11/11/2011 a 11/12/2026). Medidas no candle do sinal ou antes, menos o volume de 5 min do dia até a barra anterior à da entrada e as saídas (volume do dia, no fechamento). **Nenhum uso melhorou o setup de forma confiável; ele continua sem filtro de volume** (691%, DD 31%; benchmark do pool 490%).

Controle: a mesma busca com o volume embaralhado entre os sinais (filtros), deslocado no tempo (saídas) ou com escolhas sorteadas. A regra só vale se vencer o melhor resultado típico do controle.

| Uso do volume | Testes | Melhor | Melhor típico do controle |
|---|---|---|---|
| Filtro de entrada | 1.700 | 731% (DD 26%) | 740% |
| Pares de regras clássicas | 719 | 739% (28%) | sem controle; 9% vencem o setup |
| Saída (clímax, absorção, sem demanda, pavio, queda) | 56 | 715% (31%) | 727% |
| Prioridade do caixa entre sinais do mesmo dia | 78 | 762% (31%) | 757% |
| Escolha do pool | 23 | 708% (41%) | 708% (máximo de 60 sorteios) |

- Escolhendo o filtro só com os anos anteriores, 2016 a 2026: o melhor filtro dá 491%, a média dos 20 melhores 544%, o setup sem filtro 603%.
- Modelo linear com todas as medidas, treinado só no passado (entradas desde 2016): tirar os piores 10% dá de 450% a 511%, contra 577% sem ele.
- Tamanho da posição pelo volume chega a 898% (DD 38%), mas pelo risco médio maior: risco fixo de 90 USD dá 870% (38%). Com a mesma fração de sinais no risco maior, a melhor medida (736%) fica abaixo do melhor sorteio típico (753%).
- Aceitar só sinais de venda com volume >= 1,2x a média dá 850%, com DD de 65% e pior ano de −29%; com o volume embaralhado, vai de 501% a 1.004%.
- O que chegou mais perto: correlação preço-volume de 20 dias acima de 0,2 no sinal (25,9 contra 8,5 USD por sinal no pool; 10,7 contra 7,8 fora do pool). Efeito fraco fora do pool e compatível com sorte entre 39 medidas.

Os scripts do estudo não estão no repositório; a planilha é `results/campanhas_vpa_5k_ALL.xlsx` (fora do git).

### Setups do editor de 12/12 a 14/12/2026 (escolhidos pelo usuário)

Pool de 5 entre as 34 ações, banca 10k (retorno, DD), com a quantidade pelo preço da ordem (refeito em 14/12/2026):

| Setup | Saída | Risco | D | R | Período todo |
|---|---|---|---|---|---|
| SSI + Trap MM50 + Gap | `stoch95_14` | 90 | +487% (34%) | +340% (61%) | +825% (39%) |
| Inside + Trap MM50 + Gap | `stoch95_8` | 80 | +488% (27%) | +290% (48%) | +809% (35%) |
| Gap | `stoch95_8` | 80 | +276% (29%) | +352% (47%) | +716% (34%) |

Benchmark do pool (soma dos meses): D 263%, R 241%, período todo 504%.

Desde 14/12/2026 (escolha do usuário) a quantidade sai do preço e do stop da **ordem** (o gatilho, que o scan manda antes da abertura), mesmo quando a ação abre acima dele; antes saía do preço executado. O teto de caixa usa o mesmo preço. Em D: 487% (DD 34%), 488% (DD 27%) e 276% (DD 29%); o Gap sozinho não muda, porque só entra se abrir abaixo do gatilho. Benchmark do pool em D: 263%. `CARTEIRA_QTD=executado` volta à regra antiga. Com os dados de 14/12/2026, a regra antiga dava em R 326% (58%), 311% (46%) e 352% (47%), e no período todo 822% (37%), 809% (35%) e 716% (34%); a tabela acima tinha 329/310/350 e 825/808/714, com os dados de 12/12/2026.

## Carteira real (desde 14/12/2026)

O usuário opera manualmente, a partir dos alertas, a estratégia **Inside + Trap MM50 + Gap, risco 70 USD (59,5–80,5), saída `sinal`**, com banca de 5.000 USD e o pool de 5 entre as 34 ações (desde 15/12/2026, escolha do usuário; em 14/12/2026 foi SSI + Trap MM50 + Gap risco 90 com banca de 10.000 de manhã e BVI + SSI + Trap MM50 + Gap risco 40 `stoch95_14` à tarde, sem nenhuma execução registrada). Banca 5k, período todo, com o cancelamento de 17/12/2026: +691% (DD 31%), nenhum ano negativo (antes +679%, DD 35%); benchmark do pool 490%. As regras são as mesmas do backtest (`campanhas.py`, `carteira.py`, `pool.py`); só os dados mudam (`MONTHS=ALL`).

- **Onde roda** (desde 13/12/2026): três tarefas agendadas na nuvem do Claude Code, de segunda a sexta às 7:50 (pré, para chegar 1h30 antes da abertura; era 9:00 até 16/12/2026), 15:30 e 16:30 de Nova York (`CRON_TZ=America/New_York`, então o horário de verão americano já é seguido; em Brasília dá 9:50, 17:30 e 18:30 até março). Cada tarefa clona este repositório e o privado `remor61/trade-alert-dados` (dados, posições, cache do LENS, relatórios e o pacote LENS), segue `scripts/scan_nuvem.md` (passos em `scripts/nuvem.sh`), manda um e-mail pelo Gmail e faz commit no repositório de dados. E-mail em HTML (`src/email_alerta.py`, desde 14/12/2026): o que fazer, ordens em cartões, posições com régua de R e a venda stop do próximo pregão, gráfico da banca e o pool; no Pós também o resultado do dia (só o que foi registrado) e as trocas do pool. Tema escuro e valores em USD desde 15/12/2026. Assunto curto: etiqueta, momento, data e resumo, por exemplo `[AÇÃO] Pré 14/12 · 2 ordens + 5 gaps`. `[AÇÃO]` quando há ordem a enviar, venda, stop a conferir ou compra a registrar; `[ok]` quando não há nada; `[ERRO]` quando faltam dados ou um passo falhou. As tarefas locais do app ficaram desligadas. Antes de rodar algo local, dê `git pull` no repositório de dados.
- **Scans** (`scripts/nuvem.sh scan pre|fim|pos`, que chama `python src/alerta.py --momento ...`). Relatórios em `results/alertas/` do repositório de dados.
  - `pre`: pool do último fechamento, ordens de compra do dia (compra stop 0,01 acima do gatilho, stop, quantidade), gap condicional, stop e venda stop do dia das posições abertas.
  - Cancelamento (desde 17/12/2026): Inside e Trap MM50 trazem a mínima do candle do sinal; se a ação a perde antes de comprar (ou abre abaixo), o usuário cancela a ordem. O scan não acompanha o preço durante o dia: no `fim` ele avisa `CANCELAR` ou, se o dia chegou ao gatilho e também perdeu a mínima, que não sabe o que veio primeiro.
  - `fim`: candle em formação; vendas stop e compras atingidas, posições que abriram abaixo do nível de venda (vender no fechamento), pool provisório.
  - `pos`: pool com o fechamento, ordens de compra e de venda de amanhã e o indicador do TradingView atualizado.
  - Saída por sinal: qualquer gatilho de venda espelhado formado desde o candle da compra vira venda stop 0,01 abaixo da mínima dele, só no pregão seguinte (trap: dois, se o seguinte ficar dentro dele). Se abrir acima da máxima da véspera, a venda stop sobe para essa máxima − 0,01. Vale a mais alta entre elas e o stop. Se abrir no nível de venda ou abaixo, o backtest vende no fechamento; uma ordem stop na corretora executaria na abertura.
- **Posições**: o usuário informa cada execução; nada é assumido. `python src/alerta.py compra SYM QTD PRECO STOP GATILHO [data]`, `venda SYM PRECO [data] [motivo]`, `posicoes` (use `scripts/nuvem.sh registra ...`, que desde 24/12/2026 também refaz o painel web com os preços do último scan e publica). Arquivos em `data/carteira_real/` do repositório de dados. A quantidade do relatório vale mesmo se a ação abrir acima do gatilho (o backtest faz igual desde 14/12/2026). Caixa = 5.000 + realizado − posições abertas.
- **Dados**: a cota do conector TradingView é pequena (~50 chamadas por dia, ~5 por minuto, observado em 13/12/2026). Cada scan usa 1 `get-symbol-data-batch` (34 ações) + 1 `get-ohlcv` de referência (AAPL); `alerta.py faltando` lista no máximo 4 ações por scan que precisam de `get-ohlcv` (sem histórico ou mais de 1 pregão atrás). Ação com dados incompletos fica sem ordem e o relatório avisa.
- **Indicador "Campanhas ao vivo"** (`USER;f3713f0cae284ff98d1f6677333f60ab` na conta do usuário): todos os gatilhos (coloridos no filtro, cinza fora), LENS em faixa com as cores do editor, fundo azul no pool e quadro com o pool atual, as regras (gatilhos, entrada, stop, filtro e saída) e as ordens do próximo pregão da ação aberta; sem stoch nem médias. Desde 15/12/2026 simula os trades do setup na ação do gráfico (sem limite de caixa, desde 01/01/2026): compra, nível de venda de cada pregão e a saída com o motivo (sinal e qual gatilho, ou stop) e o resultado. Conferido contra o Python em WMT (250 pregões, gatilhos, LENS, pool e filtro iguais). LENS e pool embutidos desde 01/01/2026. **Pool automático (desde 18/12/2026):** depois do último dia embutido, o próprio indicador lê o LENS das 34 ações (portado para Pine) e anda o pool a cada pregão fechado, só no gráfico diário; não é mais preciso trocar a versão no gráfico. Conferido contra o Python com o pool congelado em 31/07/2026: 97 de 97 pregões iguais. Usa 34 dos 40 pedidos de dados do plano (mais 1 do 5 min). Se a lista de ações ou a regra do pool mudar (`src/pool.py`), mude também o Pine e troque a versão no gráfico.
- Em 13/12/2026 o `import_tv.py` regravou o `d.csv` de 25 ações só com o que restava nos logs; o histórico foi baixado de novo e conferido (os 3 setups do editor voltam a dar 483%, 499% e 276% nos meses D).

## Dados
`data/` e `results/` ficam fora do git: os dados são do TradingView e podem ser refeitos com `import_tv.py`.

## Robô de comparação

`src/robo.py` segue o scan à risca, com a mesma banca e o mesmo risco da carteira operada à mão, para medir quanto a execução manual muda o resultado. Não envia ordens. No scan Pós, refaz o pregão com as ordens que o scan tinha dado na véspera:

- os preços vêm do diário; as barras de 5 min do TradingView dizem o que aconteceu primeiro (gatilho, perda da mínima do sinal, stop). Só são buscadas para compras atingidas que cabem no caixa;
- se falta o 5 min, o pregão fica pendente e é refeito no Pós seguinte, sem estimativa;
- com mais de uma compra no dia, o caixa vai para a que aconteceu primeiro; o dinheiro das vendas só vale no dia seguinte;
- se a ação abre no nível de venda ou abaixo, vende na abertura, como uma ordem stop. O backtest vende no fechamento; o aviso do dia mostra a diferença;
- compra e stop na mesma barra de 5 min seguem a convenção do backtest e geram aviso;
- não desconta corretagem nem escorregamento. A regra de cancelamento vale desde o primeiro dia do robô, mesmo antes de ter entrado no scan.

O painel (aba Robô) e o e-mail do Pós comparam você, o robô e as 34 ações compradas e mantidas. Em cada trade diferente aparece o motivo do robô, tirado de `ordens.csv`, onde ele anota o que aconteceu com cada ordem do scan. `src/testa_robo.py --como-backtest` confere os trades um a um contra o backtest.
