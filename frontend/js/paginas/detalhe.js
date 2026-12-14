import { api } from "../api.js";
import { desenhar, h } from "../html.js";
import { criarMapa, marcarOcorrencias } from "../mapa.js";
import {
  FINAIS,
  PROXIMOS_STATUS,
  STATUS,
  animarTermometros,
  carregarFotosPrivadas,
  comCarregamento,
  confirmarEmDoisCliques,
  data,
  dataHora,
  diasEmAberto,
  exibirErros,
  gradeFotos,
  limparErros,
  marcadorStatus,
  plural,
  protocolo,
  termometro,
} from "../ui.js";

const PERCURSO = ["ABERTA", "EM_ANALISE", "EM_ATENDIMENTO", "RESOLVIDA"];

/** Andamento como linha de ônibus: as paradas já percorridas ficam preenchidas. */
function trilha(ocorrencia, historico) {
  const chegada = Object.fromEntries(historico.map((r) => [r.status_novo, r.criado_em]));
  const rejeitada = ocorrencia.status === "REJEITADA";
  const ultimaAntesDeRejeitar = rejeitada ? historico.at(-1)?.status_anterior : null;
  const atual = PERCURSO.indexOf(rejeitada ? ultimaAntesDeRejeitar : ocorrencia.status);
  const paradas = rejeitada ? PERCURSO.slice(0, atual + 1) : PERCURSO;

  const parada = (status, classe) => h`
    <li class="parada ${classe}" ${classe === "atual" || classe === "rejeitada" ? h`aria-current="step"` : ""}>
      <span class="parada-ponto" aria-hidden="true"></span>
      <span class="parada-nome">${STATUS[status]}</span>
      <span class="parada-data">${chegada[status] ? data(chegada[status]) : "—"}</span>
    </li>`;

  return h`
    <ol class="trilha" aria-label="Andamento do problema">
      ${paradas.map((s, i) => parada(s, i < atual || rejeitada ? "feita" : i === atual ? "atual" : "futura"))}
      ${rejeitada ? parada("REJEITADA", "rejeitada") : ""}
    </ol>`;
}

function itemHistorico(r) {
  return h`
    <li>
      <span>${r.status_anterior ? h`${marcadorStatus(r.status_anterior)} → ` : "Registrado como "}${marcadorStatus(r.status_novo)}</span>
      <span class="quando">${dataHora(r.criado_em)} · ${r.responsavel}</span>
      ${r.comentario ? h`<blockquote>${r.comentario}</blockquote>` : ""}
    </li>`;
}

/** Ação principal da página: o que cada tipo de visitante pode fazer neste problema. */
function participacao(ocorrencia, usuario) {
  if (usuario?.papel === "GESTOR") return "";
  const aqui = `/ocorrencias/${ocorrencia.id}`;
  if (FINAIS.includes(ocorrencia.status)) {
    return h`<p class="dica">Este problema foi encerrado e não recebe novos reportes. Se ele voltou, <a href="#/reportar">reporte de novo</a>.</p>`;
  }
  if (!usuario) {
    return h`
      <div class="chamada-participar">
        <p><strong>Você também viu este problema?</strong> Entre para somar o seu reporte e aumentar a pressão.</p>
        <div class="acoes">
          <a class="botao" href="#/entrar?volta=${encodeURIComponent(`${aqui}/reportar`)}">Entrar para reportar também</a>
          <a href="#/cadastrar?volta=${encodeURIComponent(`${aqui}/reportar`)}">Criar conta</a>
        </div>
      </div>`;
  }
  if (ocorrencia.eu_reportei) {
    return h`<p class="caixa-aviso"><span class="etiqueta etiqueta-verde">Você já reportou</span> Seus reportes e fotos estão em <a href="#/meus-reportes">Meus reportes</a>.</p>`;
  }
  return h`
    <div class="acoes">
      <a class="botao" href="#${aqui}/reportar">Também vi este problema</a>
      <span class="dica">Leva um minuto: descrição e fotos.</span>
    </div>`;
}

const REPORTES_POR_VEZ = 10;
const FOTOS_POR_REPORTE = 3;

