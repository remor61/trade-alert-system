#!/bin/bash
# Publica o painel no Cloudflare Pages e guarda os segredos lá (nunca no git nem no chat).
#   web/configurar.sh          tudo: login no Cloudflare, projeto, token do GitHub, senha, autenticador e deploy
#   web/configurar.sh token    troca só o token do GitHub (ele expira; o site avisa quando isso acontecer)
#   web/configurar.sh senha    troca a senha (derruba as sessões abertas)
#   web/configurar.sh totp     gera um autenticador novo (o antigo deixa de valer)
#   web/configurar.sh deploy   só publica de novo (depois de mudar o visual)
set -e
cd "$(dirname "$0")"
PROJ=${PROJ:-campanhas-painel}
REPO=${DADOS_REPO:-remor61/trade-alert-dados}
W="npx --yes wrangler@3"

segredo() { printf '%s' "$2" | $W pages secret put "$1" --project-name "$PROJ" > /dev/null 2>&1 && echo "  ✓ $1"; }

login() {   # token de API do Cloudflare (só vale durante este script; não fica salvo) ou, sem ele, o login pelo navegador
  $W whoami 2>/dev/null | grep -q -i "associated with" && return
  echo "Token de API do Cloudflare (dash.cloudflare.com/profile/api-tokens → Create Token → modelo \"Edit Cloudflare Workers\")."
  read -rs -p "Cole o token (não aparece na tela) e Enter, ou só Enter para entrar pelo navegador: " CT; echo
  if [ -n "$CT" ]; then
    export CLOUDFLARE_API_TOKEN=$CT; unset CT
    $W whoami 2>/dev/null | grep -q -i "associated with" || { echo "  ✗ o Cloudflare recusou o token"; exit 1; }
    echo "  ✓ Cloudflare"
  else
    echo "→ Vai abrir uma aba do Cloudflare: clique em Allow em até 2 minutos."; $W login
  fi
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
  echo; echo "→ Publicando"; $W pages deploy public --project-name "$PROJ" --branch main --commit-dirty=true 2>&1 | grep -E "https://|Success|rror" || true
  echo; echo "Site: https://$PROJ.pages.dev"
}

case "${1:-tudo}" in
  tudo)   login; projeto; token; senha; totp; deploy ;;
  token)  login; token; deploy ;;
  senha)  login; senha; deploy ;;
  totp)   login; totp; deploy ;;
  deploy) login; deploy ;;
  *) echo "uso: $0 [tudo|token|senha|totp|deploy]"; exit 1 ;;
esac
