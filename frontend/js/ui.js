import { imagemPrivada } from "./api.js";
import { esc, h } from "./html.js";

export const STATUS = {
  ABERTA: "Aberta",
  EM_ANALISE: "Em análise",
  EM_ATENDIMENTO: "Em atendimento",
  RESOLVIDA: "Resolvida",
  REJEITADA: "Rejeitada",
};

export const FINAIS = ["RESOLVIDA", "REJEITADA"];

// Mesmo fluxo aplicado pela API. O servidor continua sendo quem decide.
export const PROXIMOS_STATUS = {
  ABERTA: ["EM_ANALISE", "REJEITADA"],
  EM_ANALISE: ["EM_ATENDIMENTO", "REJEITADA"],
  EM_ATENDIMENTO: ["RESOLVIDA"],
  RESOLVIDA: [],
  REJEITADA: [],
};

export const NIVEIS = {
  VERDE: "Pressão baixa",
  AMARELO: "Pressão moderada",
  LARANJA: "Pressão alta",
  VERMELHO: "Pressão muito alta",
};

export const ORDENS = {
  recentes: "Mais recentes",
  mais_reportadas: "Mais reportados",
  mais_antigas_abertas: "Abertos há mais tempo",
};

export const TAMANHO_MAXIMO_FOTO = 5 * 1024 * 1024;
export const MAXIMO_FOTOS = 5;

export function marcadorStatus(status) {
  return h`<span class="status status-${status.toLowerCase()}">${STATUS[status] || status}</span>`;
}

export function protocolo(id) {
  return `Nº ${String(id).padStart(4, "0")}`;
}

export const plural = (n, um, varios) => `${numero(n)} ${n === 1 ? um : varios}`;

/**
 * Termômetro de pressão popular. A cor nunca é a única informação: sempre vem com o
 * nome do nível e o número de reportes. A barra cresce até a largura real (transição CSS).
 */
export function termometro(t, { compacto = false } = {}) {
  const nivel = t.nivel.toLowerCase();
  const falta = t.proximo_limite === null ? "Nível máximo de pressão" : `Faltam ${numero(t.proximo_limite - t.total)} para o próximo nível`;
  return h`
    <div class="termometro termometro-${nivel} ${compacto ? "termometro-compacto" : ""}">
      <div class="termometro-rotulo">
        <strong>${plural(t.total, "reporte", "reportes")}</strong>
        <span class="termometro-nivel">${NIVEIS[t.nivel]}</span>
      </div>
      <div class="termometro-trilho" role="meter" aria-valuemin="0" aria-valuemax="100"
           aria-valuenow="${t.percentual_ate_vermelho}" aria-label="Pressão popular: ${NIVEIS[t.nivel]}, ${plural(t.total, "reporte", "reportes")}">
        <span class="termometro-barra" data-largura="${Math.max(t.percentual_ate_vermelho, 2)}"></span>
      </div>
      ${compacto ? "" : h`<span class="dica">${falta}</span>`}
    </div>`;
}

/** Depois de desenhar, anima as barras do termômetro do zero até a largura real. */
export function animarTermometros(raiz) {
  const barras = raiz.querySelectorAll(".termometro-barra[data-largura]");
  requestAnimationFrame(() => {
    barras.forEach((barra) => {
      // translateX (GPU) em vez de width: a ponta arredondada não deforma como no scaleX.
      barra.style.transform = `translateX(${Number(barra.dataset.largura) - 100}%)`;
    });
  });
}

const formatoData = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric" });
const formatoDataHora = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
});

export const data = (iso) => (iso ? formatoData.format(new Date(iso)) : "");
export const dataHora = (iso) => (iso ? formatoDataHora.format(new Date(iso)) : "");

export const numero = (valor, casas = 0) =>
  Number(valor).toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });

export function diasEmAberto(o) {
  const dias = o.dias_em_aberto;
  if (FINAIS.includes(o.status)) {
    const verbo = o.status === "RESOLVIDA" ? "Resolvido" : "Rejeitado";
    return dias === 0 ? `${verbo} no mesmo dia` : `${verbo} em ${plural(dias, "dia", "dias")}`;
  }
  return dias === 0 ? "Aberto hoje" : `Aberto há ${plural(dias, "dia", "dias")}`;
}

/** Tela de erro com saída: o texto do erro em português e um botão para tentar de novo. */
export function estadoErro(titulo, mensagem, { tentarDeNovo = true } = {}) {
  return h`<section class="vazio" role="alert"><h1>${titulo}</h1>
    <p>${mensagem}</p>
    <div class="acoes">
      ${tentarDeNovo ? h`<button type="button" class="botao" data-acao="tentar-de-novo">Tentar de novo</button>` : ""}
      <a class="botao botao-contorno" href="#/">Ver problemas</a>
    </div></section>`;
}

/** Mostra os erros devolvidos pela API junto dos campos do formulário. */
let contadorErros = 0;

