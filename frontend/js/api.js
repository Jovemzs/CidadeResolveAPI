// Comunicação com a CidadeResolve API. O site e a API ficam no mesmo endereço.

const BASE = "/api/v1";
const CHAVE_TOKEN = "cidaderesolve.token";

export class ErroApi extends Error {
  constructor(status, erro) {
    super(erro?.mensagem || "Erro inesperado. Tente de novo.");
    this.status = status;
    this.codigo = erro?.codigo;
    this.detalhes = erro?.detalhes || [];
    // Campos extras de alguns erros (ex.: candidatos próximos, ocorrencia_id).
    this.dados = erro || {};
  }
}

export function obterToken() {
  try {
    return localStorage.getItem(CHAVE_TOKEN);
  } catch {
    return null;
  }
}

export function salvarToken(token) {
  try {
    localStorage.setItem(CHAVE_TOKEN, token);
  } catch {
    /* navegador sem armazenamento: a sessão dura só esta aba */
  }
}

export function limparToken() {
  try {
    localStorage.removeItem(CHAVE_TOKEN);
  } catch {
    /* nada a limpar */
  }
}

function cabecalhos() {
  const token = obterToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function chamar(url, opcoes) {
  try {
    return await fetch(url, opcoes);
  } catch {
    throw new ErroApi(0, { mensagem: "Não foi possível falar com o servidor. Verifique a conexão e tente de novo." });
  }
}

async function tratarErro(resposta) {
  const dados = await resposta.json().catch(() => null);
  if (resposta.status === 401 && obterToken()) {
    limparToken();
    window.dispatchEvent(new CustomEvent("sessao-expirada"));
  }
  throw new ErroApi(resposta.status, dados?.erro);
}

/**
 * Chama a API. `corpo` vai como JSON; `formulario` (FormData) vai como multipart;
 * `arquivo` é atalho para um único arquivo no campo "arquivo".
 */
export async function api(caminho, { metodo = "GET", corpo, formulario, arquivo, params } = {}) {
  const url = new URL(BASE + caminho, location.origin);
  for (const [chave, valor] of Object.entries(params || {})) {
    if (valor !== undefined && valor !== null && valor !== "") url.searchParams.set(chave, valor);
  }

  const headers = cabecalhos();
  let body;
  if (arquivo) {
    body = new FormData();
    body.append("arquivo", arquivo);
  } else if (formulario) {
    body = formulario;
  } else if (corpo !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(corpo);
  }

  const resposta = await chamar(url, { method: metodo, headers, body });
  if (!resposta.ok) await tratarErro(resposta);
  if (resposta.status === 204) return null;
  return resposta.json().catch(() => null);
}

/**
 * Fotos são privadas: a API só entrega com o token. Busca a imagem e devolve um
 * endereço local (blob:) para usar no <img>. Quem chama deve liberar com URL.revokeObjectURL.
 */
export async function imagemPrivada(url) {
  const resposta = await chamar(new URL(url, location.origin), { headers: cabecalhos() });
  if (!resposta.ok) await tratarErro(resposta);
  return URL.createObjectURL(await resposta.blob());
}
