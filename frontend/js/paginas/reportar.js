import { api } from "../api.js";
import { desenhar, h } from "../html.js";
import { criarSeletorDePonto } from "../mapa.js";
import {
  FINAIS,
  MAXIMO_FOTOS,
  animarTermometros,
  comCarregamento,
  conferirFotos,
  exibirErros,
  limparErros,
  marcadorStatus,
  numero,
  plural,
  previsualizar,
  termometro,
} from "../ui.js";

function campoFotos() {
  return h`
    <label class="campo"><span>Fotos <span class="dica">(obrigatório: de 1 a ${MAXIMO_FOTOS}, até 5 MB cada; só você e a equipe de gestão veem)</span></span>
      <input type="file" name="arquivos" accept="image/*" capture="environment" multiple required></label>
    <div class="previa" id="previa-fotos" aria-live="polite"></div>`;
}

function bloqueio(titulo, texto, acao) {
  return h`<section class="vazio"><h1>${titulo}</h1><p>${texto}</p>${acao}</section>`;
}

function montarFormulario(form, extras = {}) {
  const dados = new FormData();
  for (const [chave, valor] of new FormData(form)) {
    if (chave === "arquivos") continue;
    if (String(valor).trim() !== "") dados.append(chave, valor);
  }
  for (const arquivo of form.elements.arquivos.files) dados.append("arquivos", arquivo);
  for (const [chave, valor] of Object.entries(extras)) dados.set(chave, valor);
  return dados;
}

/** Reportar um problema que já existe: só descrição e fotos. */
async function juntarSe(principal, ctx, id) {
  const ocorrencia = await api(`/ocorrencias/${id}`);
  if (!ctx.ehAtual()) return;
  const voltar = h`<a class="botao" href="#/ocorrencias/${id}">Ver o problema</a>`;
  if (ocorrencia.eu_reportei) {
    desenhar(principal, bloqueio("Você já reportou este problema", "Cada pessoa conta uma vez em cada problema. Acompanhe o andamento por lá.", voltar));
    return;
  }
  if (FINAIS.includes(ocorrencia.status)) {
    desenhar(principal, bloqueio("Este problema já foi encerrado", "Se ele voltou a acontecer, registre um problema novo.", h`<a class="botao" href="#/reportar">Reportar problema novo</a>`));
    return;
  }

  desenhar(principal, h`
    <a class="voltar" href="#/ocorrencias/${id}">← Voltar ao problema</a>
    <header class="cabecalho-pagina"><div>
      <h1>Reportar também</h1>
      <p>Seu reporte soma ao termômetro deste problema e ajuda a mostrar a pressão do bairro.</p>
    </div></header>
    <section class="caixa resumo-problema">
      <div class="cartao-topo"><strong>${ocorrencia.titulo}</strong>${marcadorStatus(ocorrencia.status)}</div>
      <p class="dica">${ocorrencia.endereco} · ${ocorrencia.bairro} · ${ocorrencia.categoria.nome}</p>
      ${termometro(ocorrencia.termometro)}
    </section>
    <form class="formulario caixa" id="form-reporte" novalidate>
      <label class="campo"><span>O que você viu <span class="dica">(pelo menos 20 caracteres)</span></span>
        <textarea name="descricao" maxlength="4000" required placeholder="Ex.: Passo aqui todo dia; o buraco cresceu e já tem água parada."></textarea></label>
      ${campoFotos()}
      <p class="erro-geral" hidden></p>
      <div class="acoes"><button class="botao" type="submit">Enviar reporte</button><a href="#/ocorrencias/${id}">Cancelar</a></div>
    </form>
  `);
  animarTermometros(principal);

  const form = principal.querySelector("#form-reporte");
  previsualizar(form.elements.arquivos, principal.querySelector("#previa-fotos"));
  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limparErros(form);
    const problema = conferirFotos(Array.from(form.elements.arquivos.files));
    if (problema) return exibirErros(form, { detalhes: [{ campo: "arquivos", mensagem: problema }] });
    await comCarregamento(form.querySelector('button[type="submit"]'), "Enviando…", async () => {
      try {
        await api(`/ocorrencias/${id}/reportes`, { metodo: "POST", formulario: montarFormulario(form) });
        ctx.avisar("Reporte enviado. Obrigado por somar!");
        ctx.navegar(`/ocorrencias/${id}`);
      } catch (erro) {
        exibirErros(form, erro);
      }
    });
  });
}

