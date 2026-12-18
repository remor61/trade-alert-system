# Painel web da carteira Campanhas

Site privado e **somente leitura** para acompanhar a carteira real: patrimônio, caixa, posições abertas, trades encerrados, pool,
ordens calculadas pelo scan, estatísticas, regras e o backtest do mesmo setup.

## Como funciona

```
scan na nuvem (src/alerta.py)  ──►  results/painel.json  ──►  repositório privado trade-alert-dados
                                                                    │  (token só leitura)
navegador ──► Cloudflare Access (login) ──► Cloudflare Pages ──► functions/api/painel.js ──┘
```

- `src/painel.py` monta o JSON no fim de cada scan (Pré, Fim, Pós). O site lê esse arquivo a cada visita e de 5 em 5 minutos
  enquanto a aba está aberta; não há nada a gerar à mão.
- O backtest (`results/painel_backtest.json`) roda no computador local, que tem as barras de 5 min da IBKR:
  `scripts/painel_backtest.sh`. O próximo scan junta ele ao `painel.json`. Rode de novo quando a configuração mudar.

## Segurança: por que é só leitura

- O site é HTML, CSS e JS estáticos e **uma** função, `GET /api/painel`. Não há formulário, rota de escrita nem credencial
  de corretora em lugar nenhum dele.
- A única credencial é um token do GitHub *fine-grained* com acesso só ao repositório de dados e só **Contents: Read-only**.
  Mesmo vazado, ele não grava nada.
- O Cloudflare Access fica na frente do site inteiro: só entra quem estiver na lista de e-mails. A função ainda confere o JWT
  do Access (assinatura, audiência, emissor, validade e e-mail) e recusa tudo se faltar alguma configuração.
- Cabeçalhos (`public/_headers`): CSP sem script inline nem outras origens, sem iframe, sem indexação, sem referrer.

## Teste local

```bash
cp ../trade-alert-dados/results/painel.json web/public/painel.local.json
python3 -m http.server 8787 --bind 127.0.0.1 --directory web/public    # abre http://localhost:8787
```

Em `localhost` o site lê `painel.local.json` (fora do git) no lugar de `/api/painel`.

## Deploy (uma vez)

1. **Token do GitHub**: Settings → Developer settings → Fine-grained tokens → Generate. *Repository access*: só
   `trade-alert-dados`. *Permissions*: Contents = Read-only (nada mais). Validade de até 1 ano.
2. **Cloudflare Pages** (conta grátis), a partir desta pasta `web/`:
   ```bash
   cd web
   npx wrangler login
   npx wrangler pages project create campanhas-painel --production-branch main
   npx wrangler pages deploy public --project-name campanhas-painel
   ```
   A pasta `functions/` é encontrada sozinha porque o comando roda em `web/`.
3. **Cloudflare Access** (Zero Trust, grátis até 50 usuários): Access → Applications → Add → Self-hosted.
   Domínios: `campanhas-painel.pages.dev` e `*.campanhas-painel.pages.dev`. Política: *Allow*, *Include → Emails* = o seu e-mail.
   Login por código no e-mail (One-time PIN) ou Google. Copie a *Application Audience (AUD) Tag*.
4. **Variáveis do Pages** (Settings → Variables and Secrets, ambiente Production):
   - `GITHUB_TOKEN` (secret): o token do passo 1
   - `DADOS_REPO`: `remor61/trade-alert-dados`
   - `ACCESS_TEAM_DOMAIN`: `<sua-equipe>.cloudflareaccess.com`
   - `ACCESS_AUD`: a AUD do passo 3
   - `ALLOWED_EMAILS`: o seu e-mail (vários separados por vírgula)
   Depois rode o `pages deploy` de novo.
5. **Dados**: com `src/alerta.py` e `src/painel.py` no `main`, o próximo scan já grava o `painel.json`. Rode
   `scripts/painel_backtest.sh` uma vez para o backtest.

Para atualizar o visual: `npx wrangler pages deploy public --project-name campanhas-painel` de novo, em `web/`.
