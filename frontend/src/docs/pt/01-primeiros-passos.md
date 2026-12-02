<!-- page: primeiros-passos -->
# Primeiros passos

Antes de registrar a primeira vulnerabilidade, vale conhecer o terreno: como entrar, como o portal está organizado, quanto tempo uma sessão dura e o que o seu papel permite fazer. Este capítulo trata desses pontos. Se você já usa o portal há algum tempo, pode passar ao capítulo seguinte e voltar aqui quando precisar.

<!-- page: inicio -->
# Entrando e se localizando

No primeiro acesso, use o login e a senha temporária que o administrador lhe passou. Antes de mostrar qualquer outra coisa, o portal pede uma senha nova, e o mesmo acontece sempre que um administrador redefine a sua senha. Escolha a nova senha no **Perfil**, que abre sozinho nesse momento, e o portal libera o resto.

Depois de entrar, a tela tem duas áreas fixas. À esquerda fica o menu, com um ícone para cada área do portal. O botão ☰ no topo abre o menu com os nomes por extenso; com o menu fechado, basta passar o mouse sobre um ícone para ver o que ele é. Algumas áreas têm mais de uma página: em **Relatórios**, por exemplo, ficam *Criar Relatório* e *Templates*, e você escolhe uma delas passando o mouse sobre o ícone.

No canto superior direito fica o botão com o seu usuário. Ele reúne o que não pertence a nenhuma área: o idioma do portal, esta documentação, o seu perfil, o tempo que resta da sessão e o botão para sair.

