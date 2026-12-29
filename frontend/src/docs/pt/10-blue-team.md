<!-- page: blue-team -->
# O Blue Team no portal

O Red Team encontra vulnerabilidades, e o Blue Team decide o que fazer com elas. O portal é onde essas duas pontas se encontram. Cada vulnerabilidade que o Red Team envia chega até você, e para cada uma você diz o que vai acontecer. Ou ela será corrigida, e então você a **aceita**, junto com as outras que serão tratadas com ela, e registra o **RV** aberto para a correção, ou ela não será, e você a **aceita sem correção**, explicando por quê. A partir daí, o portal acompanha a correção até que o reteste confirme que o problema acabou.

## Entrando

No primeiro acesso, use a senha temporária que o administrador do portal lhe passou; o portal pede uma senha nova antes de continuar. Depois de entrar, o menu à esquerda tem uma seção para cada etapa do trabalho, explicadas em [As seções e as vulnerabilidades](#def-secoes). Elas ficam em três entradas: **Recebidas**, uma página com duas abas, *Novas* (em azul) e *Aguardando RV* (em âmbar), como as abas das Operações; **Em andamento**, com *Em correção* (em verde-azulado) e *Em reteste* (em dourado); e **Encerradas**, também com duas abas, *Corrigidas* (em verde) e *Aceitas sem correção* (em cinza-azulado). O botão ☰ no topo mostra os nomes; com o menu fechado, passe o mouse sobre um ícone. No canto superior direito, o botão com o seu usuário reúne o idioma, esta documentação, o seu perfil, o tempo da sessão e o botão para sair.

## O que você vê

Você vê apenas as vulnerabilidades que o Red Team já enviou. Os rascunhos, as notas internas do Red Team, os nomes dos operadores e o conteúdo dos relatórios ficam de fora: o que chega até você é o que foi entregue, com as evidências.

## Confidencialidade e registro

As vulnerabilidades e as evidências são **confidenciais**. Não as copie para canais fora dos sistemas autorizados da organização.

O portal guarda um registro de quem fez o quê e quando: logins, vulnerabilidades e anexos abertos, aceitações, RV registrados, retestes solicitados, vulnerabilidades marcadas como corrigidas, aceitas sem correção e as decisões desfeitas. O Red Team e os auditores consultam esse registro.

<!-- page: def-sessao -->
# A sessão

Uma sessão no portal termina por um de dois motivos: **1 hora** depois do login, ou antes disso, depois de **15 minutos sem atividade**. O menu do seu usuário mostra os dois prazos, em **Sessão mm:ss / mm:ss**. Dois minutos antes do fim por inatividade, o portal pergunta *"Você ainda está aí?"*, e **Continuar conectado** recomeça a contagem.

Depois de cinco tentativas de login sem sucesso em 15 minutos, a conta fica bloqueada por alguns minutos. Se você esqueceu a senha, peça ao administrador do portal que a redefina.

<!-- page: def-secoes -->
# As seções e as vulnerabilidades

Cada vulnerabilidade está numa seção do menu, conforme a etapa em que se encontra, e cada seção corresponde a uma decisão que espera por você, ou a nenhuma.

**Novas** reúne as vulnerabilidades que o Red Team enviou e que ninguém do Blue Team aceitou ainda. É por ali que o trabalho começa: para cada uma, você decide entre **aceitar** e **aceitar sem correção**. As aceitas juntas formam um **lote** e passam para **Aguardando RV**, onde o lote é exportado para a ferramenta que abre os RVs e espera até que os RVs sejam registrados; ali você ainda pode aceitá-la sem correção, se mudar de ideia. Com o RV registrado, a vulnerabilidade vai para **Em andamento**, na aba *Em correção*, onde fica enquanto é corrigida; ali, quando a correção estiver pronta, você pede o reteste ou a marca como corrigida. Enquanto o Red Team faz o reteste, ela fica na aba *Em reteste*, só para consulta. As que o reteste confirmou ficam em **Corrigidas**, apenas para consulta. E as que o Blue Team decidiu não corrigir ficam em **Aceitas sem correção**, de onde a decisão pode ser desfeita.

As listas mostram, para cada vulnerabilidade, o identificador, a situação, o CVSS (em vermelho a partir de 7, em laranja de 4 a 6,9), o relatório de origem, quando ela foi recebida e o ID do RV, com cinquenta vulnerabilidades por página. *Aguardando RV* mostra lotes em vez de uma lista só, como explica [Aceitar, exportar e registrar o RV](#def-aceitar). Clique numa linha para abrir a vulnerabilidade.

## A página de uma vulnerabilidade

No topo da página ficam o título, a situação e o **ID interno**, como `VULN-0042`, que identifica a vulnerabilidade em qualquer conversa com o Red Team. Logo abaixo, a **linha do tempo** mostra quando ela foi recebida e cada etapa seguinte, com o ID do RV ou a justificativa da aceitação sem correção. Depois vêm as informações gerais (CWE, CVSS, vetor CVSS e o relatório de origem), os **Alvos**, isto é, os ativos onde ela foi encontrada (IPs, domínios, URLs), a **Descrição**, os **Detalhes do achado** e a **Mitigação / Solução**, com as imagens de evidência no próprio texto, e por fim as **Referências** e os **Anexos**, que você salva com **Baixar**.

Os botões de ação ficam no canto superior direito e mudam conforme a etapa. O caminho no topo, como *Novas › título*, volta para a seção de onde você abriu a vulnerabilidade.

<!-- page: def-aceitar -->
# Aceitar, exportar e registrar o RV

Começar a correção leva três passos. **Aceitar** diz ao Red Team que as vulnerabilidades foram recebidas e serão tratadas, mesmo antes de existir um chamado para elas. **Exportar** leva as aceitas para a ferramenta onde os RVs são abertos. E **registrar o RV** liga cada vulnerabilidade ao seu chamado, e a correção começa.

## Aceitar: um lote

Em **Novas**, selecione as vulnerabilidades que serão tratadas juntas, quantas forem, e use **Ações › Aceitar**. Elas formam um **lote** e passam juntas para *Aguardando RV*, com o seu nome e a data da aceitação. Aceitar uma vulnerabilidade sozinha, pelo botão **Aceitar** da página dela, cria um lote de uma. Se você aceitar três vezes, com 5, 1 e 152 vulnerabilidades, *Aguardando RV* terá três lotes, com 5, 1 e 152.

## O lote em Aguardando RV

*Aguardando RV* mostra um bloco por lote, do mais novo para o mais antigo, com o total de vulnerabilidades e a data em que foram aceitas. Clique no cabeçalho do lote para ver as vulnerabilidades dele; com um filtro ativo, os lotes aparecem abertos, só com as vulnerabilidades que correspondem, e os lotes sem nenhuma ficam escondidos.

**Exportar** gera o arquivo, em Excel (`.xlsx`) ou CSV, com uma linha por vulnerabilidade, para a ferramenta que abre os RVs. As colunas do arquivo são as que o administrador definiu na Integração Blue Team; enquanto ele não as definir, a exportação não está disponível. O lote é exportado sempre inteiro, qualquer que seja o filtro: não é possível exportar só parte de um lote, nem juntar lotes num arquivo. O arquivo pode ser baixado de novo quando for preciso.

Para tirar uma vulnerabilidade do lote, selecione-a e use **Ações › Tirar do lote**: ela volta para *Novas*. **Cancelar** faz o mesmo com o lote inteiro, e um arquivo já exportado dele deixa de valer.

## Importar os RVs

Quando a ferramenta tiver aberto os RVs, use **Importar**, ao lado de **Exportar**, e escolha o arquivo que ela devolveu, em Excel (`.xlsx`) ou CSV. O portal acha no arquivo a coluna da chave e a do ID do RV pelos cabeçalhos que o administrador definiu, e compara a chave de cada linha com a que a exportação escreveu para as vulnerabilidades do lote. Cada vulnerabilidade encontrada que ainda espera recebe o seu RV e passa para *Em correção*, exatamente como se o ID tivesse sido digitado.

As linhas que não podem ser aplicadas são deixadas de lado, e o portal mostra uma lista com cada uma e o motivo: a chave não é de uma vulnerabilidade deste lote, o ID do RV já pertence a outra vulnerabilidade, o mesmo ID aparece para duas vulnerabilidades, e assim por diante. As outras linhas do arquivo são aplicadas normalmente. Uma linha sem ID do RV não é um erro: a vulnerabilidade continua aguardando no lote. Por isso você pode importar o mesmo arquivo de novo quando a ferramenta tiver aberto os RVs que faltavam; o que já foi registrado é reconhecido e não muda.

Um arquivo que não dá para ler, ou que não tem a coluna da chave ou a do ID do RV, é recusado inteiro, e nada muda.

## O ID do RV

O ID do RV também pode ser registrado à mão na vulnerabilidade: abra-a e informe o **ID do RV**, ou selecione várias e use **Ações › Registrar RV**. Ela passa para *Em correção*, em *Em andamento*, e a correção começa; o lote continua com as que ainda esperam, e desaparece quando todas tiverem o seu RV. É preciso aceitar antes de registrar o RV.

Cada vulnerabilidade tem o seu próprio RV. Um ID que já foi usado em outra vulnerabilidade é recusado, e a mensagem diz qual vulnerabilidade o tem. Maiúsculas e espaços não contam na comparação: `RV-1` e ` rv-1 ` são o mesmo ID.

O ID não pode ser alterado depois de registrado. Se você registrou um ID errado, peça ao Red Team que o corrija: um administrador devolve a vulnerabilidade a *Novas*, e você a aceita e registra o ID certo.

<!-- page: def-risco -->
# Aceitar sem correção

Nem toda vulnerabilidade será corrigida. O sistema pode estar perto de ser desativado, pode haver um controle que compensa a falha, ou a área de negócio pode decidir conviver com ela. Nesses casos, em vez de aceitar, use **Aceitar sem correção**, em *Novas* ou em *Aguardando RV*; num lote, a vulnerabilidade sai dele.

O portal pede uma justificativa, de pelo menos cinco caracteres, e ela é obrigatória: é o registro de por que aquela falha continua existindo, e o Red Team a vê na linha do tempo. A vulnerabilidade vai para **Aceitas sem correção**, e o caminho dela termina ali, como se tivesse sido corrigida. Um relatório é considerado concluído quando todas as suas vulnerabilidades estão corrigidas ou aceitas sem correção.

Se a decisão mudar, abra a vulnerabilidade em *Aceitas sem correção* e use **Desfazer aceite sem correção**. Ela volta para *Novas*, mesmo que já tivesse sido aceita, e é aceita de novo num lote. A justificativa anterior não se perde: fica guardada no registro de auditoria.

<!-- page: def-lote -->
# Várias vulnerabilidades de uma vez

Um relatório costuma trazer muitas vulnerabilidades, e tratá-las uma a uma seria lento. Nas seções com ações (*Novas*, *Aguardando RV*, *Em correção* e *Aceitas sem correção*), você pode agir sobre várias de uma vez.

Para escolher as vulnerabilidades, marque as caixas à esquerda das linhas; a caixa do cabeçalho marca a página inteira. Quando o filtro encontra mais vulnerabilidades do que cabem numa página, marcar a página inteira oferece **Selecionar todas as N**, que seleciona todas as que o filtro encontra, em todas as páginas; **Limpar seleção** desfaz. Há também um atalho para o caso mais comum: clicar no nome de um relatório seleciona todas as vulnerabilidades dele na seção, em todas as páginas e dentro do filtro atual, e um segundo clique desfaz a seleção. Em *Aguardando RV*, a caixa no cabeçalho de cada lote seleciona as vulnerabilidades dele. Com a seleção feita, clique em **Ações** e escolha; o menu mostra apenas o que a seção permite.

**Aceitar**, em *Novas*, transforma toda a seleção num só lote, como explica [Aceitar, exportar e registrar o RV](#def-aceitar). As demais ações pedem só uma confirmação: **Tirar do lote**, **Solicitar reteste**, **Marcar como corrigida** e **Desfazer aceite sem correção**. Solicitar reteste e marcar como corrigida valem apenas para as vulnerabilidades em correção; as que estão em reteste são ignoradas. **Aceitar sem correção** pede uma justificativa, que vale para todas as selecionadas.

**Registrar RV** é diferente, porque cada vulnerabilidade tem o seu ID. A ação abre um formulário com uma linha por vulnerabilidade, com o ID interno, o título e um campo para o RV. Preencha o que já tiver; campos em branco ficam para depois. IDs repetidos no formulário, ou já usados em outra vulnerabilidade, são apontados na própria linha, e as linhas registradas saem do formulário, para que você veja o que falta.

Ao final de qualquer ação, o portal diz quantas vulnerabilidades foram tratadas, quantas foram ignoradas porque a ação não se aplicava a elas e quantas falharam, com o motivo de cada falha.

<!-- page: def-filtros -->
# Filtros

Cada seção tem, no topo, a caixa **Filtrar**. O texto livre procura no identificador da vulnerabilidade; para filtrar por outra coisa, escreva uma chave, dois-pontos e um valor. Digite `/` para ver as chaves disponíveis.

| Filtro | O que mostra |
|---|---|
| `cvss:7` | As com CVSS maior ou igual a 7 |
| `report:Data` | As de um relatório cujo nome contém o texto; `report:none`, as que não vieram de um relatório |
| `target:10.0.0.5` | As que têm um alvo (IP, domínio, URL) que contém o texto |

Não há filtro de situação: cada aba já reúne as vulnerabilidades de uma só situação.

Vários termos se combinam, e todos precisam valer ao mesmo tempo. Um `-` antes da chave exclui o que corresponde. O valor vai até o primeiro espaço, então, para valores com espaços, use aspas: `report:"Rede do Data Center"`. Cada seção começa sem filtro.

## Datas

Em **Mais filtros…**, no fim do menu do `/`, ficam os filtros por data: `sent` (recebida), `accepted` (aceita), `fixing` (início da correção), `retesting` (reteste solicitado), `fixed` (corrigida) e `risk` (aceita sem correção). O valor diz o período.

`sent:7d` quer dizer nos últimos sete dias, contando hoje, e da mesma forma `m` conta meses e `y` conta anos. Uma data sozinha quer dizer o período inteiro: `fixed:10-2026` é outubro de 2026, e uma data também pode ser um dia (`05-10-2026`), um ano (`2026`), um semestre (`26S1`) ou um trimestre (`26T3`). Dois pontos fazem um intervalo, com os dois lados incluídos, como `fixed:01-09-2026..30-09-2026`, e um lado vazio o deixa aberto, como `sent:01-10-2026..`.

Um `-` inverte o período: `-sent:15d` mostra as recebidas há mais de quinze dias, um bom filtro para a seção *Novas*.

<!-- page: def-depois -->
# Depois do RV

Com o RV registrado, a vulnerabilidade fica em **Em correção**, dentro de *Em andamento*, enquanto é corrigida. A área responsável trabalha na correção e, quando ela estiver pronta, você abre a vulnerabilidade e escolhe um de dois caminhos.

O caminho normal é **Solicitar reteste**, para que o Red Team verifique se a correção funciona. Se o reteste for aprovado, o Red Team move a vulnerabilidade para *Corrigidas*. Se não, ela volta para *Em correção*, e você pede um novo reteste quando a área corrigir de novo.

Quando o reteste não é necessário, **Marcar como corrigida** leva a vulnerabilidade direto para *Corrigidas*, sem a verificação do Red Team. Essa escolha fica registrada.

A linha do tempo de cada vulnerabilidade mostra quando ela foi recebida, posta em correção e corrigida. O reteste não tem um passo próprio: enquanto ele acontece, o passo destacado continua sendo *Em correção*.

<!-- page: def-notificacoes -->
# Notificações

O sino, no canto superior direito, ao lado do botão com o seu usuário, é a lista de pendências do time: ele avisa quando há algo para o Blue Team fazer, e o número sobre ele diz quantas você ainda não viu. Clique nele para ver a lista, com as pendentes em cima e as feitas recentemente embaixo; clicar numa notificação a marca como lida e abre a fila onde está o trabalho, já filtrada: as vulnerabilidades novas de um relatório abrem *Novas* com `report:` e o número do relatório; um reteste reprovado abre *Em correção*. Uma notificação já feita abre a vulnerabilidade.

O time é avisado quando chegam **vulnerabilidades novas** para aceitar, com ou sem correção: uma pendência por relatório, com o número de vulnerabilidades, ou uma por vulnerabilidade avulsa. Também é avisado quando um **reteste é reprovado**, e a vulnerabilidade precisa ser corrigida de novo; quando um **aceite sem correção é desfeito**, e é preciso decidir de novo; e quando um administrador **devolve** uma vulnerabilidade para *Novas* ou *Em correção*, por exemplo para que um RV errado seja registrado de novo.

Como o time trabalha junto, todos os membros recebem as mesmas pendências, menos quem fez a ação, e uma pendência se resolve sozinha, para todos, quando alguém do time faz o que ela pedia. A de um relatório se resolve quando todas as suas vulnerabilidades foram aceitas, com ou sem correção. As pendências feitas há mais de 30 dias saem da lista.
