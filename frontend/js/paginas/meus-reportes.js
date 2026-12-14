import { api } from "../api.js";
import { desenhar, h } from "../html.js";
import {
  MAXIMO_FOTOS,
  TAMANHO_MAXIMO_FOTO,
  carregarFotosPrivadas,
  comCarregamento,
  confirmarEmDoisCliques,
  dataHora,
  exibirErros,
  gradeFotos,
  limparErros,
  marcadorStatus,
  plural,
} from "../ui.js";

function reporte(r) {
  const cabeMais = r.fotos.length < MAXIMO_FOTOS;
  const podeRemover = r.pode_editar && r.fotos.length > 1;
  return h`
    <li class="caixa reporte" data-reporte="${r.id}">
      <div class="cartao-topo">
        <a class="cartao-titulo" href="#/ocorrencias/${r.ocorrencia.id}">${r.ocorrencia.titulo}</a>
        ${marcadorStatus(r.ocorrencia.status)}
      </div>
      <p class="dica">${r.ocorrencia.bairro} · reportado em ${dataHora(r.criado_em)}</p>

      ${r.pode_editar ? h`
        <form class="formulario" data-form="descricao" novalidate>
          <label class="campo"><span>Seu relato</span>
            <textarea name="descricao" maxlength="4000" required>${r.descricao}</textarea></label>
          <p class="erro-geral" hidden></p>
          <div class="acoes">
            <button class="botao botao-pequeno" type="submit">Salvar relato</button>
            <button class="botao botao-perigo botao-pequeno" type="button" data-acao="excluir">Excluir reporte</button>
          </div>
        </form>`
      : h`<p class="descricao">${r.descricao}</p>
          <p class="dica">${motivoTravado(r.ocorrencia.status)}</p>`}

      <h3>Fotos</h3>
      ${gradeFotos(r.fotos, { remover: podeRemover, rotulo: "Sua foto" })}
      ${r.pode_editar && cabeMais ? h`
        <form class="envio-foto" data-form="foto">
          <label class="campo"><span>Adicionar foto <span class="dica">(${MAXIMO_FOTOS - r.fotos.length} restante(s), até 5 MB)</span></span>
            <input type="file" name="arquivo" accept="image/*" capture="environment" required></label>
          <button class="botao botao-pequeno" type="submit">Enviar foto</button>
        </form>` : ""}
    </li>`;
}

export async function render(principal, ctx) {
  const reportes = await api("/auth/eu/reportes");
  if (!ctx.ehAtual()) return;
  const recarregar = () => ctx.navegar("/meus-reportes");

  desenhar(principal, h`
    <header class="cabecalho-pagina">
      <div>
        <h1>Meus reportes</h1>
        <p>${reportes.length ? `${plural(reportes.length, "reporte", "reportes")}, com as suas fotos.` : "Os problemas que você reportar aparecem aqui."} Você pode editar enquanto o problema estiver aberto.</p>
      </div>
      <a class="botao" href="#/reportar">Reportar problema</a>
    </header>
    ${reportes.length
      ? h`<ol class="lista-reportes">${reportes.map(reporte)}</ol>`
      : h`<div class="caixa vazio"><h2>Você ainda não reportou nenhum problema</h2>
          <p>Viu algum problema no bairro? Reporte e acompanhe por aqui.</p>
          <a class="botao" href="#/reportar">Reportar problema</a></div>`}
  `);
  carregarFotosPrivadas(principal);

  principal.querySelectorAll("[data-reporte]").forEach((item) => {
    const id = item.dataset.reporte;

    const formDescricao = item.querySelector('[data-form="descricao"]');
    formDescricao?.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      limparErros(formDescricao);
      await comCarregamento(formDescricao.querySelector('button[type="submit"]'), "Salvando…", async () => {
        try {
          await api(`/reportes/${id}`, { metodo: "PUT", corpo: { descricao: formDescricao.elements.descricao.value } });
          ctx.avisar("Relato salvo.");
        } catch (erro) {
          exibirErros(formDescricao, erro);
        }
      });
    });

    const excluir = item.querySelector('[data-acao="excluir"]');
    if (excluir) {
      confirmarEmDoisCliques(excluir, "Clique de novo para excluir", async () => {
        try {
          await api(`/reportes/${id}`, { metodo: "DELETE" });
          ctx.avisar("Reporte excluído.");
          recarregar();
        } catch (erro) {
          ctx.avisar(erro.message, "erro");
        }
      });
    }

    item.querySelectorAll("[data-excluir-foto]").forEach((botao) => {
      confirmarEmDoisCliques(botao, "Confirmar", async () => {
        try {
          await api(`/fotos/${botao.dataset.excluirFoto}`, { metodo: "DELETE" });
          ctx.avisar("Foto removida.");
          recarregar();
        } catch (erro) {
          ctx.avisar(erro.message, "erro");
        }
      });
    });

    const formFoto = item.querySelector('[data-form="foto"]');
    formFoto?.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      const arquivo = formFoto.elements.arquivo.files[0];
      if (!arquivo) return;
      if (arquivo.size > TAMANHO_MAXIMO_FOTO) return ctx.avisar("A foto passa de 5 MB. Escolha uma imagem menor.", "erro");
      await comCarregamento(formFoto.querySelector("button"), "Enviando…", async () => {
        try {
          await api(`/reportes/${id}/fotos`, { metodo: "POST", arquivo });
          ctx.avisar("Foto enviada.");
          recarregar();
        } catch (erro) {
          ctx.avisar(erro.message, "erro");
        }
      });
    });
  });
}

/** Por que o reporte não pode mais ser editado, no estado em que o problema está. */
function motivoTravado(status) {
  if (status === "RESOLVIDA") return "O problema foi resolvido: o reporte fica guardado como estava.";
  if (status === "REJEITADA") return "O problema foi encerrado pela equipe: o reporte fica guardado como estava.";
  return "A equipe já está cuidando deste problema: o reporte não pode mais ser alterado.";
}
