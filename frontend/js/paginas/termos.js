import { desenhar, h } from "../html.js";

export async function render(principal) {
  desenhar(principal, h`
    <article class="texto-legal caixa">
      <h1>Termos de uso e privacidade</h1>
      <p class="dica">Protótipo acadêmico, sem vínculo oficial com prefeituras. Versão de dezembro de 2026.</p>

      <h2>Para que serve</h2>
      <p>O CidadeResolve junta os relatos de moradores sobre o mesmo problema do bairro (buraco, poste apagado, lixo)
        num só lugar. Quanto mais pessoas reportam, mais alto fica o termômetro, e mais clara fica a pressão popular.</p>

      <h2>O que pedimos e por quê</h2>
      <ul>
        <li><strong>CPF e celular:</strong> garantem que cada pessoa conte uma vez só em cada problema. O CPF é guardado
          cifrado e nunca aparece para o público; a equipe de gestão vê só uma parte (***.456.789-**).</li>
        <li><strong>Endereço:</strong> mostra à equipe de gestão de que bairro vem cada reporte.</li>
        <li><strong>Foto de perfil e fotos dos reportes:</strong> ajudam a equipe a conferir o problema. Só você e a equipe
          de gestão veem essas fotos.</li>
      </ul>

      <h2>O que fica público</h2>
      <p>Só o problema: título, descrição, endereço do problema, situação e o número de reportes. Nunca o seu nome,
        seu CPF, seu celular ou as suas fotos.</p>

      <h2>Base legal (LGPD)</h2>
      <p>Tratamos seus dados com o seu consentimento, registrado quando você marca o aceite no cadastro, e só para as
        finalidades acima. Não vendemos nem compartilhamos seus dados com terceiros.</p>

      <h2>Suas responsabilidades</h2>
      <p>Informe dados verdadeiros e reporte problemas reais. Uma pessoa pode ter uma única conta.</p>

      <h2>Seus direitos</h2>
      <p>Você pode pedir acesso, correção ou exclusão dos seus dados. Nesta versão de demonstração, o pedido é feito à
        equipe do projeto; a exportação e a exclusão pelo próprio site estão nos próximos passos.</p>

      <p><a class="botao botao-contorno" href="#/cadastrar">Voltar ao cadastro</a></p>
    </article>
  `);
}
