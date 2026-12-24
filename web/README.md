# Painel web da carteira Campanhas

Site privado e **somente leitura** para acompanhar a carteira real: patrimônio, caixa, posições abertas, trades encerrados, pool,
ordens calculadas pelo scan, estatísticas, regras e o backtest do mesmo setup.

## Como funciona

```
scan na nuvem (src/alerta.py)  ──►  results/painel.json  ──►  repositório privado trade-alert-dados
                                                                    │  (token só leitura)
navegador ──► login (senha + autenticador) ──► Cloudflare Pages ──► functions/api/painel.js ──┘
```

- `src/painel.py` monta o JSON no fim de cada scan (Pré, Fim, Pós). O site lê esse arquivo a cada visita e de 5 em 5 minutos
  enquanto a aba está aberta; não há nada a gerar à mão.
- O backtest mostrado no site é um arquivo pronto (`results/painel_backtest.json`): o site não roda backtest. Ele é gerado
  fora do site, no computador que tem as barras de 5 min da IBKR (`scripts/painel_backtest.sh`), só quando a configuração muda.

## Segurança: por que é só leitura

- `functions/_middleware.js` fica na frente de tudo (páginas, arquivos e API): sem sessão válida, só a tela de login abre.
  Login em duas telas: usuário (`remor`, ou a variável `USUARIO`) e senha (PBKDF2-SHA256, 100.000 iterações), que o gerenciador
  de senhas salva; depois o código de 6 dígitos de um app autenticador (TOTP), com até 5 minutos entre as duas. Sessão em cookie
  assinado (HMAC), HttpOnly, Secure, SameSite=Strict, 7 dias; trocar a senha derruba todas as sessões. Erro de login espera 1,5 s.
- Fora o envio do login, o site recusa qualquer método que não seja GET/HEAD (405). Não há formulário, rota de escrita nem
  credencial de corretora em lugar nenhum dele.
- A única credencial de dados é um token do GitHub *fine-grained* só com **Contents: Read-only** no repositório de dados.
  Mesmo vazado, ele não grava nada. Quando expira, o site avisa; troque com `web/configurar.sh token`.
- Segredos (`SENHA_HASH`, `TOTP_SECRET`, `SESSAO_CHAVE`, `GITHUB_TOKEN`) ficam só no Cloudflare, definidos pelo script.
- Cabeçalhos (`public/_headers`): CSP sem script inline nem outras origens, sem iframe, sem indexação, sem referrer.

## Teste local

```bash
cp ../trade-alert-dados/results/painel.json web/public/painel.local.json
python3 -m http.server 8787 --bind 127.0.0.1 --directory web/public    # abre http://localhost:8787
```

Em `localhost` o site lê `painel.local.json` (fora do git) no lugar de `/api/painel` (sem o login, que só roda no Cloudflare).

## Deploy

Pré-requisitos: conta no Cloudflare e um token do GitHub fine-grained (só `trade-alert-dados`, só Contents = Read-only).

```bash
web/configurar.sh            # token do Cloudflare, projeto, token, senha, autenticador e deploy
web/configurar.sh token      # trocar o token do GitHub quando expirar
web/configurar.sh senha      # trocar a senha
web/configurar.sh totp       # autenticador novo
web/configurar.sh deploy     # publicar de novo depois de mudar o visual
web/configurar.sh cloudflare # trocar o token do Cloudflare
```

O token do Cloudflare é pedido uma vez e fica nas Chaves do macOS (item `campanhas-painel-cloudflare`); os próximos
deploys não perguntam nada. Para esquecê-lo: `security delete-generic-password -s campanhas-painel-cloudflare`.

O site fica em `https://campanhas-painel.pages.dev`. Os dados se atualizam sozinhos quando `src/alerta.py` e `src/painel.py`
estão no `main` (os scans da nuvem rodam a partir dele).
