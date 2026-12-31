#!/bin/bash
# Passos do scan ao vivo na nuvem (tarefas agendadas do Claude Code). Os dados ficam no repositório privado
# remor61/trade-alert-dados, clonado ao lado deste (ou em $DADOS).
#   scripts/nuvem.sh faltando          ações que precisam de get-ohlcv (no máximo 4 por scan)
#   scripts/nuvem.sh scan pre|fim|pos  importa as respostas do TradingView dos logs e roda o scan
#   scripts/nuvem.sh indicador         gera results/campanhas_ao_vivo.pine (no repositório de dados)
#   scripts/nuvem.sh registra compra|venda ...   registra uma execução (mesmos argumentos de src/alerta.py), refaz o painel web
#                                      e publica (commit e push): o site mostra a operação em até 5 minutos
#   scripts/nuvem.sh painel            só refaz e publica o painel (posições corrigidas à mão, por exemplo)
#   scripts/nuvem.sh robo              depois do fechamento: refaz o pregão do robô (src/robo.py) e diz que barras de 5 min faltam
#   scripts/nuvem.sh commit MSG        commit e push no repositório de dados
set -e
R=$(cd "$(dirname "$0")/.." && pwd)
D=${DADOS:-$(dirname "$R")/trade-alert-dados}
if [ ! -d "$D/data" ] && G=$(git -C "$R" rev-parse --path-format=absolute --git-common-dir 2>/dev/null); then   # numa worktree
  D=$(dirname "$(dirname "$G")")/trade-alert-dados
fi
[ -d "$D/data" ] || { echo "repositório de dados não encontrado em $D"; exit 1; }
export DATA_ROOT=$D/data RESULTS=$D/results LENS_PATH=$D/LENS MONTHS=ALL PYTHONWARNINGS=ignore
PY=${PY:-python3}
atualiza() { git -C "$D" pull -q --rebase --autostash origin main; }   # parte sempre das posições mais novas
publica() {   # refaz o painel e publica; se o painel falhar, o registro é publicado assim mesmo e o erro aparece
  ok=0; $PY "$R/src/painel.py" refaz || ok=1
  cd "$D"; git add data/carteira_real
  [ $ok = 0 ] && git add results/painel.json
  if git diff --cached --quiet; then echo "nada para publicar"
  else git -c user.name="Scan Campanhas" -c user.email="noreply@anthropic.com" commit -qm "$1"; fi
  git push -q origin HEAD:main || { atualiza; git push -q origin HEAD:main; }
  [ $ok = 0 ] && echo "publicado: o site atualiza em até 5 minutos" || { echo "ATENÇÃO: registro publicado, mas o painel NÃO foi atualizado"; return 1; }
}
case "$1" in
  faltando) $PY "$R/src/alerta.py" faltando ;;
  scan) $PY "$R/src/import_tv.py" --claude-logs --so-existentes > /dev/null; $PY "$R/src/import_batch.py" | tail -1; $PY "$R/src/alerta.py" --momento "$2" ;;
  robo) $PY "$R/src/import_tv.py" --claude-logs --so-existentes > /dev/null; $PY "$R/src/import_batch.py" | tail -1; $PY "$R/src/robo.py" avanca || echo "ROBO: parou, siga com o scan" ;;
  indicador) $PY "$R/src/indicador_tv.py" ;;
  registra) shift
    case "$1" in compra|venda) atualiza; $PY "$R/src/alerta.py" "$@"; publica "registro: $*" ;; *) $PY "$R/src/alerta.py" "$@" ;; esac ;;
  painel) atualiza; publica "painel: refeito" ;;
  commit) cd "$D"; git add -A; git -c user.name="Scan Campanhas" -c user.email="noreply@anthropic.com" commit -qm "$2" || echo "nada para commitar"; git push -q origin HEAD:main ;;
  *) echo "uso: $0 faltando | scan pre|fim|pos | robo | indicador | registra compra|venda ... | painel | commit MSG"; exit 1 ;;
esac