/** Só as primeiras fotos de cada reporte são desenhadas (e baixadas); o resto vem sob demanda. */
function reporteGestor(r, indice) {
  const excedente = r.fotos.length - FOTOS_POR_REPORTE;
  return h`
    <li class="reporte" data-indice="${indice}">
      <div class="cartao-topo"><strong>${r.autor}</strong><span class="dica">${r.bairro_morador || "Bairro não informado"} · ${dataHora(r.criado_em)}</span></div>
      <p class="descricao">${r.descricao}</p>
      <div data-fotos>${gradeFotos(r.fotos.slice(0, FOTOS_POR_REPORTE), { rotulo: `Foto do reporte de ${r.autor}` })}</div>
      ${excedente > 0 ? h`<button type="button" class="botao botao-contorno botao-pequeno" data-mais-fotos>+${excedente} ${excedente === 1 ? "foto" : "fotos"}</button>` : ""}
    </li>`;
}

/** Lista de reportes do gestor: 10 por vez, para a página não ter dezenas de milhares de pixels. */
function iniciarReportes(raiz, reportes) {
  const lista = raiz.querySelector("#lista-reportes");
  const botao = raiz.querySelector("#mais-reportes");
  if (!lista) return;
  let mostrados = 0;
  const mostrarMais = () => {
    const lote = reportes.slice(mostrados, mostrados + REPORTES_POR_VEZ);
    lista.insertAdjacentHTML("beforeend", String(h`${lote.map((r, i) => reporteGestor(r, mostrados + i))}`));
    const novos = Array.from(lista.children).slice(mostrados);
    mostrados += lote.length;
    novos.forEach((item) => {
      carregarFotosPrivadas(item);
      item.querySelector("[data-mais-fotos]")?.addEventListener("click", (evento) => {
        const r = reportes[Number(item.dataset.indice)];
        const extras = item.querySelector("[data-fotos]");
        extras.insertAdjacentHTML("beforeend", String(gradeFotos(r.fotos.slice(FOTOS_POR_REPORTE), { rotulo: `Mais uma foto do reporte de ${r.autor}` })));
        const primeiraNova = extras.querySelectorAll("img, a")[FOTOS_POR_REPORTE];
        carregarFotosPrivadas(extras);
        evento.currentTarget.remove();
        if (primeiraNova) {
          if (!primeiraNova.matches("a, button")) primeiraNova.setAttribute("tabindex", "-1");
          primeiraNova.focus();
        } else extras.focus?.();
      });
    });
    const restantes = reportes.length - mostrados;
    botao.hidden = restantes <= 0;
    botao.textContent = `Mostrar mais ${Math.min(REPORTES_POR_VEZ, restantes)} (faltam ${restantes})`;
  };
  botao.addEventListener("click", mostrarMais);
  mostrarMais();
}

