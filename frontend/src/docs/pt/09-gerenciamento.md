<!-- page: gerenciamento -->
# Administração

Este capítulo é para quem administra o portal. Ele trata do que mantém o portal funcionando para os outros: as contas das pessoas e o que cada uma alcança, as chaves dos sistemas integrados, os templates da equipe e as reservas de relatório que ficam presas. Os logs de auditoria, que os administradores também consultam, têm o seu próprio capítulo.

As páginas de administração ficam no mesmo menu de todos, no último ícone, **Administração**: ali estão **Usuários**, **Logs de Auditoria** e **Chaves de API**, do mesmo jeito que *Criar Relatório* e *Templates* ficam em **Relatórios**.

Como administrador, você vê e altera tudo no portal, e vê também a documentação de todos os papéis, inclusive as partes do Blue Team e dos dashboards, para saber o que cada público encontra.

<!-- page: adm-usuarios -->
# Usuários e acesso

A página **Usuários**, no menu, lista todas as contas. Você pode buscar pelo login e filtrar por papel ou por situação, e o usuário selecionado fica no endereço da página, para que você possa mandar o link a outro administrador.

Para criar uma conta, use **Novo usuário** e informe o login, uma senha temporária e o papel. Entregue a senha à pessoa por um canal seguro; no primeiro acesso, ela será obrigada a trocá-la. O papel pode ser mudado depois, na ficha do usuário, e a mudança vale imediatamente. Quem passa a Blue Team ou a Dashboards sai das listas de operadores e de compartilhamento de todas as vulnerabilidades e relatórios, porque esses papéis não trabalham nos registros do Red Team.

Quando alguém esquece a senha, **Redefinir senha** define uma nova senha temporária e obriga a troca no próximo acesso; as sessões abertas dessa pessoa ficam bloqueadas até a troca. Quando alguém sai da equipe, **Desativar** bloqueia o acesso na hora, inclusive nas sessões que estiverem abertas. Você não pode desativar a sua própria conta.

## O que cada um alcança

Nos papéis restritos, nem sempre é óbvio o que uma pessoa consegue ver. A ficha de cada usuário tem uma lista de acesso que responde a isso: ela mostra quais vulnerabilidades e relatórios a pessoa alcança e por quê. O motivo pode ser *Criou*, *Operador*, *Compartilhado*, pelo campo *Compartilhado com*, ou *Via relatório*, para as vulnerabilidades de um relatório que a pessoa acessa. Para os papéis com acesso total (Administrador, Editor e Leitor de todos, e Auditor), a ficha simplesmente diz que a pessoa vê tudo.

Vale consultar essa lista antes de compartilhar algo com um Editor ou Leitor restrito, para ter certeza de que ele verá o que deve, e só isso.

<!-- page: adm-chaves -->
# Chaves de API

