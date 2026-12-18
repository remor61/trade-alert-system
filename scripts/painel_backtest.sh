#!/bin/bash
# Gera o backtest do painel web (results/painel_backtest.json no repositório de dados) e faz commit lá.
# Roda no computador local, que tem as barras de 5 min da IBKR em data/<TICKER>/m5_ibkr.csv (o repositório de dados não tem).
# O próximo scan da nuvem junta esse arquivo ao painel.json. Rode de novo quando a configuração da carteira real mudar.
#   scripts/painel_backtest.sh            gera e faz commit + push no repositório de dados
#   scripts/painel_backtest.sh --so-gera  só gera, sem commit
set -e
R=$(cd "$(dirname "$0")/.." && pwd)
D=${DADOS:-$(cd "$R" && git rev-parse --path-format=absolute --git-common-dir | xargs dirname | xargs dirname)/trade-alert-dados}
INTRA=${INTRA_ROOT:-$(cd "$R" && git rev-parse --path-format=absolute --git-common-dir | xargs dirname)/data}
PY=${PY:-python3}
[ -d "$D/data" ] || { echo "repositório de dados não encontrado em $D (use DADOS=...)"; exit 1; }
[ -f "$INTRA/AAPL/m5_ibkr.csv" ] || { echo "barras de 5 min não encontradas em $INTRA (use INTRA_ROOT=...)"; exit 1; }
(cd "$D" && git pull -q)
DATA_ROOT=$D/data RESULTS=$D/results LENS_PATH=$D/LENS INTRA_ROOT=$INTRA MONTHS=ALL PYTHONWARNINGS=ignore $PY "$R/src/painel.py" backtest
[ "$1" = "--so-gera" ] && exit 0
cd "$D"; git add results/painel_backtest.json
git commit -qm "painel: backtest $(date +%Y-%m-%d)" || echo "nada para commitar"; git push -q origin HEAD:main
