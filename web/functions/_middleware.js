// Porta de entrada de TODO o site (páginas, arquivos e /api): sem sessão válida, nada passa.
// Login: senha (PBKDF2-SHA256) + código de 6 dígitos de um app autenticador (TOTP, RFC 6238).
// Só leitura: além do login, qualquer método que não seja GET/HEAD é recusado (405).
// Segredos (definidos por web/configurar.sh, nunca no código):
//   SENHA_HASH    pbkdf2$<iterações>$<sal hex>$<hash hex>
//   TOTP_SECRET   chave base32 do app autenticador
//   SESSAO_CHAVE  chave aleatória para assinar o cookie da sessão
const SESSAO_DIAS = 7;
const enc = new TextEncoder();
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
const unhex = h => new Uint8Array(h.match(/../g).map(x => parseInt(x, 16)));
const b64u = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

function iguais(a, b) {   // comparação em tempo constante
  if (a.length !== b.length) return false;
  let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

async function hmac(alg, chave, dado) {
  const k = await crypto.subtle.importKey('raw', chave, { name: 'HMAC', hash: alg }, false, ['sign']);
  return crypto.subtle.sign('HMAC', k, dado);
}

async function senhaOk(senha, guardado) {
  const [tipo, it, sal, h] = String(guardado).split('$');
  if (tipo !== 'pbkdf2' || !it || !sal || !h) return false;
  const k = await crypto.subtle.importKey('raw', enc.encode(senha), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: unhex(sal), iterations: +it }, k, 256);
  return iguais(hex(bits), h);
}

function base32(s) {
  const A = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'; let bits = '', out = [];
  for (const c of s.replace(/[\s=]/g, '').toUpperCase()) { const v = A.indexOf(c); if (v < 0) throw new Error('base32'); bits += v.toString(2).padStart(5, '0'); }
  for (let i = 0; i + 8 <= bits.length; i += 8) out.push(parseInt(bits.slice(i, i + 8), 2));
  return new Uint8Array(out);
}

async function totp(chave, passo) {
  const c = new ArrayBuffer(8); new DataView(c).setUint32(4, passo);
  const h = new Uint8Array(await hmac('SHA-1', chave, c)), o = h[19] & 15;
  const n = ((h[o] & 127) << 24 | h[o + 1] << 16 | h[o + 2] << 8 | h[o + 3]) % 1e6;
  return String(n).padStart(6, '0');
}

async function codigoOk(codigo, secreto) {
  codigo = String(codigo || '').replace(/\s/g, '');
  if (!/^\d{6}$/.test(codigo)) return false;
  const chave = base32(secreto), passo = Math.floor(Date.now() / 30000);
  let ok = false;
  for (const d of [-1, 0, 1]) ok = iguais(await totp(chave, passo + d), codigo) || ok;   // tolera 30 s de relógio
  return ok;
}

async function assinatura(env, exp) {   // muda junto com a senha: trocar a senha derruba as sessões abertas
  return b64u(await hmac('SHA-256', enc.encode(env.SESSAO_CHAVE), enc.encode(`v1|${exp}|${env.SENHA_HASH}`)));
}

async function sessaoOk(request, env) {
  const m = (request.headers.get('Cookie') || '').match(/(?:^|;\s*)sessao=([^;]+)/);
  if (!m) return false;
  const [exp, sig] = m[1].split('.');
  if (!exp || !sig || !(+exp > Date.now() / 1000)) return false;
  return iguais(await assinatura(env, exp), sig);
}

const CAB = {
  'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store', 'x-frame-options': 'DENY', 'referrer-policy': 'same-origin',   // com no-referrer o Chrome manda Origin: null no login
  'x-content-type-options': 'nosniff', 'x-robots-tag': 'noindex, nofollow', 'strict-transport-security': 'max-age=31536000',
  'content-security-policy': "default-src 'none'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
};

