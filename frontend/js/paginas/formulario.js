import { api } from "../api.js";
import { desenhar, h } from "../html.js";
import { criarSeletorDePonto } from "../mapa.js";
import { comCarregamento, exibirErros, limparErros } from "../ui.js";

/** Edição do problema agregado. Só o gestor chega aqui (a rota exige e a API confere de novo). */
export async function render(principal, ctx) {
  const id = ctx.params[0];
  const [categorias, ocorrencia] = await Promise.all([
    api("/categorias", { params: { incluir_inativas: true } }),
    api(`/ocorrencias/${id}`),
  ]);
  if (!ctx.ehAtual()) return;

  // A categoria atual aparece mesmo se tiver sido desativada; as demais só se estiverem ativas.
  const opcoes = categorias.filter((c) => c.ativa || c.id === ocorrencia.categoria.id);

  desenhar(principal, h`
    <a class="voltar" href="#/ocorrencias/${id}">← Voltar ao problema</a>
    <header class="cabecalho-pagina">
      <div>
        <h1>Editar problema</h1>
        <p>Ajuste título, descrição, categoria ou local. Os reportes dos cidadãos não mudam.</p>
      </div>
    </header>

    <form class="formulario caixa" id="form-ocorrencia" novalidate>
      <label class="campo"><span>Título <span class="dica">(de 5 a 120 caracteres)</span></span>
        <input type="text" name="titulo" maxlength="120" required value="${ocorrencia.titulo}"></label>
      <label class="campo"><span>Categoria</span>
        <select name="categoria_id" required>
          ${opcoes.map((c) => h`<option value="${c.id}" ${c.id === ocorrencia.categoria.id ? h`selected` : ""}>${c.nome}${c.ativa ? "" : " (desativada)"}</option>`)}
        </select></label>
      <label class="campo"><span>Descrição <span class="dica">(pelo menos 10 caracteres)</span></span>
        <textarea name="descricao" required>${ocorrencia.descricao}</textarea></label>
      <div class="linha-dupla">
        <label class="campo"><span>Endereço</span>
          <input type="text" name="endereco" maxlength="255" required value="${ocorrencia.endereco}"></label>
        <label class="campo"><span>Bairro</span>
          <input type="text" name="bairro" maxlength="80" required value="${ocorrencia.bairro}"></label>
      </div>
      <div class="campo">
        <span class="rotulo">Local no mapa <span class="dica">(clique para mover o ponto)</span></span>
        <div class="mapa" id="mapa"></div>
        <span class="dica" id="coordenadas"></span>
        <input type="hidden" name="latitude"><input type="hidden" name="longitude">
      </div>
      <p class="erro-geral" hidden></p>
      <div class="acoes">
        <button class="botao" type="submit">Salvar alterações</button>
        <a href="#/ocorrencias/${id}">Cancelar</a>
      </div>
    </form>
  `);

  const form = principal.querySelector("#form-ocorrencia");
  const coordenadas = principal.querySelector("#coordenadas");
  criarSeletorDePonto(principal.querySelector("#mapa"), ocorrencia, (lat, lng) => {
    form.elements.latitude.value = lat ?? "";
    form.elements.longitude.value = lng ?? "";
    coordenadas.textContent = lat === null ? "" : `Ponto: ${lat}, ${lng}`;
  });

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limparErros(form);
    const campos = form.elements;
    const corpo = {
      titulo: campos.titulo.value,
      descricao: campos.descricao.value,
      categoria_id: Number(campos.categoria_id.value),
      endereco: campos.endereco.value,
      bairro: campos.bairro.value,
      latitude: Number(campos.latitude.value),
      longitude: Number(campos.longitude.value),
    };
    await comCarregamento(form.querySelector('button[type="submit"]'), "Salvando…", async () => {
      try {
        await api(`/ocorrencias/${id}`, { metodo: "PUT", corpo });
        ctx.avisar("Alterações salvas.");
        ctx.navegar(`/ocorrencias/${id}`);
      } catch (erro) {
        exibirErros(form, erro);
      }
    });
  });
}