Cada sistema que conversa com o portal pela API usa uma chave, e é o administrador quem as cria, na página **Chaves de API**. Crie uma chave por sistema, com um nome que diga de qual sistema ela é, apenas os escopos que ele usa e, de preferência, uma data de expiração. A seção [Chaves, escopos e autenticação](#api-chaves) descreve cada escopo.

A chave completa aparece uma única vez, logo depois da criação. Copie-a e entregue-a ao responsável pelo sistema por um canal seguro. Depois disso, o portal mostra apenas o prefixo, e não há como recuperar o resto; se uma chave se perder, crie outra.

A lista de chaves mostra os escopos, a expiração e o último uso de cada uma, o que ajuda a encontrar chaves esquecidas. **Revogar** desativa uma chave na hora: faça isso com as que não são mais usadas e com qualquer uma que possa ter vazado.

O escopo `vulns:import` pede um cuidado a mais, porque deixa a chave criar vulnerabilidades com status, datas e números do passado. Dê-o apenas à chave do script que traz vulnerabilidades antigas, e revogue essa chave quando a importação terminar.

<!-- page: adm-integracao -->
# Integração Blue Team

O Blue Team exporta cada lote de vulnerabilidades aceitas para a ferramenta onde os RVs são abertos, e o arquivo depois volta ao portal com os IDs de RV. Cada ferramenta espera as suas próprias colunas, e por isso é o administrador quem diz como esses arquivos são, na página **Integração Blue Team**, no grupo Administração. O Blue Team não configura nada: ele só exporta e importa.

## As colunas da exportação

A seção **Exportação** é a lista das colunas do arquivo, na ordem em que aparecem nele, identificadas por letras, como numa planilha (A, B, C…). Cada coluna tem um **cabeçalho**, o nome que a ferramenta espera, escrito como você quiser, e um **dado**, o que o portal põe nela, escolhido numa lista: o ID interno, o identificador, a nota CVSS, a severidade, o vetor CVSS, o CWE, os alvos, o relatório, as datas de envio e de aceitação, o UUID, a descrição, a mitigação, as referências e o número do lote. Há também o **texto fixo**, que repete o mesmo texto em todas as linhas, como o nome da sua área; sem nenhum texto, ele dá uma coluna em branco para a ferramenta preencher, como a do ID do RV. As notas internas e os operadores não estão na lista: nunca vão para o Blue Team.

Use **Adicionar coluna** para criar uma, **Subir** e **Descer** para mudar a ordem e **Remover** para tirá-la. Dois cabeçalhos não podem ser iguais.

Alguns dados têm **opções**, na coluna ao lado. Os alvos e as referências escolhem o **separador** entre os itens: quebra de linha, ponto e vírgula ou vírgula. As datas escolhem o **formato**: dia e hora, só o dia, ou ISO 8601, o formato que as ferramentas costumam ler sem ambiguidade. A severidade pode sair como nome (Crítica, Alta, Média, Baixa) ou como número (de 4 a 0). A nota CVSS pode usar ponto ou vírgula como separador decimal; com vírgula, ela vai como texto, do jeito que uma planilha em português a escreve. O identificador, a descrição e a mitigação aceitam um **limite** de caracteres, para ferramentas que não aceitam textos longos: o texto que passa do limite é cortado e termina em "…". O texto fixo também fica nas opções.

Uma das colunas é a **chave**, escolhida com **Definir como chave**: o valor que identifica cada vulnerabilidade no arquivo. Só o UUID, o ID interno e o identificador podem ser a chave, e só essas linhas mostram o botão. A ferramenta precisa devolver esse mesmo valor, porque é por ele que o portal sabe a qual vulnerabilidade cada RV pertence. A linha da chave aparece destacada, e a coluna dela também, na prévia.

Abaixo da lista, a **prévia** mostra o cabeçalho e cinco linhas com vulnerabilidades de exemplo, do jeito que o arquivo vai sair, e **Baixar exemplo** gera esse arquivo em Excel ou CSV, para você testar na ferramenta antes de salvar.

## As colunas da importação

A seção **Importação** descreve as colunas do arquivo que volta, na ordem em que vêm. Cada uma é a **Chave** (escolhida, como na exportação, com **Definir como chave**), o **ID do RV** ou **Ignorar**. A Chave é comparada com a coluna-chave da exportação: se a chave da exportação está na coluna C e a da importação na coluna E, o valor de cada linha em E é procurado entre os valores que a exportação pôs em C, e a vulnerabilidade encontrada recebe o RV da coluna ID do RV. As colunas Chave e ID do RV estão sempre presentes e não podem ser removidas. O portal procura as colunas pelo cabeçalho, sem se importar com maiúsculas e espaços. A forma mais simples é repetir na importação a coluna-chave e a coluna em branco do RV da exportação, para que o arquivo saia e volte sem nenhum ajuste.

## Salvar

Nada muda até você clicar em **Salvar**; ao sair da página com alterações, o portal pergunta antes. As exportações seguintes já usam as colunas novas. Não há colunas padrão: num portal novo as duas tabelas começam vazias, e o Blue Team só consegue exportar lotes depois que um administrador salvar a configuração. Cada mudança fica nos logs de auditoria, e a página mostra a versão atual, quando e por quem foi salva.

<!-- page: adm-templates -->
# Aprovação de templates

Os templates compartilhados são da equipe toda, e por isso passam por um administrador antes de aparecer para todos. Na página **Templates**, o atalho **N aguardando aprovação** lista os pedidos de compartilhamento. Abra cada template e leia o conteúdo antes de decidir.

**Aprovar** deixa o template *Compartilhado*, disponível para todos. **Recusar** o devolve a *Privado*, para que o autor o ajuste e peça de novo, se quiser. Mais tarde, se um template compartilhado deixar de servir, **Remover compartilhamento** o deixa *Indisponível* para todos, inclusive para o autor, e **Compartilhar novamente** o reativa.

Como administrador, você vê todos os templates, inclusive os privados, e pode editar ou excluir qualquer um.

<!-- page: adm-reservas -->
# Reservas de relatório

Enquanto alguém edita um relatório, a página do relatório mostra quem tem a reserva e desde quando. Na maior parte das vezes, não é preciso fazer nada: se a pessoa sair sem liberar a reserva, ela expira sozinha depois de 10 minutos sem atividade.

Quando não dá para esperar, **Liberar bloqueio**, na página do relatório, libera a reserva na hora. Faça isso com cuidado, porque as alterações que a pessoa ainda não tinha salvado se perdem. A liberação fica registrada nos logs de auditoria.
