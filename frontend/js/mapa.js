import { esc } from "./html.js";
import { NIVEIS, marcadorStatus, plural } from "./ui.js";

const CENTRO_BRASIL = [-14.24, -51.93];
// Onde o mapa de marcar o local abre quando ainda não há ponto: a cidade do protótipo,
// num zoom em que já dá para reconhecer bairros. Antes abria no Brasil inteiro (zoom 4)
// e a pessoa precisava aproximar várias vezes antes de conseguir marcar uma rua.
const CENTRO_CIDADE = [-23.5505, -46.6333];
const ZOOM_CIDADE = 12;

function iconePino(nivel) {
  const classe = nivel ? `pino pino-${nivel.toLowerCase()}` : "pino";
  return window.L.divIcon({ className: "", html: `<div class="${classe}"></div>`, iconSize: [18, 18], iconAnchor: [9, 18], popupAnchor: [0, -18] });
}

export function criarMapa(elemento, { centro = CENTRO_BRASIL, zoom = 4 } = {}) {
  if (!window.L) {
    elemento.classList.add("mapa-indisponivel");
    elemento.textContent = "Mapa indisponível: não foi possível carregar o serviço de mapas.";
    return null;
  }
  // Com movimento reduzido, o Leaflet não anima zoom, fade nem marcadores (o CSS global
  // corta as transições; desligar aqui evita o JS esperar uma transição que não acontece).
  const semMovimento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const mapa = window.L.map(elemento, {
    scrollWheelZoom: false,
    zoomAnimation: !semMovimento,
    fadeAnimation: !semMovimento,
    markerZoomAnimation: !semMovimento,
  }).setView(centro, zoom);
  window.L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(mapa);
  // O contêiner acabou de entrar na página; recalcula o tamanho depois da pintura.
  setTimeout(() => mapa.invalidateSize(), 0);
  return mapa;
}

/**
 * Marca as ocorrências e enquadra o mapa nelas (nunca a região inteira). Devolve
 * { marcadores: Map(id -> marcador), enquadrar() } para quem precisar reenquadrar
 * (ex.: o mapa estava recolhido e foi aberto). aoClicar(ocorrencia) roda ao tocar num pino.
 */
export function marcarOcorrencias(mapa, ocorrencias, { aoClicar } = {}) {
  const marcadores = new Map();
  if (!mapa) return { marcadores, enquadrar() {} };
  const pontos = [];
  for (const o of ocorrencias) {
    if (o.latitude === null || o.longitude === null) continue;
    const ponto = [o.latitude, o.longitude];
    pontos.push(ponto);
    const nivel = o.termometro?.nivel;
    const pressao = nivel ? `${NIVEIS[nivel]} · ${plural(o.total_reportes, "reporte", "reportes")}` : "";
    // O título do marcador repete o nível em texto: a cor não é a única informação.
    const marcador = window.L.marker(ponto, { icon: iconePino(nivel), title: `${o.titulo} (${pressao})` })
      .addTo(mapa)
      .bindPopup(
        `<a href="#/ocorrencias/${o.id}">${esc(o.titulo)}</a><br>${esc(o.bairro)}<br>${esc(pressao)}<br>${marcadorStatus(o.status)}`,
      );
    if (aoClicar) marcador.on("click", () => aoClicar(o));
    marcadores.set(o.id, marcador);
  }
  const enquadrar = () => {
    mapa.invalidateSize();
    if (pontos.length === 1) mapa.setView(pontos[0], 15);
    else if (pontos.length > 1) mapa.fitBounds(pontos, { padding: [36, 36], maxZoom: 15 });
  };
  enquadrar();
  return { marcadores, enquadrar };
}

/** Mapa em que um clique escolhe o ponto. Chama aoMudar(lat, lng) ou aoMudar(null, null). */
export function criarSeletorDePonto(elemento, inicial, aoMudar) {
  const temInicial = inicial.latitude !== null && inicial.latitude !== undefined;
  const mapa = criarMapa(elemento, temInicial ? { centro: [inicial.latitude, inicial.longitude], zoom: 16 } : { centro: CENTRO_CIDADE, zoom: ZOOM_CIDADE });
  if (!mapa) return { definir() {}, limpar() {} };

  let marcador = null;
  const definir = (lat, lng, centralizar = false) => {
    const ponto = [Number(lat.toFixed(6)), Number(lng.toFixed(6))];
    if (marcador) marcador.setLatLng(ponto);
    else marcador = window.L.marker(ponto, { icon: iconePino() }).addTo(mapa);
    if (centralizar) mapa.setView(ponto, 16);
    aoMudar(ponto[0], ponto[1]);
  };
  const limpar = () => {
    if (marcador) marcador.remove();
    marcador = null;
    aoMudar(null, null);
  };

  if (temInicial) definir(inicial.latitude, inicial.longitude);
  mapa.on("click", (evento) => definir(evento.latlng.lat, evento.latlng.lng));
  // Teclado: as setas movem o mapa (Leaflet) e Enter ou Espaço marca o centro.
  const container = mapa.getContainer();
  container.setAttribute("aria-label", "Mapa para marcar o local. Use as setas para mover e Enter ou Espaço para marcar o centro do mapa.");
  container.addEventListener("keydown", (evento) => {
    if (evento.target !== container || (evento.key !== "Enter" && evento.key !== " ")) return;
    evento.preventDefault();
    const centro = mapa.getCenter();
    definir(centro.lat, centro.lng);
  });
  elemento.insertAdjacentHTML("afterend", '<p class="dica">Sem mouse? Foque o mapa, mova com as setas e aperte Enter para marcar o centro.</p>');
  return { definir, limpar };
}
