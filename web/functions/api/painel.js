// GET /api/painel: devolve results/painel.json do repositório privado de dados. Só leitura.
// O site não tem nenhuma rota que grave nada ou fale com corretora: esta é a única função, e só responde a GET.
// Defesa em profundidade: além do Cloudflare Access na frente do site, a função confere o JWT do Access
// (assinatura, aud, iss, validade e e-mail) e recusa tudo se faltar configuração.
// Variáveis (Pages > Settings > Variables and Secrets):
//   GITHUB_TOKEN        token fine-grained, só "Contents: Read-only", só no repositório de dados (secret)
//   DADOS_REPO          remor61/trade-alert-dados
//   ACCESS_TEAM_DOMAIN  <equipe>.cloudflareaccess.com
//   ACCESS_AUD          "Application Audience (AUD) Tag" da aplicação do Access
//   ALLOWED_EMAILS      e-mails liberados, separados por vírgula

const b64url = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(s.length / 4) * 4, '=')), c => c.charCodeAt(0));
const dec = s => JSON.parse(new TextDecoder().decode(b64url(s)));
let certs = null, certsAt = 0;

async function chaves(team) {
  if (certs && Date.now() - certsAt < 3600e3) return certs;
  const r = await fetch(`https://${team}/cdn-cgi/access/certs`);
  if (!r.ok) throw new Error('certs');
  certs = (await r.json()).keys; certsAt = Date.now();
  return certs;
}

async function acessoValido(request, env) {
  const { ACCESS_TEAM_DOMAIN: team, ACCESS_AUD: aud, ALLOWED_EMAILS: emails } = env;
  if (!team || !aud || !emails) return null;
  const cookie = (request.headers.get('Cookie') || '').match(/CF_Authorization=([^;]+)/);
  const jwt = request.headers.get('Cf-Access-Jwt-Assertion') || (cookie && cookie[1]);
  if (!jwt) return null;
  const [h, p, s] = jwt.split('.');
  if (!h || !p || !s) return null;
  const head = dec(h), body = dec(p);
  if (head.alg !== 'RS256') return null;
  const jwk = (await chaves(team)).find(k => k.kid === head.kid);
  if (!jwk) return null;
  const key = await crypto.subtle.importKey('jwk', jwk, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
  const ok = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64url(s), new TextEncoder().encode(`${h}.${p}`));
  const now = Date.now() / 1000;
  const auds = Array.isArray(body.aud) ? body.aud : [body.aud];
  const lista = emails.split(',').map(e => e.trim().toLowerCase()).filter(Boolean);
  if (!ok || !auds.includes(aud) || body.iss !== `https://${team}` || !(body.exp > now) || (body.nbf && body.nbf > now + 60)) return null;
  if (!lista.includes(String(body.email || '').toLowerCase())) return null;
  return body.email;
}

const resp = (obj, status) => new Response(JSON.stringify(obj), {
  status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });

export async function onRequestGet({ request, env }) {
  let email = null;
  try { email = await acessoValido(request, env); } catch (e) { email = null; }
  if (!email) return resp({ erro: 'acesso negado' }, 403);
  if (!env.GITHUB_TOKEN || !env.DADOS_REPO) return resp({ erro: 'site sem configuração' }, 500);
  const r = await fetch(`https://api.github.com/repos/${env.DADOS_REPO}/contents/results/painel.json?ref=main`, {
    headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: 'application/vnd.github.raw+json',
               'User-Agent': 'painel-campanhas', 'X-GitHub-Api-Version': '2022-11-28' } });
  if (!r.ok) return resp({ erro: `GitHub respondeu ${r.status}` }, 502);
  return new Response(r.body, { headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
}
