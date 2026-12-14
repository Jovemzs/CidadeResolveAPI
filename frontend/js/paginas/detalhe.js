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

function participacao(ocorrencia, usuario) {
  if (usuario?.papel === "GESTOR") return "";
  if (ocorrencia.eu_reportei) {
    return h`<p class="caixa-aviso"><strong>Você já reportou este problema.</strong> Seus reportes e fotos estão em <a href="#/meus-reportes">Meus reportes</a>.</p>`;
  }
  if (FINAIS.includes(ocorrencia.status)) {
    return h`<p class="dica">Este problema foi encerrado e não recebe novos reportes. Se ele voltou, <a href="#/reportar">reporte de novo</a>.</p>`;
  }
  return h`<p><a class="botao" href="#/ocorrencias/${ocorrencia.id}/reportar">Também vi este problema</a></p>`;
}

function reporteGestor(r) {
  return h`
    <li class="reporte">
      <div class="cartao-topo"><strong>${r.autor}</strong><span class="dica">${r.bairro_morador || "Bairro não informado"} · ${dataHora(r.criado_em)}</span></div>
      <p class="descricao">${r.descricao}</p>
      ${gradeFotos(r.fotos, { rotulo: `Foto do reporte de ${r.autor}` })}
    </li>`;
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
            <div class="acoes" style="margin-top:20px">
              <a class="botao botao-contorno" href="#/ocorrencias/${ocorrencia.id}/editar">Editar problema</a>
              <button type="button" class="botao botao-perigo" id="excluir">Excluir problema</button>
            </div>` : ""}
        </section>

        ${ehGestor ? h`
          <section class="caixa">
            <h2>Reportes (${reportes.length})</h2>
            <p class="dica">Visível só para a equipe de gestão. Nome abreviado e bairro de quem reportou.</p>
            <ol class="reportes">${reportes.map(reporteGestor)}</ol>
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
  carregarFotosPrivadas(principal);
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