export async function render(principal, ctx) {
  const id = ctx.params[0];
  const usuario = ctx.sessao.usuario;
  const ehGestor = usuario?.papel === "GESTOR";
  const [ocorrencia, historico, reportes] = await Promise.all([
    api(`/ocorrencias/${id}`),
    api(`/ocorrencias/${id}/historico`),
    ehGestor ? api(`/ocorrencias/${id}/reportes`) : null,
  ]);
  if (!ctx.ehAtual()) return;

  const proximos = PROXIMOS_STATUS[ocorrencia.status];

  desenhar(principal, h`
    <a class="voltar" href="#/">← Todos os problemas</a>

    <section class="placa" aria-labelledby="titulo-ocorrencia">
      <div class="placa-interna">
        <span class="placa-sobre">${ocorrencia.bairro} · ${ocorrencia.categoria.nome}</span>
        <h1 class="placa-titulo" id="titulo-ocorrencia">${ocorrencia.titulo}</h1>
        <div class="placa-rodape">
          <span class="protocolo">Protocolo ${protocolo(ocorrencia.id)}</span>
          ${marcadorStatus(ocorrencia.status)}
        </div>
      </div>
    </section>

    ${trilha(ocorrencia, historico)}

    <div class="detalhe-grade">
      <div>
        <section class="caixa">
          <h2>Pressão popular</h2>
          ${termometro(ocorrencia.termometro)}
          <p class="dias">${diasEmAberto(ocorrencia)}</p>
          ${participacao(ocorrencia, usuario)}
        </section>

        <section class="caixa">
          <h2>O problema</h2>
          <p class="descricao">${ocorrencia.descricao}</p>
          <dl class="dados">
            <dt>Endereço</dt><dd>${ocorrencia.endereco}</dd>
            <dt>Bairro</dt><dd>${ocorrencia.bairro}</dd>
            <dt>Reportado desde</dt><dd>${dataHora(ocorrencia.criado_em)}</dd>
            ${ocorrencia.resolvido_em ? h`<dt>Resolvido em</dt><dd>${dataHora(ocorrencia.resolvido_em)}</dd>` : ""}
          </dl>
          ${ehGestor ? h`
            <div class="acoes acoes-apos-dados">
              <a class="botao botao-contorno" href="#/ocorrencias/${ocorrencia.id}/editar">Editar problema</a>
              <button type="button" class="botao botao-perigo" id="excluir">Excluir problema</button>
            </div>` : ""}
        </section>

        ${ehGestor ? h`
          <section class="caixa">
            <h2>Reportes (${reportes.length})</h2>
            <p class="dica">Visível só para a equipe de gestão. Nome abreviado e bairro de quem reportou.</p>
            ${reportes.length ? h`
              <ol class="reportes" id="lista-reportes"></ol>
              <button type="button" class="botao botao-contorno" id="mais-reportes">Mostrar mais</button>`
            : h`<p class="dica">Nenhum reporte registrado.</p>`}
          </section>` : ""}
      </div>

      <div>
        ${ehGestor ? h`
          <section class="caixa">
            <h2>Atualizar andamento</h2>
            ${proximos.length ? h`
              <form class="formulario" id="form-status">
                <fieldset class="opcoes-status"><legend>Próxima etapa</legend>
                  ${proximos.map((s, i) => h`
                    <label class="opcao"><input type="radio" name="status" value="${s}" ${i === 0 ? h`checked` : ""}> ${marcadorStatus(s)}</label>`)}
                </fieldset>
                <label class="campo"><span>Comentário público <span class="dica">(obrigatório para rejeitar)</span></span>
                  <textarea name="comentario" maxlength="500" placeholder="Ex.: Equipe agendada para quinta-feira."></textarea></label>
                <p class="erro-geral" hidden></p>
                <button class="botao" type="submit">Salvar andamento</button>
              </form>`
            : h`<p>Este problema está encerrado como <strong>${STATUS[ocorrencia.status].toLowerCase()}</strong>.</p>`}
          </section>` : ""}

        <section class="caixa">
          <h2>Histórico</h2>
          <ol class="historico">${historico.map(itemHistorico)}</ol>
        </section>

        <section class="caixa"><h2>Localização</h2><div class="mapa" id="mapa"></div></section>
      </div>
    </div>
  `);

  animarTermometros(principal);
  if (reportes?.length) iniciarReportes(principal, reportes);
  marcarOcorrencias(criarMapa(principal.querySelector("#mapa")), [ocorrencia]);

  const recarregar = () => ctx.navegar(`/ocorrencias/${ocorrencia.id}`);

  const botaoExcluir = principal.querySelector("#excluir");
  if (botaoExcluir) {
    confirmarEmDoisCliques(botaoExcluir, `Excluir com ${plural(ocorrencia.total_reportes, "reporte", "reportes")}?`, async () => {
      try {
        await api(`/ocorrencias/${ocorrencia.id}`, { metodo: "DELETE" });
        ctx.avisar("Problema excluído.");
        ctx.navegar("/");
      } catch (erro) {
        ctx.avisar(erro.message, "erro");
      }
    });
  }

  const formStatus = principal.querySelector("#form-status");
  formStatus?.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limparErros(formStatus);
    const status = formStatus.elements.status.value;
    const comentario = formStatus.elements.comentario.value.trim() || null;
    await comCarregamento(formStatus.querySelector("button"), "Salvando…", async () => {
      try {
        await api(`/ocorrencias/${ocorrencia.id}/status`, { metodo: "PATCH", corpo: { status, comentario } });
        ctx.avisar(`Andamento salvo: ${STATUS[status].toLowerCase()}.`);
        recarregar();
      } catch (erro) {
        exibirErros(formStatus, erro);
      }
    });
  });
}