function candidatos(lista) {
  const [primeiro] = lista;
  return h`
    <div class="candidatos" role="region" aria-labelledby="titulo-candidatos">
      <h2 id="titulo-candidatos">Já existem ${plural(primeiro.total_reportes, "reporte", "reportes")} deste problema aqui. É este?</h2>
      <ul class="cartoes">
        ${lista.map((c) => h`
          <li class="cartao cartao-candidato">
            <div class="cartao-topo"><strong>${c.titulo}</strong>${marcadorStatus(c.status)}</div>
            <p class="dica">${c.endereco} · a ${numero(c.distancia_metros)} m do ponto marcado</p>
            ${termometro(c.termometro, { compacto: true })}
            <div class="acoes">
              ${c.eu_reportei
                ? h`<span class="etiqueta">Você já reportou</span><a href="#/ocorrencias/${c.id}">Ver</a>`
                : h`<a class="botao botao-pequeno" href="#/ocorrencias/${c.id}/reportar">Reportar também</a>`}
            </div>
          </li>`)}
      </ul>
      <button type="button" class="botao botao-contorno" id="outro-problema">É outro problema</button>
    </div>`;
}

/** Problema novo: ponto no mapa e categoria primeiro, para achar duplicados antes de escrever. */
async function problemaNovo(principal, ctx) {
  const categorias = await api("/categorias");
  if (!ctx.ehAtual()) return;
  const usuario = ctx.sessao.usuario;

  desenhar(principal, h`
    <a class="voltar" href="#/">← Todos os problemas</a>
    <header class="cabecalho-pagina"><div>
      <h1>Reportar problema</h1>
      <p>Marque o local e escolha o tipo. Se alguém já reportou o mesmo problema, você soma ao reporte dessa pessoa.</p>
    </div></header>

    <form class="formulario caixa" id="form-problema" novalidate>
      <fieldset class="grupo"><legend>1. Onde e o quê</legend>
        <label class="campo"><span>Categoria</span>
          <select name="categoria_id" required>
            <option value="">Escolha uma categoria</option>
            ${categorias.map((c) => h`<option value="${c.id}">${c.nome}</option>`)}
          </select></label>
        <div class="campo">
          <span class="rotulo">Local do problema <span class="dica">(toque no mapa para marcar o ponto)</span></span>
          <div class="mapa" id="mapa"></div>
          <div class="acoes">
            <button type="button" class="botao botao-contorno botao-pequeno" id="minha-localizacao">Usar minha localização</button>
            <span class="dica" id="coordenadas">Nenhum ponto marcado.</span>
          </div>
          <input type="hidden" name="latitude"><input type="hidden" name="longitude">
        </div>
      </fieldset>

      <div id="area-candidatos" aria-live="polite"></div>

      <fieldset class="grupo" id="detalhes" hidden><legend>2. Conte o que está acontecendo</legend>
        <label class="campo"><span>Título <span class="dica">(de 5 a 120 caracteres)</span></span>
          <input type="text" name="titulo" maxlength="120" required placeholder="Ex.: Buraco grande na pista"></label>
        <label class="campo"><span>Descrição <span class="dica">(pelo menos 20 caracteres)</span></span>
          <textarea name="descricao" maxlength="4000" required placeholder="Ex.: Buraco de uns 50 cm na faixa da direita, em frente ao número 120. Já causou acidente com moto."></textarea></label>
        <div class="linha-dupla">
          <label class="campo"><span>Endereço do problema</span>
            <input type="text" name="endereco" maxlength="255" required placeholder="Rua, número ou ponto de referência"></label>
          <label class="campo"><span>Bairro</span>
            <input type="text" name="bairro" maxlength="80" required value="${usuario.endereco?.bairro || ""}"></label>
        </div>
        ${campoFotos()}
        <p class="erro-geral" hidden></p>
        <div class="acoes"><button class="botao" type="submit">Enviar reporte</button><a href="#/">Cancelar</a></div>
      </fieldset>
    </form>
  `);

  const form = principal.querySelector("#form-problema");
  const campos = form.elements;
  const area = principal.querySelector("#area-candidatos");
  const detalhes = principal.querySelector("#detalhes");
  const coordenadas = principal.querySelector("#coordenadas");
  let forcarNova = false;
  let consulta = 0;

  const mostrarDetalhes = (forcar) => {
    forcarNova = forcar;
    detalhes.hidden = false;
    campos.titulo.focus();
  };

  const mostrarCandidatos = (lista) => {
    desenhar(area, candidatos(lista));
    animarTermometros(area);
    detalhes.hidden = true;
    area.querySelector("#outro-problema").addEventListener("click", () => {
      desenhar(area, h`<p class="dica caixa-aviso">Ok, vamos registrar como um problema novo.</p>`);
      mostrarDetalhes(true);
    });
    area.querySelector("h2").focus?.();
  };

  const procurarProximos = async () => {
    const categoria = campos.categoria_id.value;
    if (!categoria || !campos.latitude.value) return;
    const numeroConsulta = ++consulta;
    desenhar(area, h`<p class="carregando">Procurando reportes parecidos por perto…</p>`);
    try {
      const lista = await api("/ocorrencias/proximas", {
        params: { latitude: campos.latitude.value, longitude: campos.longitude.value, categoria_id: categoria },
      });
      if (numeroConsulta !== consulta || !ctx.ehAtual()) return;
      if (lista.length) {
        mostrarCandidatos(lista);
      } else {
        desenhar(area, h`<p class="dica caixa-aviso">Ninguém reportou isto aqui ainda. Você será a primeira pessoa.</p>`);
        mostrarDetalhes(false);
      }
    } catch (erro) {
      desenhar(area, "");
      ctx.avisar(erro.message, "erro");
    }
  };

  const seletor = criarSeletorDePonto(principal.querySelector("#mapa"), { latitude: null, longitude: null }, (lat, lng) => {
    campos.latitude.value = lat ?? "";
    campos.longitude.value = lng ?? "";
    coordenadas.textContent = lat === null ? "Nenhum ponto marcado." : `Ponto marcado: ${lat}, ${lng}`;
    procurarProximos();
  });
  campos.categoria_id.addEventListener("change", procurarProximos);

  principal.querySelector("#minha-localizacao").addEventListener("click", () => {
    if (!navigator.geolocation) return ctx.avisar("Este navegador não informa a localização.", "erro");
    navigator.geolocation.getCurrentPosition(
      (posicao) => seletor.definir(posicao.coords.latitude, posicao.coords.longitude, true),
      () => ctx.avisar("Não foi possível obter sua localização. Marque o ponto tocando no mapa.", "erro"),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  });

  previsualizar(campos.arquivos, principal.querySelector("#previa-fotos"));

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limparErros(form);
    if (!campos.latitude.value || !campos.categoria_id.value) {
      return ctx.avisar("Escolha a categoria e marque o local no mapa.", "erro");
    }
    const problema = conferirFotos(Array.from(campos.arquivos.files));
    if (problema) return exibirErros(form, { detalhes: [{ campo: "arquivos", mensagem: problema }] });

    await comCarregamento(form.querySelector('button[type="submit"]'), "Enviando…", async () => {
      try {
        const criada = await api("/ocorrencias", {
          metodo: "POST",
          formulario: montarFormulario(form, { forcar_nova: forcarNova ? "true" : "false" }),
        });
        ctx.avisar("Problema registrado. Acompanhe o andamento por aqui.");
        ctx.navegar(`/ocorrencias/${criada.id}`);
      } catch (erro) {
        if (erro.codigo === "PROBLEMA_PROXIMO_EXISTENTE") {
          // Alguém reportou no mesmo lugar enquanto você escrevia.
          mostrarCandidatos(erro.dados.candidatos || []);
          area.scrollIntoView({ behavior: "smooth", block: "start" });
        } else if (erro.codigo === "REPORTE_DUPLICADO") {
          ctx.avisar(erro.message, "erro");
          if (erro.dados.ocorrencia_id) ctx.navegar(`/ocorrencias/${erro.dados.ocorrencia_id}`);
        } else {
          exibirErros(form, erro);
        }
      }
    });
  });
}

export async function render(principal, ctx) {
  const usuario = ctx.sessao.usuario;
  const id = /^\d+$/.test(ctx.params[0] || "") ? ctx.params[0] : null;
  const aqui = id ? `/ocorrencias/${id}/reportar` : "/reportar";

  if (usuario.papel === "GESTOR") {
    desenhar(principal, bloqueio("Gestores não reportam problemas", "A equipe de gestão atende os reportes dos cidadãos.", h`<a class="botao" href="#/">Ver problemas</a>`));
    return;
  }
  if (!usuario.telefone_verificado) {
    desenhar(principal, bloqueio("Confirme seu celular primeiro", "Para cada problema contar uma pessoa só, só reporta quem confirmou o celular. Leva um minuto.",
      h`<a class="botao" href="#/verificar?volta=${encodeURIComponent(aqui)}">Confirmar celular</a>`));
    return;
  }
  await (id ? juntarSe(principal, ctx, id) : problemaNovo(principal, ctx));
}