export function exibirErros(formulario, erro) {
  limparErros(formulario);
  const semCampo = [];
  for (const detalhe of erro.detalhes || []) {
    const campo = formulario.elements[detalhe.campo];
    if (campo && campo.type !== "hidden" && campo.insertAdjacentHTML) {
      // O erro fica fora do <label> e ligado ao campo por aria-describedby: o leitor de
      // tela lê "CPF, inválido, CPF inválido. Confira…" sem misturar no nome do campo.
      const id = `erro-campo-${++contadorErros}`;
      campo.setAttribute("aria-invalid", "true");
      campo.dataset.descricaoOriginal = campo.getAttribute("aria-describedby") || "";
      campo.setAttribute("aria-describedby", `${id} ${campo.dataset.descricaoOriginal}`.trim());
      const ancora = campo.closest("label") || campo;
      ancora.insertAdjacentHTML("afterend", `<p class="erro-campo" id="${id}">${esc(detalhe.mensagem)}</p>`);
    } else {
      semCampo.push(detalhe.mensagem);
    }
  }
  const geral = formulario.querySelector(".erro-geral");
  if (!geral) return;
  if (erro.detalhes?.length) {
    geral.textContent = semCampo.length ? semCampo.join(" ") : "Corrija os campos destacados.";
  } else {
    geral.textContent = erro.message;
  }
  geral.hidden = false;
  // Anunciado pelo leitor de tela; sem campo inválido, o foco vai para a mensagem (o botão
  // de envio ficou desabilitado durante a requisição e o foco tinha caído no <body>).
  geral.setAttribute("role", "alert");
  geral.setAttribute("tabindex", "-1");
  const invalido = formulario.querySelector('[aria-invalid="true"]');
  (invalido || geral).focus();
}

export function limparErros(formulario) {
  formulario.querySelectorAll(".erro-campo").forEach((e) => e.remove());
  formulario.querySelectorAll('[aria-invalid="true"]').forEach((e) => {
    e.removeAttribute("aria-invalid");
    if ("descricaoOriginal" in e.dataset) {
      if (e.dataset.descricaoOriginal) e.setAttribute("aria-describedby", e.dataset.descricaoOriginal);
      else e.removeAttribute("aria-describedby");
      delete e.dataset.descricaoOriginal;
    }
  });
  const geral = formulario.querySelector(".erro-geral");
  if (geral) geral.hidden = true;
}

/** Desabilita o botão enquanto a ação roda, trocando o texto. */
export async function comCarregamento(botao, texto, acao) {
  const original = botao.textContent;
  botao.disabled = true;
  botao.classList.add("enviando");
  botao.textContent = texto;
  try {
    return await acao();
  } finally {
    botao.disabled = false;
    botao.classList.remove("enviando");
    botao.textContent = original;
  }
}

/** Botão de ação destrutiva em dois cliques: o primeiro pede confirmação. */
export function confirmarEmDoisCliques(botao, textoConfirmar, acao) {
  const original = botao.textContent;
  let armado = false;
  let temporizador;
  botao.addEventListener("click", async () => {
    if (!armado) {
      armado = true;
      botao.textContent = textoConfirmar;
      temporizador = setTimeout(() => {
        armado = false;
        botao.textContent = original;
      }, 4000);
      return;
    }
    clearTimeout(temporizador);
    armado = false;
    botao.textContent = original;
    await acao();
  });
}

/** Grade de fotos privadas: desenha os espaços e carrega cada imagem com o token. */
export function gradeFotos(fotos, { remover = false, rotulo = "Foto" } = {}) {
  return h`<div class="fotos">${fotos.map((f, i) => h`
    <figure class="foto">
      <img data-foto-privada="${f.url}" alt="${rotulo} ${i + 1}">
      ${remover ? h`<button type="button" class="botao botao-perigo botao-pequeno" data-excluir-foto="${f.id}">Remover</button>` : ""}
    </figure>`)}</div>`;
}

export function carregarFotosPrivadas(raiz) {
  // Só as que ainda não foram buscadas: dá para chamar de novo depois de acrescentar fotos.
  raiz.querySelectorAll("img[data-foto-privada]:not([data-carregada])").forEach(async (img) => {
    img.dataset.carregada = "1";
    try {
      const endereco = await imagemPrivada(img.dataset.fotoPrivada);
      img.addEventListener("load", () => URL.revokeObjectURL(endereco), { once: true });
      img.src = endereco;
    } catch {
      img.replaceWith(Object.assign(document.createElement("span"), { className: "dica", textContent: "Foto indisponível" }));
    }
  });
}

/** Confere as fotos escolhidas antes de enviar: quantidade, tamanho e tipo. */
export function conferirFotos(arquivos, { minimo = 1, maximo = MAXIMO_FOTOS } = {}) {
  if (arquivos.length < minimo) return "Envie pelo menos uma foto do problema.";
  if (arquivos.length > maximo) return `Escolha no máximo ${maximo} fotos.`;
  const grande = arquivos.find((f) => f.size > TAMANHO_MAXIMO_FOTO);
  if (grande) return `A foto "${grande.name}" passa de 5 MB. Escolha uma imagem menor.`;
  const outra = arquivos.find((f) => f.type && !f.type.startsWith("image/"));
  if (outra) return `"${outra.name}" não é uma imagem.`;
  return null;
}

/** Pré-visualização local das fotos escolhidas num <input type="file">. */
export function previsualizar(input, destino) {
  input.addEventListener("change", () => {
    destino.querySelectorAll("img").forEach((img) => URL.revokeObjectURL(img.src));
    destino.replaceChildren(
      ...Array.from(input.files).map((arquivo) => {
        const img = document.createElement("img");
        img.src = URL.createObjectURL(arquivo);
        img.alt = `Pré-visualização de ${arquivo.name}`;
        const figura = document.createElement("figure");
        figura.className = "foto";
        figura.append(img);
        return figura;
      }),
    );
  });
}