function pagina(erro, status = 200) {
  return new Response(`<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Campanhas · entrar</title>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>*{box-sizing:border-box;margin:0}body{min-height:100vh;display:grid;place-items:center;background:#050505;color:#f4f4f5;font-family:'Plus Jakarta Sans',system-ui,sans-serif;overflow:hidden}
.g{position:fixed;left:50%;top:-420px;width:1100px;height:900px;transform:translateX(-50%);background:radial-gradient(closest-side,rgba(255,90,31,0) 52%,rgba(255,90,31,.55) 62%,rgba(255,120,40,.18) 70%,transparent 80%);filter:blur(8px)}
form{position:relative;width:min(360px,90vw);padding:30px;border-radius:24px;background:linear-gradient(160deg,rgba(255,255,255,.09),rgba(255,255,255,.02));border:1px solid rgba(255,255,255,.1);backdrop-filter:blur(22px);box-shadow:inset 0 1px 0 rgba(255,255,255,.12),0 20px 60px rgba(0,0,0,.5)}
h1{font-size:22px;font-weight:600;display:flex;gap:10px;align-items:center;margin-bottom:6px}h1 i{width:26px;height:26px;border-radius:50%;background:#ff5a1f;display:grid;place-items:center;font-style:normal;font-size:13px}
p{color:#9a9aa3;font-size:13px;margin-bottom:22px}label{display:block;font-size:12px;color:#9a9aa3;margin:14px 0 6px}
input{width:100%;padding:12px 14px;border-radius:12px;border:1px solid rgba(255,255,255,.14);background:rgba(255,255,255,.05);color:#f4f4f5;font:inherit;font-size:15px;outline:none}input:focus{border-color:#ff5a1f}
button{margin-top:22px;width:100%;padding:12px;border:0;border-radius:999px;background:#ff5a1f;color:#fff;font:inherit;font-weight:600;cursor:pointer;box-shadow:0 0 24px rgba(255,90,31,.4)}
.e{margin-top:14px;color:#f87171;font-size:13px}</style></head><body><div class="g"></div>
<form method="post" action="/login"><h1><i>C</i>Campanhas</h1><p>Painel somente leitura da carteira real</p>
<label for="s">Senha</label><input id="s" name="senha" type="password" autocomplete="current-password" required autofocus>
<label for="c">Código do autenticador</label><input id="c" name="codigo" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9 ]{6,7}" maxlength="7" required>
<button type="submit">Entrar</button>${erro ? `<div class="e">${erro}</div>` : ''}</form></body></html>`, { status, headers: CAB });
}

export async function onRequest({ request, env, next }) {
  const url = new URL(request.url), m = request.method;
  if (!env.SENHA_HASH || !env.TOTP_SECRET || !env.SESSAO_CHAVE) return new Response('site sem configuração', { status: 503 });
  if (url.pathname === '/login') {
    if (m === 'GET' || m === 'HEAD') return pagina('');
    if (m !== 'POST') return new Response(null, { status: 405 });
    const origem = request.headers.get('Origin'), site = request.headers.get('Sec-Fetch-Site');   // envio só a partir do próprio site
    if (!(origem === url.origin || ((!origem || origem === 'null') && site === 'same-origin'))) return new Response(null, { status: 403 });
    let f; try { f = await request.formData(); } catch { return pagina('Requisição inválida.', 400); }
    const ok = (await senhaOk(String(f.get('senha') || ''), env.SENHA_HASH)) & (await codigoOk(f.get('codigo'), env.TOTP_SECRET));
    if (!ok) { await new Promise(r => setTimeout(r, 1500)); return pagina('Senha ou código incorretos.', 401); }
    const exp = Math.floor(Date.now() / 1000) + SESSAO_DIAS * 86400;
    return new Response(null, { status: 303, headers: { Location: '/', 'cache-control': 'no-store',
      'Set-Cookie': `sessao=${exp}.${await assinatura(env, exp)}; Path=/; Max-Age=${SESSAO_DIAS * 86400}; HttpOnly; Secure; SameSite=Strict` } });
  }
  if (m !== 'GET' && m !== 'HEAD') return new Response(null, { status: 405 });   // o site só lê
  if (url.pathname === '/sair') return new Response(null, { status: 303, headers: { Location: '/login', 'Set-Cookie': 'sessao=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict' } });
  if (await sessaoOk(request, env)) return next();
  if (url.pathname.startsWith('/api/')) return new Response(JSON.stringify({ erro: 'sessão expirada' }), { status: 401, headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } });
  return new Response(null, { status: 303, headers: { Location: '/login', 'cache-control': 'no-store' } });
}
