// GET /api/painel: devolve results/painel.json do repositório privado de dados. Só leitura.
// Só chega aqui quem passou pelo login (functions/_middleware.js), e o middleware recusa qualquer método que não seja GET/HEAD.
// Variáveis: GITHUB_TOKEN (secret; token fine-grained só "Contents: Read-only" no repositório de dados) e DADOS_REPO.
const resp = (obj, status) => new Response(JSON.stringify(obj), {
  status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });

export async function onRequestGet({ env }) {
  if (!env.GITHUB_TOKEN || !env.DADOS_REPO) return resp({ erro: 'site sem configuração do GitHub' }, 503);
  const r = await fetch(`https://api.github.com/repos/${env.DADOS_REPO}/contents/results/painel.json?ref=main`, {
    headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: 'application/vnd.github.raw+json',
               'User-Agent': 'painel-campanhas', 'X-GitHub-Api-Version': '2022-11-28' } });
  if (r.status === 401) return resp({ erro: 'o token do GitHub expirou ou foi revogado: gere outro e rode web/configurar.sh token' }, 502);
  if (!r.ok) return resp({ erro: `GitHub respondeu ${r.status}` }, 502);
  return new Response(r.body, { headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
}
