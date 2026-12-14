import { api } from "../api.js";
import { desenhar, h } from "../html.js";
import { comCarregamento, exibirErros, limparErros } from "../ui.js";
import { destinoSeguro } from "./entrar.js";

const ESPERA_REENVIO = 60;

export async function render(principal, ctx) {
  const usuario = ctx.sessao.usuario;
  const volta = destinoSeguro(ctx.consulta);

  if (usuario.papel === "GESTOR" || usuario.telefone_verificado) {
    desenhar(principal, h`<section class="vazio"><h1>Celular já confirmado</h1>
      <p>Você já pode reportar problemas do bairro.</p>
      <a class="botao" href="#${volta}">Continuar</a></section>`);
    return;
  }

  desenhar(principal, h`
    <section class="estreito">
      <h1>Confirme seu celular</h1>
      <p>Enviamos um código de 6 números por SMS para <strong>${usuario.telefone}</strong>. Ele vale por 10 minutos.</p>
      <div class="caixa formulario">
        <p class="aviso-dev" id="codigo-dev" hidden></p>
        <form class="formulario" id="form-codigo" novalidate>
          <label class="campo"><span>Código recebido</span>
            <input type="text" name="codigo" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="\\d{6}" class="codigo" required></label>
          <p class="erro-geral" hidden></p>
          <button class="botao" type="submit">Confirmar</button>
        </form>
        <div class="acoes">
          <button type="button" class="botao botao-contorno botao-pequeno" id="reenviar">Enviar código</button>
          <span class="dica" id="espera" aria-live="polite"></span>
        </div>
      </div>
    </section>
  `);

  const form = principal.querySelector("#form-codigo");
  const reenviar = principal.querySelector("#reenviar");
  const espera = principal.querySelector("#espera");
  const codigoDev = principal.querySelector("#codigo-dev");
  let temporizador;

  const contarEspera = (segundos) => {
    clearInterval(temporizador);
    reenviar.disabled = true;
    let restante = segundos;
    const atualizar = () => {
      if (!ctx.ehAtual()) return clearInterval(temporizador);
      espera.textContent = restante > 0 ? `Novo envio em ${restante} s` : "";
      if (restante <= 0) {
        clearInterval(temporizador);
        reenviar.disabled = false;
        reenviar.textContent = "Enviar outro código";
      }
      restante -= 1;
    };
    atualizar();
    temporizador = setInterval(atualizar, 1000);
  };

  const enviar = async () => {
    try {
      const resposta = await api("/auth/telefone/enviar-codigo", { metodo: "POST" });
      if (resposta.codigo_dev) {
        // Só existe em AMBIENTE=dev: o SMS é simulado e o código volta na resposta.
        codigoDev.hidden = false;
        codigoDev.textContent = `Ambiente de desenvolvimento: o código é ${resposta.codigo_dev}`;
      }
      ctx.avisar("Código enviado por SMS.");
      contarEspera(ESPERA_REENVIO);
    } catch (erro) {
      if (erro.codigo === "AGUARDE_REENVIO") {
        const segundos = Number(erro.message.match(/\d+/)?.[0]) || ESPERA_REENVIO;
        contarEspera(segundos);
        espera.textContent = "Um código já foi enviado há pouco. Confira seu SMS.";
      } else {
        ctx.avisar(erro.message, "erro");
      }
    }
  };

  reenviar.addEventListener("click", () => comCarregamento(reenviar, "Enviando…", enviar));
  form.elements.codigo.addEventListener("input", () => {
    form.elements.codigo.value = form.elements.codigo.value.replace(/\D/g, "").slice(0, 6);
  });
  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limparErros(form);
    await comCarregamento(form.querySelector("button"), "Confirmando…", async () => {
      try {
        await api("/auth/telefone/confirmar", { metodo: "POST", corpo: { codigo: form.elements.codigo.value } });
        await ctx.recarregarUsuario();
        ctx.avisar("Celular confirmado! Agora você pode reportar problemas.");
        ctx.navegar(volta);
      } catch (erro) {
        exibirErros(form, erro);
      }
    });
  });

  form.elements.codigo.focus();
  await enviar();
}
