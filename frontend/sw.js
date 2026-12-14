// Service worker do CidadeResolve: guarda só a "casca" estática do site (HTML, CSS, JS e
// ícones) para ele abrir rápido e sem rede. NUNCA guarda respostas da API (/api/), que
// têm dados pessoais e fotos privadas, nem o Swagger.
// Ao mudar qualquer arquivo do site, troque a versão: o cache antigo é apagado.

const VERSAO = "cidaderesolve-casca-v2.0.0";
const CASCA = [
  "/",
  "/index.html",
  "/estilo.css",
  "/favicon.svg",
  "/manifest.json",
  "/icones/icone-192.png",
  "/icones/icone-512.png",
  "/js/api.js",
  "/js/app.js",
  "/js/html.js",
  "/js/mapa.js",
  "/js/paginas/cadastrar.js",
  "/js/paginas/categorias.js",
  "/js/paginas/detalhe.js",
  "/js/paginas/entrar.js",
  "/js/paginas/formulario.js",
  "/js/paginas/lista.js",
  "/js/paginas/meus-reportes.js",
  "/js/paginas/painel.js",
  "/js/paginas/reportar.js",
  "/js/paginas/termos.js",
  "/js/paginas/verificar.js",
  "/js/ui.js",
];
const NUNCA_GUARDAR = ["/api/", "/docs", "/redoc", "/openapi.json", "/saude"];

self.addEventListener("install", (evento) => {
  evento.waitUntil(caches.open(VERSAO).then((cache) => cache.addAll(CASCA)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (evento) => {
  evento.waitUntil(
    caches
      .keys()
      .then((nomes) => Promise.all(nomes.filter((nome) => nome !== VERSAO).map((nome) => caches.delete(nome))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (evento) => {
  const pedido = evento.request;
  const url = new URL(pedido.url);
  // Outros sites (mapa, fontes, ViaCEP), métodos que não são GET e a API vão direto à rede.
  if (pedido.method !== "GET" || url.origin !== self.location.origin) return;
  if (NUNCA_GUARDAR.some((prefixo) => url.pathname.startsWith(prefixo))) return;
  if (!CASCA.includes(url.pathname)) return;

  // Rede primeiro (para pegar versões novas); sem rede, a cópia guardada.
  evento.respondWith(
    fetch(pedido)
      .then((resposta) => {
        if (resposta.ok) {
          const copia = resposta.clone();
          caches.open(VERSAO).then((cache) => cache.put(pedido, copia));
        }
        return resposta;
      })
      .catch(() => caches.match(pedido).then((guardada) => guardada || caches.match("/index.html"))),
  );
});
