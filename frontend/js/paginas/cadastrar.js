import { api } from "../api.js";
import { desenhar, h } from "../html.js";
import { TAMANHO_MAXIMO_FOTO, comCarregamento, exibirErros, limparErros, previsualizar } from "../ui.js";
import { destinoSeguro } from "./entrar.js";

const digitos = (valor) => valor.replace(/\D/g, "");

// Máscaras só ajudam a digitar: o servidor aceita com ou sem pontuação e valida de novo.
const MASCARAS = {
  cpf: (v) =>
    digitos(v)
      .slice(0, 11)
      .replace(/^(\d{3})(\d)/, "$1.$2")
      .replace(/^(\d{3})\.(\d{3})(\d)/, "$1.$2.$3")
      .replace(/\.(\d{3})(\d)/, ".$1-$2"),
  telefone: (v) => {
    const d = digitos(v).slice(0, 11);
    if (d.length <= 2) return d.length ? `(${d}` : "";
    if (d.length <= 7) return `(${d.slice(0, 2)}) ${d.slice(2)}`;
    return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
  },
  cep: (v) => digitos(v).slice(0, 8).replace(/^(\d{5})(\d)/, "$1-$2"),
};

function cpfValido(cpf) {
  const d = digitos(cpf);
  if (d.length !== 11 || /^(\d)\1{10}$/.test(d)) return false;
  const digito = (base, peso) => {
    const soma = [...base].reduce((total, n, i) => total + Number(n) * (peso - i), 0);
    const resto = (soma * 10) % 11;
    return resto === 10 ? 0 : resto;
  };
  return digito(d.slice(0, 9), 10) === Number(d[9]) && digito(d.slice(0, 10), 11) === Number(d[10]);
}

/** ViaCEP é chamado pelo navegador; o servidor não depende dele. Falhou? O cidadão digita. */
async function buscarCep(cep) {
  const resposta = await fetch(`https://viacep.com.br/ws/${cep}/json/`);
  if (!resposta.ok) throw new Error("CEP não encontrado");
  const dados = await resposta.json();
  if (dados.erro) throw new Error("CEP não encontrado");
  return dados;
}

