import { api } from "../api.js";
import { desenhar, h } from "../html.js";
import { criarMapa, marcarOcorrencias } from "../mapa.js";
import { NIVEIS, ORDENS, STATUS, animarTermometros, data, diasEmAberto, marcadorStatus, plural, protocolo, termometro } from "../ui.js";

const POR_PAGINA = 10;

function cartao(o) {
  return h`
    <a class="cartao" href="#/ocorrencias/${o.id}">
      <div class="cartao-topo"><span class="protocolo">${protocolo(o.id)}</span>${marcadorStatus(o.status)}</div>
      <h2 class="cartao-titulo">${o.titulo}</h2>
      <p class="cartao-local">${o.endereco} · <strong>${o.bairro}</strong></p>
      ${termometro(o.termometro, { compacto: true })}
      <p class="cartao-meta">${o.categoria.nome} · desde ${data(o.criado_em)} · ${diasEmAberto(o)}${o.eu_reportei ? h` · <span class="etiqueta">Você reportou</span>` : ""}</p>
    </a>`;
}

export async function render(principal, ctx) {
  const { consulta, sessao } = ctx;
  const filtros = {
    bairro: consulta.get("bairro") || "",
    categoria_id: consulta.get("categoria_id") || "",
    status: consulta.get("status") || "",
    nivel_termometro: consulta.get("nivel_termometro") || "",
  };
  const ordem = ORDENS[consulta.get("ordem")] ? consulta.get("ordem") : "recentes";
  const pagina = Math.max(1, Number(consulta.get("pagina")) || 1);
  const temFiltro = Object.values(filtros).some(Boolean);

  const [categorias, resultado] = await Promise.all([
    api("/categorias", { params: { incluir_inativas: true } }),
    api("/ocorrencias", { params: { ...filtros, ordem, pagina, tamanho: POR_PAGINA } }),
  ]);
  if (!ctx.ehAtual()) return;

  const totalPaginas = Math.max(1, Math.ceil(resultado.total / POR_PAGINA));
  const endereco = (novaPagina) => {
    const p = new URLSearchParams({ ...Object.fromEntries(Object.entries(filtros).filter(([, v]) => v)), ordem, pagina: novaPagina });
    return `#/?${p}`;
  };

  const vazio = temFiltro
    ? h`<div class="caixa vazio"><h2>Nada encontrado com esses filtros</h2>
        <p>Tente outro bairro, outra situação ou outro nível.</p><a class="botao botao-contorno" href="#/">Limpar filtros</a></div>`
    : h`<div class="caixa vazio"><h2>Nenhum problema reportado ainda</h2>
        <p>Seja a primeira pessoa a reportar um problema da cidade.</p><a class="botao" href="#/reportar">Reportar problema</a></div>`;

  desenhar(principal, h`
    ${!sessao.usuario ? h`
      <section class="chamada">
        <div><strong>Viu um buraco, um poste apagado ou lixo na calçada?</strong>
        <p>Reporte com foto e localização. Se outras pessoas já reportaram, seu reporte soma ao delas e o termômetro sobe.</p></div>
        <a class="botao" href="#/cadastrar">Criar conta grátis</a>
      </section>` : ""}

    <header class="cabecalho-pagina">
      <div>
        <h1>Problemas na cidade</h1>
        <p>${plural(resultado.total, "problema", "problemas")}${temFiltro ? " com os filtros escolhidos" : ""}, ordenados por: ${ORDENS[ordem].toLowerCase()}.</p>
      </div>
    </header>

    <form class="filtros" id="filtros" role="search">
      <label class="campo"><span>Bairro</span>
        <input type="search" name="bairro" value="${filtros.bairro}" placeholder="Ex.: Centro"></label>
      <label class="campo"><span>Categoria</span>
        <select name="categoria_id"><option value="">Todas</option>
          ${categorias.map((c) => h`<option value="${c.id}" ${String(c.id) === filtros.categoria_id ? h`selected` : ""}>${c.nome}</option>`)}
        </select></label>
      <label class="campo"><span>Situação</span>
        <select name="status"><option value="">Todas</option>
          ${Object.entries(STATUS).map(([valor, rotulo]) => h`<option value="${valor}" ${valor === filtros.status ? h`selected` : ""}>${rotulo}</option>`)}
        </select></label>
      <label class="campo"><span>Pressão</span>
        <select name="nivel_termometro"><option value="">Todas</option>
          ${Object.entries(NIVEIS).map(([valor, rotulo]) => h`<option value="${valor}" ${valor === filtros.nivel_termometro ? h`selected` : ""}>${rotulo}</option>`)}
        </select></label>
      <label class="campo"><span>Ordenar por</span>
        <select name="ordem">
          ${Object.entries(ORDENS).map(([valor, rotulo]) => h`<option value="${valor}" ${valor === ordem ? h`selected` : ""}>${rotulo}</option>`)}
        </select></label>
      <button class="botao" type="submit">Filtrar</button>
    </form>

    <div class="lista-com-mapa">
      <div>
        ${resultado.itens.length ? h`<div class="cartoes">${resultado.itens.map(cartao)}</div>` : vazio}
        ${totalPaginas > 1 ? h`
          <nav class="paginacao" aria-label="Páginas">
            ${pagina > 1 ? h`<a class="botao botao-contorno botao-pequeno" href="${endereco(pagina - 1)}">Anteriores</a>` : h`<span></span>`}
            <span>Página ${pagina} de ${totalPaginas}</span>
            ${pagina < totalPaginas ? h`<a class="botao botao-contorno botao-pequeno" href="${endereco(pagina + 1)}">Próximas</a>` : h`<span></span>`}
          </nav>` : ""}
      </div>
      <div>
        <div class="mapa" id="mapa" aria-label="Mapa dos problemas desta página"></div>
        <ul class="legenda" aria-label="Legenda do mapa">
          ${Object.entries(NIVEIS).map(([nivel, rotulo]) => h`<li><span class="pino-legenda pino-${nivel.toLowerCase()}" aria-hidden="true"></span>${rotulo}</li>`)}
        </ul>
      </div>
    </div>
  `);

  animarTermometros(principal);
  marcarOcorrencias(criarMapa(principal.querySelector("#mapa")), resultado.itens);

  const form = principal.querySelector("#filtros");
  const aplicar = () => {
    const p = new URLSearchParams();
    for (const [chave, valor] of new FormData(form)) {
      if (String(valor).trim() && !(chave === "ordem" && valor === "recentes")) p.set(chave, String(valor).trim());
    }
    ctx.navegar(p.size ? `/?${p}` : "/");
  };
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    aplicar();
  });
  form.querySelectorAll("select").forEach((s) => s.addEventListener("change", aplicar));
}
