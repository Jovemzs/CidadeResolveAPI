import { api, limparToken, obterToken, salvarToken } from "./api.js";
import { desenhar, h } from "./html.js";
import { estadoErro } from "./ui.js";
import * as cadastrar from "./paginas/cadastrar.js";
import * as categorias from "./paginas/categorias.js";
import * as detalhe from "./paginas/detalhe.js";
import * as entrar from "./paginas/entrar.js";
import * as formulario from "./paginas/formulario.js";
import * as lista from "./paginas/lista.js";
import * as meusReportes from "./paginas/meus-reportes.js";
import * as painel from "./paginas/painel.js";
import * as reportar from "./paginas/reportar.js";
import * as termos from "./paginas/termos.js";
import * as verificar from "./paginas/verificar.js";

const ROTAS = [
  { padrao: /^\/$/, pagina: lista, titulo: "Problemas" },
  { padrao: /^\/meus-reportes$/, pagina: meusReportes, exige: "login", titulo: "Meus reportes" },
  { padrao: /^\/(reportar|nova)$/, pagina: reportar, exige: "login", titulo: "Reportar problema" },
  { padrao: /^\/ocorrencias\/(\d+)$/, pagina: detalhe, titulo: "Problema" },
  { padrao: /^\/ocorrencias\/(\d+)\/reportar$/, pagina: reportar, exige: "login", titulo: "Reportar também" },
  { padrao: /^\/ocorrencias\/(\d+)\/editar$/, pagina: formulario, exige: "gestor", titulo: "Editar problema" },
  { padrao: /^\/entrar$/, pagina: entrar, titulo: "Entrar" },
  { padrao: /^\/cadastrar$/, pagina: cadastrar, titulo: "Criar conta" },
  { padrao: /^\/verificar$/, pagina: verificar, exige: "login", titulo: "Confirmar celular" },
  { padrao: /^\/termos$/, pagina: termos, titulo: "Termos de uso e privacidade" },
  { padrao: /^\/painel$/, pagina: painel, exige: "gestor", titulo: "Painel de indicadores" },
  { padrao: /^\/categorias$/, pagina: categorias, exige: "gestor", titulo: "Categorias" },
];

const sessao = { usuario: null };
const principal = document.getElementById("conteudo");
const nav = document.getElementById("nav");
let renderizacaoAtual = 0;

function navegar(caminho) {
  if (location.hash === `#${caminho}`) renderizar();
  else location.hash = `#${caminho}`;
}

function avisar(mensagem, tipo = "ok") {
  const aviso = document.createElement("div");
  aviso.className = tipo === "erro" ? "aviso aviso-erro" : "aviso";
  aviso.textContent = mensagem;
  document.getElementById("avisos").append(aviso);
  setTimeout(() => aviso.remove(), 4500);
}

async function carregarUsuario() {
  if (!obterToken()) {
    sessao.usuario = null;
    return;
  }
  try {
    sessao.usuario = await api("/auth/eu");
  } catch {
    limparToken();
    sessao.usuario = null;
  }
}

async function iniciarSessao(token) {
  salvarToken(token);
  await carregarUsuario();
}

function sair() {
  limparToken();
  sessao.usuario = null;
  avisar("Você saiu da sua conta.");
  navegar("/");
}

function desenharNav(caminho) {
  const u = sessao.usuario;
  const atual = (destino) => (caminho === destino ? h`aria-current="page"` : "");
  const link = (destino, texto) => h`<a href="#${destino}" ${atual(destino)}>${texto}</a>`;
  const gestor = u?.papel === "GESTOR";
  const reportando = /^\/(reportar|nova)$/.test(caminho);
  desenhar(
    nav,
    h`
      ${link("/", "Problemas")}
      ${u && !gestor ? link("/meus-reportes", "Meus reportes") : ""}
      ${gestor ? [link("/painel", "Painel"), link("/categorias", "Categorias")] : ""}
      ${gestor ? "" : h`<a class="botao" href="#/reportar" ${reportando ? h`aria-current="page"` : ""}>Reportar problema</a>`}
      ${u
        ? h`${!gestor && !u.telefone_verificado
              ? h`<a class="etiqueta etiqueta-alerta selo-celular" href="#/verificar" ${atual("/verificar")}>Confirmar celular</a>` : ""}
            <span class="nav-usuario">${u.nome.split(" ")[0]}${gestor ? h` <span class="etiqueta">Gestor</span>` : ""}</span>
            <button type="button" class="link" data-acao="sair">Sair</button>`
        : link("/entrar", "Entrar")}
    `,
  );
  nav.querySelector('[data-acao="sair"]')?.addEventListener("click", sair);
}

async function renderizar() {
  const [caminho, busca = ""] = (location.hash.slice(1) || "/").split("?");
  const consulta = new URLSearchParams(busca);
  const rota = ROTAS.find((r) => r.padrao.test(caminho));
  desenharNav(caminho);

  if (!rota) {
    document.title = "Página não encontrada · CidadeResolve";
    desenhar(principal, h`<section class="vazio"><h1>Página não encontrada</h1>
      <p>O endereço não corresponde a nenhuma página do CidadeResolve.</p>
      <a class="botao" href="#/">Ver problemas</a></section>`);
    return;
  }
  if (rota.exige && !sessao.usuario) {
    navegar(`/entrar?volta=${encodeURIComponent(caminho)}`);
    return;
  }
  if (rota.exige === "gestor" && sessao.usuario.papel !== "GESTOR") {
    desenhar(principal, h`<section class="vazio"><h1>Área de gestores</h1>
      <p>Esta página é usada pela equipe que atende os problemas.</p>
      <a class="botao" href="#/">Ver problemas</a></section>`);
    return;
  }

  document.title = `${rota.titulo} · CidadeResolve`;
  const numero = ++renderizacaoAtual;
  const contexto = {
    params: caminho.match(rota.padrao).slice(1),
    consulta,
    opcoes: rota.opcoes || {},
    sessao,
    navegar,
    avisar,
    iniciarSessao,
    recarregarUsuario: carregarUsuario,
    ehAtual: () => numero === renderizacaoAtual,
  };

  desenhar(principal, h`<p class="carregando">Carregando…</p>`);
  window.scrollTo(0, 0);
  try {
    await rota.pagina.render(principal, contexto);
  } catch (erro) {
    if (!contexto.ehAtual()) return;
    const naoExiste = erro.status === 404;
    desenhar(principal, estadoErro(naoExiste ? "Página não encontrada" : "Não foi possível abrir esta página", erro.message, { tentarDeNovo: !naoExiste }));
    principal.querySelector('[data-acao="tentar-de-novo"]')?.addEventListener("click", renderizar);
  }
  principal.focus({ preventScroll: true });
}

window.addEventListener("hashchange", renderizar);
window.addEventListener("sessao-expirada", () => {
  sessao.usuario = null;
  avisar("Sua sessão expirou. Entre de novo para continuar.", "erro");
  const [caminho] = (location.hash.slice(1) || "/").split("?");
  navegar(caminho === "/" || caminho === "/entrar" ? "/entrar" : `/entrar?volta=${encodeURIComponent(caminho)}`);
});

await carregarUsuario();
renderizar();

// PWA: o service worker guarda só a casca estática do site (nunca a API). Falhar aqui
// não atrapalha nada: o site continua funcionando direto pela rede.
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}