O menu mostra apenas o que o seu papel permite usar. Se uma área de que alguém falou não aparece para você, não é um erro: você não tem acesso a ela. A seção [Papéis e acesso](#papeis) explica o que cada papel vê.

<!-- page: sessao -->
# A sessão

Por segurança, uma sessão no portal não dura para sempre. Ela termina por um de dois motivos: **1 hora** depois do login, qualquer que seja o uso, ou antes disso, depois de **15 minutos sem atividade**. Conta como atividade mexer o mouse, digitar ou rolar a página, em qualquer aba do portal que esteja aberta.

O menu do seu usuário mostra os dois prazos lado a lado, no formato **Sessão mm:ss / mm:ss**. O primeiro é o tempo até a sessão terminar por inatividade, e o segundo, o tempo até o fim da hora. O portal também avisa antes de cada um. Dois minutos antes do fim por inatividade, aparece a pergunta *"Você ainda está aí?"*, e clicar em **Continuar conectado** recomeça a contagem. Cinco minutos antes do fim da hora, o portal pede que você salve o que estiver editando, porque esse prazo não pode ser estendido.

Se a sessão terminar enquanto você tem alterações não salvas, nada se perde de imediato. A página continua aberta e o portal pede a sua senha de novo; depois de entrar, salve normalmente. Se preferir abandonar o que estava fazendo, **Descartar e sair** encerra sem salvar.

Depois de cinco tentativas de login sem sucesso em 15 minutos, a conta fica bloqueada por alguns minutos. Se você esqueceu a senha, peça a um administrador que a redefina.

<!-- page: perfil -->
# Seu perfil e seu nome

O **Perfil**, no menu do seu usuário, mostra quem você é para o portal: o seu login, o seu papel e os nomes pelos quais os outros o conhecem. É também onde você troca a sua senha e escolhe o **tema**: **Claro**, **Escuro** ou **Igual ao sistema**, que acompanha o modo claro ou escuro do seu computador. O tema vale para o navegador em que você o escolheu, como o idioma.

O **login** é o que você digita para entrar. Pode ser um e-mail, uma matrícula ou qualquer outro identificador que a sua organização use. Só um administrador o define, e ele não muda depois.

Além do login, você tem dois nomes, e cada um aparece num lugar diferente. O **nome completo** vai para os documentos que saem do portal, como a lista de operadores no PDF de um relatório, e por isso deve ser o seu nome formal. O **nome de exibição** é como os colegas o veem dentro do portal: na lista de operadores de uma vulnerabilidade, no aviso de quem está editando um relatório, como dono de um template. Se o nome de exibição ficar vazio, o portal usa o nome completo; se os dois estiverem vazios, usa o login.

Para mudar um nome, edite o campo e clique em **Salvar**. Deixar um campo em branco e salvar apaga aquele nome. Na busca e nos filtros, como `operator:`, tanto o nome quanto o login encontram você.

<!-- page: papeis -->
# Papéis e acesso

Cada pessoa no portal tem um **papel**, definido por um administrador, e é o papel que decide o que ela vê e o que pode alterar. A maior parte da equipe trabalha com acesso a tudo. Os papéis restritos existem para quem deve ver apenas uma parte do trabalho, e dois papéis servem a públicos de fora do Red Team.

| Papel | O que vê | O que pode fazer |
|---|---|---|
| **Administrador** | Tudo | Tudo, inclusive **enviar** vulnerabilidades e relatórios (só ele envia) e gerenciar usuários, chaves de API e o compartilhamento de templates |
| **Editor (todos)** | Tudo | Criar e alterar qualquer vulnerabilidade ou relatório, até deixá-los prontos para o envio |
| **Leitor (todos)** | Tudo | Apenas consultar |
| **Auditor** | Tudo, e também os logs de auditoria | Apenas consultar |
| **Editor restrito** | O que criou, aquilo de que é operador e o que foi compartilhado com ele | Criar vulnerabilidades e relatórios, alterar o que criou ou de que é operador, excluir só o que criou |
| **Leitor restrito** | O que criou, aquilo de que é operador e o que foi compartilhado com ele | Apenas consultar |
| **Dashboards** | Apenas contagens, nunca as vulnerabilidades | Montar dashboards e links de TV |
| **Blue Team** | Apenas as vulnerabilidades enviadas, sem notas internas, operadores ou relatórios | Aceitar cada uma, registrar o RV ou assumir o risco |

Os papéis restritos dependem de dois campos de cada registro. **Operadores** são as pessoas que trabalham no achado ou na operação. **Compartilhado com** é uma lista de quem pode acompanhar o registro sem trabalhar nele. Para que um Leitor restrito veja uma vulnerabilidade, por exemplo, basta adicioná-lo em *Compartilhado com*. As vulnerabilidades de um relatório seguem o acesso do relatório: quem vê o relatório vê todas elas.

As contas de Blue Team e de Dashboards são diferentes das outras. Elas não entram nas áreas do Red Team, e cada uma tem a sua própria parte deste guia, que só ela e os administradores veem.

<!-- page: notificacoes -->
# Notificações

O portal não avisa tudo o que acontece: a linha do tempo de cada registro já conta essa história. Ele avisa quando **você tem algo a fazer**. O sino, no canto superior direito, ao lado do botão com o seu usuário, é a sua lista de pendências, e o número sobre ele diz quantas você ainda não viu.

Clique no sino para ver a lista. Em cima ficam as **pendentes**; embaixo, as **feitas recentemente**, riscadas e marcadas como *Feito*. Clicar numa notificação a marca como lida e abre o trabalho que ela pede junto com o resto do mesmo tipo: um pedido de reteste abre as Operações com o filtro `status:retesting operator:` seguido do seu login, isto é, todos os retestes que esperam por você, com a vulnerabilidade da notificação já aberta no painel de detalhes; um lote abre as vulnerabilidades dele que ainda estão em rascunho ou prontas. O filtro fica na caixa **Filtrar**, e você pode mudá-lo ou apagá-lo. Uma notificação já feita abre o registro. **Marcar todas como lidas** zera o número, mas não resolve nada: a pendência continua na lista até ser feita.

Cada linha diz só o fato, como *Reteste solicitado* ou *Pronta para envio*, com o título da vulnerabilidade logo abaixo e quando aconteceu. Pendências do mesmo tipo viram uma linha só, com o total, como *3 retestes solicitados*, que mostra os dois primeiros títulos e quantos mais há; clicar nela abre a lista com todas elas e as marca como lidas.

## Uma pendência se resolve sozinha

Você não precisa dispensar uma notificação. Quando alguém faz o que ela pedia, ela passa para *feitas*, para todos que a receberam. Se dois operadores recebem o pedido de reteste de uma vulnerabilidade e um deles o faz, a pendência sai da lista dos dois. E ninguém recebe uma pendência pelo que acabou de fazer: quem pede um reteste não é avisado de que precisa retestar.

## O que chega para você

As pendências do Red Team vão para os operadores da vulnerabilidade, ou, se ela não tiver operadores, para os do relatório, ou para quem a criou. Quem só acompanha um registro, pelo *Compartilhado com*, não recebe pendências.

O pedido mais comum é **retestar**: o Blue Team avisa que a correção está pronta, e a pendência dura até alguém aprovar ou reprovar o reteste. Quando uma ferramenta registra achados pela API, eles precisam de **revisão**: uma vulnerabilidade criada como rascunho pede que você a revise e conclua, e uma execução inteira, agrupada num lote, vira uma única pendência com o número de vulnerabilidades, que se resolve quando nenhuma delas está mais em rascunho ou pronta. Quando um administrador **devolve** uma vulnerabilidade para rascunho ou reteste, você recebe o motivo e o que fazer de novo.

Como só os administradores enviam, as pendências de envio são deles: cada vulnerabilidade que fica **pronta**, concluída por alguém ou criada já pronta por uma ferramenta, ou devolvida para pronta, pede a um administrador que a envie. Os administradores também são avisados quando **um e-mail não pode ser entregue**: é uma linha só, *Falha no envio de e-mail*, que conta as falhas seguidas, mostra o assunto do último e-mail e, ao passar o mouse, o erro; ela some quando um e-mail volta a ser entregue. Um relatório cujo envio falhou continua com o aviso e o botão para tentar de novo na sua página.

As pendências feitas há mais de 30 dias saem da lista. Uma notificação sobre um registro que foi excluído, ou que você deixou de poder abrir, também desaparece, para que nenhuma leve a uma página vazia.
