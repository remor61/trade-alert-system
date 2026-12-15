#!/bin/bash
# Passos do scan ao vivo na nuvem (tarefas agendadas do Claude Code). Os dados ficam no repositório privado
# remor61/trade-alert-dados, clonado ao lado deste (ou em $DADOS).
#   scripts/nuvem.sh faltando          ações que precisam de get-ohlcv (no máximo 4 por scan)
#   scripts/nuvem.sh scan pre|fim|pos  importa as respostas do TradingView dos logs e roda o scan
#   scripts/nuvem.sh indicador         gera results/campanhas_ao_vivo.pine (no repositório de dados)
#   scripts/nuvem.sh registra compra|venda ...   registra uma execução (mesmos argumentos de src/alerta.py)
#   scripts/nuvem.sh commit MSG        commit e push no repositório de dados
set -e
R=$(cd "$(dirname "$0")/.." && pwd)
D=${DADOS:-$(dirname "$R")/trade-alert-dados}
[ -d "$D/data" ] || { echo "repositório de dados não encontrado em $D"; exit 1; }
export DATA_ROOT=$D/data RESULTS=$D/results LENS_PATH=$D/LENS MONTHS=ALL PYTHONWARNINGS=ignore
PY=${PY:-python3}
case "$1" in
  faltando) $PY "$R/src/alerta.py" faltando ;;
  scan) $PY "$R/src/import_tv.py" --claude-logs --so-existentes > /dev/null; $PY "$R/src/import_batch.py" | tail -1; $PY "$R/src/alerta.py" --momento "$2" ;;
  indicador) $PY "$R/src/indicador_tv.py" ;;
  registra) shift; $PY "$R/src/alerta.py" "$@" ;;
  commit) cd "$D"; git add -A; git -c user.name="Scan Campanhas" -c user.email="noreply@anthropic.com" commit -qm "$2" || echo "nada para commitar"; git push -q origin HEAD:main ;;
  *) echo "uso: $0 faltando | scan pre|fim|pos | indicador | registra compra|venda ... | commit MSG"; exit 1 ;;
esac
