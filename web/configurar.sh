#!/bin/bash
# Publica o painel no Cloudflare Pages e guarda os segredos lá (nunca no git nem no chat).
# O token do Cloudflare é pedido uma vez e fica nas Chaves do macOS deste computador.
#   web/configurar.sh          tudo: login no Cloudflare, projeto, token do GitHub, senha, autenticador e deploy
#   web/configurar.sh token    troca só o token do GitHub (ele expira; o site avisa quando isso acontecer)
#   web/configurar.sh senha    troca a senha (derruba as sessões abertas)
#   web/configurar.sh totp     gera um autenticador novo (o antigo deixa de valer)
#   web/configurar.sh deploy   só publica de novo (depois de mudar o visual)
#   web/configurar.sh cloudflare  troca o token do Cloudflare guardado nas Chaves do macOS e publica
set -e
cd "$(dirname "$0")"
PROJ=${PROJ:-campanhas-painel}
REPO=${DADOS_REPO:-remor61/trade-alert-dados}
W="npx --yes wrangler@3"

segredo() { printf '%s' "$2" | $W pages secret put "$1" --project-name "$PROJ" > /dev/null 2>&1 && echo "  ✓ $1"; }

CH=${CHAVE:-campanhas-painel-cloudflare}   # nome do item nas Chaves do macOS
vale() { $W whoami 2>/dev/null | grep -q -i "associated with"; }
login() {   # token de API do Cloudflare: pedido uma vez, guardado nas Chaves do macOS e lido de lá nas próximas
  local T novo=$1
  if [ -z "$novo" ]; then
    T=$(security find-generic-password -a "$USER" -s "$CH" -w 2>/dev/null || true)
    if [ -n "$T" ]; then
      export CLOUDFLARE_API_TOKEN=$T
      vale && { echo "  ✓ Cloudflare (token das Chaves do macOS)"; return; }
      unset CLOUDFLARE_API_TOKEN; echo "  ✗ o Cloudflare não aceitou o token guardado (revogado, vencido ou sem internet)"
    fi
  fi
  [ -t 0 ] || { echo "  ✗ falta o token: rode web/configurar.sh cloudflare num terminal"; exit 1; }
  echo "Token de API do Cloudflare (dash.cloudflare.com/profile/api-tokens → Create Token → modelo \"Edit Cloudflare Workers\")."
  read -rs -p "Cole o token (não aparece na tela) e Enter: " T; echo
  [[ "$T" =~ ^[A-Za-z0-9_-]+$ ]] || { echo "  ✗ isso não parece um token"; exit 1; }
  export CLOUDFLARE_API_TOKEN=$T
  vale || { echo "  ✗ o Cloudflare recusou o token"; exit 1; }
  # pelo stdin, para o token não aparecer na lista de processos
  printf 'add-generic-password -U -a "%s" -s "%s" -w "%s"\n' "$USER" "$CH" "$T" | security -i > /dev/null
  [ "$(security find-generic-password -a "$USER" -s "$CH" -w 2>/dev/null)" = "$T" ] && echo "  ✓ Cloudflare: token guardado nas Chaves do macOS, não será pedido de novo" \
    || echo "  ! o token vale, mas não foi guardado nas Chaves"
}

projeto() {
  if ! $W pages project list 2>/dev/null | grep -q "$PROJ"; then
    echo "→ Criando o projeto $PROJ"; $W pages project create "$PROJ" --production-branch main > /dev/null
  fi
}

token() {
  echo; echo "Token do GitHub (fine-grained, só Contents: Read-only em $REPO)."
  read -rs -p "Cole o token (não aparece na tela) e Enter: " T; echo
  c=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $T" -H 'Accept: application/vnd.github.raw+json' \
      "https://api.github.com/repos/$REPO/contents/results/painel.json")
  [ "$c" = 200 ] || { echo "  ✗ o GitHub recusou o token (HTTP $c): confira o repositório e a permissão Contents"; exit 1; }
  segredo GITHUB_TOKEN "$T"; segredo DADOS_REPO "$REPO"; unset T
}

senha() {
  echo; echo "Senha do site (pelo menos 12 caracteres; use uma que não usa em outro lugar)."
  while :; do
    read -rs -p "Senha: " S1; echo; read -rs -p "De novo: " S2; echo
    [ "$S1" != "$S2" ] && { echo "  as duas não batem"; continue; }
    [ ${#S1} -lt 12 ] && { echo "  muito curta"; continue; }
    break
  done
  H=$(SENHA="$S1" python3 - <<'PY'
import os, hashlib, secrets
s, n = secrets.token_bytes(16), 100000   # 100.000 é o máximo de iterações do PBKDF2 no Cloudflare
print('pbkdf2$%d$%s$%s' % (n, s.hex(), hashlib.pbkdf2_hmac('sha256', os.environ['SENHA'].encode(), s, n).hex()))
PY
)
  unset S1 S2; segredo SENHA_HASH "$H"
  segredo SESSAO_CHAVE "$(python3 -c 'import secrets;print(secrets.token_hex(32))')"
}

totp() {
  K=$(python3 -c 'import base64,secrets;print(base64.b32encode(secrets.token_bytes(20)).decode())')
  segredo TOTP_SECRET "$K"
  U="otpauth://totp/Campanhas:painel?secret=$K&issuer=Campanhas&digits=6&period=30"
  echo; echo "Autenticador: no app (Google Authenticator, 1Password, Authy…), adicione lendo o QR abaixo"
  echo "ou digitando a chave: $K"
  npx --yes qrcode-terminal "$U" --small 2>/dev/null || true
  echo; read -r -p "Depois de adicionar no app, Enter para seguir... " _
  unset K U
}

deploy() {
  local P L; P=$(mktemp -d); cp -R public functions "$P"/; rm -f "$P/public/painel.local.json"   # os dados de teste nunca sobem
  echo; echo "→ Publicando"
  if L=$(cd "$P" && $W pages deploy public --project-name "$PROJ" --branch main --commit-dirty=true 2>&1); then
    echo "$L" | grep -E "Success|complete" || true; rm -rf "$P"; echo; echo "Site: https://$PROJ.pages.dev"
  else echo "$L" | tail -8; rm -rf "$P"; echo "  ✗ NÃO publicou"; exit 1; fi
}

case "${1:-tudo}" in
  tudo)   login; projeto; token; senha; totp; deploy ;;
  token)  login; token; deploy ;;
  senha)  login; senha; deploy ;;
  totp)   login; totp; deploy ;;
  deploy) login; deploy ;;
  cloudflare) login novo; deploy ;;
  *) echo "uso: $0 [tudo|token|senha|totp|deploy|cloudflare]"; exit 1 ;;
esac