export async function render(principal, ctx) {
  const volta = destinoSeguro(ctx.consulta);
  desenhar(principal, h`
    <section class="estreito largo">
      <h1>Criar conta</h1>
      <p>Leva uns 2 minutos. Depois você confirma o celular por SMS e já pode reportar.</p>
      <form class="formulario caixa" id="form-cadastro" novalidate>
        <fieldset class="grupo"><legend>Seus dados</legend>
          <label class="campo"><span>Nome completo</span>
            <input type="text" name="nome" autocomplete="name" maxlength="120" required></label>
          <div class="linha-dupla">
            <label class="campo"><span>CPF</span>
              <input type="text" name="cpf" inputmode="numeric" autocomplete="off" placeholder="000.000.000-00" aria-describedby="ajuda-cpf" required>
              <span class="dica" id="ajuda-cpf">Garante uma conta por pessoa, para cada morador contar uma vez só. Ninguém vê o seu CPF.</span></label>
            <label class="campo"><span>Celular</span>
              <input type="tel" name="telefone" inputmode="numeric" autocomplete="tel-national" placeholder="(11) 98765-4321" aria-describedby="ajuda-telefone" required>
              <span class="dica" id="ajuda-telefone">Mandamos um código por SMS para confirmar que o número é seu.</span></label>
          </div>
          <label class="campo"><span>Foto de perfil <span class="dica">(JPEG, PNG ou WebP, até 5 MB)</span></span>
            <input type="file" name="foto" accept="image/jpeg,image/png,image/webp" aria-describedby="ajuda-foto" required>
            <span class="dica" id="ajuda-foto">Só você e a equipe de gestão veem esta foto.</span></label>
          <div class="previa previa-perfil" id="previa-foto" aria-live="polite"></div>
        </fieldset>

        <fieldset class="grupo"><legend>Onde você mora</legend>
          <div class="linha-dupla linha-dupla-fixa">
            <label class="campo"><span>CEP</span>
              <input type="text" name="cep" inputmode="numeric" autocomplete="postal-code" placeholder="00000-000" required></label>
            <label class="campo"><span>Número</span>
              <input type="text" name="numero" maxlength="20" autocomplete="address-line2" required></label>
          </div>
          <p class="dica" id="aviso-cep" aria-live="polite">Digite o CEP e preenchemos o endereço para você.</p>
          <label class="campo"><span>Logradouro</span>
            <input type="text" name="logradouro" maxlength="255" autocomplete="address-line1" required></label>
          <label class="campo"><span>Complemento <span class="dica">(opcional)</span></span>
            <input type="text" name="complemento" maxlength="120"></label>
          <div class="linha-dupla">
            <label class="campo"><span>Bairro</span>
              <input type="text" name="bairro" maxlength="80" required></label>
            <div class="linha-dupla linha-cidade">
              <label class="campo"><span>Cidade</span>
                <input type="text" name="cidade" maxlength="120" autocomplete="address-level2" required></label>
              <label class="campo"><span>UF</span>
                <input type="text" name="uf" maxlength="2" autocomplete="address-level1" required></label>
            </div>
          </div>
        </fieldset>

        <fieldset class="grupo"><legend>Entrar na conta</legend>
          <label class="campo"><span>E-mail</span>
            <input type="email" name="email" autocomplete="email" required></label>
          <label class="campo"><span>Senha <span class="dica">(pelo menos 8 caracteres)</span></span>
            <input type="password" name="senha" autocomplete="new-password" minlength="8" maxlength="72" required></label>
        </fieldset>

        <label class="aceite"><input type="checkbox" name="aceite_termos" value="true" required>
          <span>Li e aceito os <a href="#/termos" target="_blank" rel="noopener">termos de uso e a política de privacidade</a>.</span></label>

        <p class="erro-geral" hidden></p>
        <button class="botao" type="submit">Criar conta</button>
        <p>Já tem conta? <a href="#/entrar?volta=${encodeURIComponent(volta)}">Entrar</a></p>
      </form>
    </section>
  `);

  const form = principal.querySelector("#form-cadastro");
  const campos = form.elements;
  campos.nome.focus();

  for (const [nome, mascara] of Object.entries(MASCARAS)) {
    campos[nome].addEventListener("input", () => {
      campos[nome].value = mascara(campos[nome].value);
    });
  }
  campos.uf.addEventListener("input", () => {
    campos.uf.value = campos.uf.value.replace(/[^a-z]/gi, "").toUpperCase();
  });
  campos.cpf.addEventListener("blur", () => {
    if (campos.cpf.value && !cpfValido(campos.cpf.value)) {
      limparErros(form);
      exibirErros(form, { detalhes: [{ campo: "cpf", mensagem: "CPF inválido. Confira os 11 números." }] });
    }
  });

  const avisoCep = principal.querySelector("#aviso-cep");
  let ultimoCep = "";
  campos.cep.addEventListener("input", async () => {
    const cep = digitos(campos.cep.value);
    if (cep.length !== 8 || cep === ultimoCep) return;
    ultimoCep = cep;
    avisoCep.textContent = "Buscando endereço…";
    try {
      const dados = await buscarCep(cep);
      campos.logradouro.value = dados.logradouro || campos.logradouro.value;
      campos.bairro.value = dados.bairro || campos.bairro.value;
      campos.cidade.value = dados.localidade || campos.cidade.value;
      campos.uf.value = dados.uf || campos.uf.value;
      avisoCep.textContent = "Endereço preenchido. Confira e informe o número.";
      campos.numero.focus();
    } catch {
      avisoCep.textContent = "Não encontramos este CEP. Preencha o endereço à mão.";
    }
  });

  previsualizar(campos.foto, principal.querySelector("#previa-foto"));

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limparErros(form);
    const foto = campos.foto.files[0];
    if (foto && foto.size > TAMANHO_MAXIMO_FOTO) {
      exibirErros(form, { detalhes: [{ campo: "foto", mensagem: "A foto passa de 5 MB. Escolha uma imagem menor." }] });
      return;
    }
    const dados = new FormData(form);
    dados.set("aceite_termos", campos.aceite_termos.checked ? "true" : "false");
    if (!foto) dados.delete("foto");

    await comCarregamento(form.querySelector('button[type="submit"]'), "Criando conta…", async () => {
      try {
        await api("/auth/registro", { metodo: "POST", formulario: dados });
        const { access_token } = await api("/auth/login", {
          metodo: "POST",
          corpo: { email: campos.email.value.trim(), senha: campos.senha.value },
        });
        await ctx.iniciarSessao(access_token);
        ctx.avisar("Conta criada! Agora confirme o seu celular.");
        ctx.navegar(`/verificar?volta=${encodeURIComponent(volta)}`);
      } catch (erro) {
        exibirErros(form, erro);
      }
    });
  });
}
