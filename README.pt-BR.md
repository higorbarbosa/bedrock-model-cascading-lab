# Hands-on | Model cascading e otimização de desempenho com o Amazon Bedrock

[English](README.md) · **ParcelMind** · AIP-C01 · Skill 2.2.3

Quando uma equipe escolhe um modelo para uma API de alto volume, uma diferença pequena no custo por requisição ganha peso no fim do mês. Para o cliente, o que pesa é o tempo de espera. Em que situações vale a pena fazer uma segunda chamada?

## Conhecendo a triagem da ParcelMind

A ParcelMind é uma transportadora fictícia. A aplicação de triagem lê as mensagens dos clientes e indica quais equipes precisam participar do atendimento.

“Minha encomenda ainda não chegou e vocês me cobraram duas vezes.” Se a triagem mandar esse chamado só para o financeiro, quem vai investigar a entrega?

Vamos comparar o Nova Micro, o Nova Pro e uma cascata que avalia a primeira resposta antes de recorrer ao Pro. Acompanhe o chamado 07 com três limites de aceitação e veja qual configuração identifica os dois problemas.

#### Conhecendo a estrutura do projeto

📂 **bedrock-model-cascading-lab/**<br>
├─ 📄 [`tickets.tsv`](tickets.tsv) — chamados rotulados<br>
├─ 📄 [`code/worker.py`](code/worker.py) — aplica a cascata<br>
└─ 📄 [`replay.py`](replay.py) — exibe resultados gravados

☁️ **O que vamos criar na AWS?**

A implantação começa com `lab.py deploy`. O API Gateway recebe chamados. A Lambda aplica a política do AppConfig e o DynamoDB registra os resultados. A reprodução é local.

**30–45 minutos.** Para explorar a [execução salva](sample.json) sem usar a AWS, clone o projeto como no passo 1, execute `python3 replay.py` localmente e abra `replay.html`. Continue no passo 5.

## Inferência em dois estágios com Lambda, AppConfig e Amazon Bedrock

![ParcelMind](architecture/flow-pt.png)

*As setas mostram quem inicia cada operação.* · [SVG editável](architecture/flow-pt.svg)
1. O **CloudShell** assina cada POST com credenciais temporárias. O gabarito fica no cliente.
2. O **API Gateway** verifica a autorização IAM para `POST /classify`. A Lambda rejeita mensagens em branco ou com mais de 300 caracteres.
3. O **AppConfig** fornece o limiar. Para facilitar a observação, a Lambda abre uma sessão por requisição válida. Em produção, use cache e respeite o intervalo de consulta.
4. O **Nova Micro** recebe o chamado pela API [Converse](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html). A Lambda avalia a categoria e o trecho usado como evidência.
5. O **Nova Pro** recebe o chamado original quando a primeira nota fica abaixo do limiar. A segunda resposta é definitiva, mesmo se for inválida. Nos testes com um único modelo, não há escalonamento.
6. O **DynamoDB** registra metadados por ID da requisição da Lambda. Após a gravação, a função envia um resumo ao **CloudWatch**. O cliente mede a duração e compara a categoria final com o gabarito.

## Pré-requisitos
- [ ] Entre no [console AWS](https://console.aws.amazon.com/) com uma função de laboratório. Selecione **US East (N. Virginia)**. Confira o acesso ao Nova Micro e ao Pro v1 em Bedrock → Model catalog e verifique as cotas de invocação.
- [ ] Garanta acesso ao CloudFormation e aos [recursos da stack](code/stack.py). Inclua criação e passagem da função IAM da Lambda, implantação de versões do AppConfig, invocação da API e leitura da tabela e dos logs. Confira as políticas da organização para `bedrock:InvokeModel`.
- [ ] O [CloudShell](https://docs.aws.amazon.com/cloudshell/latest/userguide/getting-started.html) padrão com acesso ao GitHub já inclui Python, Boto3, Git e a AWS CLI. Use apenas chamados fictícios.

**Orçamento · dezembro de 2026.** Reserve US$ 1 para uma execução curta em us-east-1 com limpeza imediata. Confira os preços do [Bedrock](https://aws.amazon.com/bedrock/pricing/), [AppConfig](https://aws.amazon.com/systems-manager/pricing/) e [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/). API, computação, banco, painel, logs e consultas também podem gerar cobrança.

## 1. Defina o que conta como acerto

Abra o CloudShell na barra superior do console. Aguarde o prompt e leia os [chamados](tickets.tsv) antes de conferir as previsões.

```bash
git clone https://github.com/higorbarbosa/bedrock-model-cascading-lab.git
cd bedrock-model-cascading-lab
ls -1
```

Confira se a listagem inclui `tickets.tsv`. Se faltar, confira a pasta com `pwd` antes de continuar.

```bash
cat tickets.tsv
```

![À esquerda, a categoria esperada. À direita, a mensagem fictícia.](images/aws12.png)

*À esquerda, a categoria esperada. À direita, a mensagem fictícia.*

REVIEW identifica pedidos ambíguos ou com várias pendências. No chamado 08, o cliente já resolveu a questão alfandegária. Resta saber quando a encomenda chega.

## 2. Implante a API com assinatura SigV4

Leia [lab.py](lab.py) e [o código da função](code/worker.py). A implantação cria uma stack com nome exclusivo e publica o limiar 80. Preserve o arquivo privado `run.json` até a limpeza.

```bash
python3 lab.py deploy
python3 lab.py resources
```

![Confira o estado CREATE_COMPLETE nos 14 recursos.](images/aws10.png)

*Confira o estado CREATE_COMPLETE nos 14 recursos.*

Em **CloudFormation → Stacks**, abra sua stack `parcelmind-` e escolha **Outputs**. Use os identificadores da sua execução nos próximos passos.

![Esses IDs identificam a API, a aplicação, o ambiente, o perfil e a estratégia desta execução.](images/aws15.png)

*Esses IDs identificam a API, a aplicação, o ambiente, o perfil e a estratégia desta execução.*

Abra **API Gateway → APIs → Routes**, selecione POST /classify e confira a autorização. Com NONE, requisições sem assinatura poderiam gerar inferências pagas. Em **Lambda → Configuration → General configuration**, confira o tempo disponível para duas chamadas em sequência.

![A CLI confirma AWS_IAM, Python 3.13, 512 MB e timeout de 28 segundos.](images/aws14.png)

*A CLI confirma AWS_IAM, Python 3.13, 512 MB e timeout de 28 segundos.*

## 3. Teste os limites e rode o benchmark

```bash
python3 lab.py check && python3 lab.py run
```

Espere **403** sem assinatura e **400** para uma mensagem assinada contendo só espaços. Ambas param antes da inferência. O cliente alterna a ordem de Micro, Pro e cascata 80 a cada chamado. Depois, executa apenas as cascatas 60 e 95.

![Localize o chamado 07. O Micro escolhe BILLING e o Pro escolhe REVIEW.](images/aws1.png)

*Localize o chamado 07. O Micro escolhe BILLING e o Pro escolhe REVIEW.*

Abra **Systems Manager → AppConfig → Applications**, selecione a aplicação e o ambiente **lab**. Confira o histórico. O script troca 80 → 60 → 95 de forma imediata. Evite mudar a configuração durante o teste. Em produção, prefira uma implantação gradual com alarmes.

![As três versões foram implantadas sem alterar o código da Lambda.](images/aws17.png)

*As três versões foram implantadas sem alterar o código da Lambda.*

Observe quantas linhas do último bloco mostram duas chamadas. Quando o limiar sobe, menos respostas do Micro passam na primeira avaliação.

![A versão 3 eleva o limiar para 95 pontos.](images/aws5.png)

*A versão 3 eleva o limiar para 95 pontos.*

## 4. Confira as medições

```bash
python3 lab.py records
python3 lab.py report
pwd
```

![A tabela do DynamoDB registra 60 decisões e 73 chamadas a modelos.](images/aws11.png)

*A tabela do DynamoDB registra 60 decisões e 73 chamadas a modelos.*

Em **CloudWatch → Dashboards**, selecione o nome da stack e a última hora. Compare os dois widgets do Logs Insights e procure um ID no grupo de logs da Lambda. O cronômetro da função para antes da gravação. O do cliente inclui a gravação e o trajeto pela rede.

![O terminal arredonda a média para milissegundos inteiros. O relatório exibe uma casa decimal.](images/aws13.png)

*O terminal arredonda a média para milissegundos inteiros. O relatório exibe uma casa decimal.*

Em **Actions → Download file** no CloudShell, cole o caminho exibido por `pwd` seguido de `/parcelmind.html`. Abra o arquivo no navegador. Ele inclui os chamados e trechos que ficam fora da tabela. Se quiser apenas explorar os resultados, já pode fazer a limpeza do passo 9.

## 5. Interprete o benchmark

Comece em **Benchmark**. Cada linha representa 12 requisições independentes. Contamos um acerto quando a categoria coincide com o gabarito. INVALID conta como erro.

![As médias foram de 580,4 ms para o Micro e 910,6 ms para a cascata 95.](images/shot1.png)

*As médias foram de 580,4 ms para o Micro e 910,6 ms para a cascata 95.*

Selecione **USD / 1k**. Por milhão de tokens, usamos como referência US$ 0,035 na entrada e US$ 0,14 na saída do Micro, e US$ 0,80 e US$ 3,20 no Pro. Some os dois estágios antes de calcular a média por chamado e multiplicar por mil. As 73 chamadas somam cerca de US$ 0,00404 em tokens, sem infraestrutura nem créditos.

![Com estes dados, a cascata 95 custa cerca de 28% menos em tokens do que o Pro sozinho.](images/shot2.png)

*Com estes dados, a cascata 95 custa cerca de 28% menos em tokens do que o Pro sozinho.*

Mude para **P95 ms**. Com 12 observações, o percentil 95 pelo método da posição mais próxima corresponde ao maior valor. A primeira chamada pode incluir uma inicialização a frio. Repita com mais exemplos e varie a ordem antes de definir um SLA.

![A requisição mais lenta da cascata 95 levou 1.447 ms.](images/shot3.png)

*A requisição mais lenta da cascata 95 levou 1.447 ms.*

Escolha **Input**. O segundo estágio lê o chamado original outra vez. O modelo maior também tem outro preço por token.

![A cascata 95 processou 2.116 tokens de entrada em 12 chamados.](images/shot4.png)

*A cascata 95 processou 2.116 tokens de entrada em 12 chamados.*

Agora selecione **Output**. A primeira resposta é cobrada mesmo quando descartada. Contar apenas o resultado final subestimaria o custo.

![O Pro sozinho gerou 225 tokens. A cascata 95 gerou 421 somando os dois estágios.](images/shot5.png)

*O Pro sozinho gerou 225 tokens. A cascata 95 gerou 421 somando os dois estágios.*

Compare **Escalations** com os acertos. Em 60 e 80 tivemos dez acertos, mas o segundo cenário fez três chamadas extras ao Pro. Uma chamada direta ao Pro não conta como escalonamento.

![Com 60, 80 e 95 pontos, respectivamente, um, quatro e oito chamados chegaram ao segundo estágio.](images/shot6.png)

*Com 60, 80 e 95 pontos, respectivamente, um, quatro e oito chamados chegaram ao segundo estágio.*

## 6. Examine a regra de escalonamento

Abra **Configuration**. Uma resposta válida começa com 100 pontos. Cada sinal presente desconta 15 uma única vez. Categoria desconhecida, trecho ausente ou JSON inutilizável zeram a nota. São regras heurísticas. Uma nota 85 não significa 85% de chance de acerto.

![A regra verifica citação, conectivos, extensão e a categoria REVIEW. O painel é somente leitura.](images/shot7.png)

*A regra verifica citação, conectivos, extensão e a categoria REVIEW. O painel é somente leitura.*

Abra **Ticket comparison → Ticket 01**. Uma pergunta simples sobre rastreamento serve de controle. Compare as cinco categorias antes de abrir os detalhes.

![Todas as políticas escolheram TRACK para o primeiro cliente.](images/shot8.png)

*Todas as políticas escolheram TRACK para o primeiro cliente.*

Clique em **Trace** na linha Cascade 60. Compare a citação com a mensagem acima. O mesmo ID aparece no DynamoDB.

![Com 100 pontos, uma única chamada resolve o caso.](images/shot14.png)

*Com 100 pontos, uma única chamada resolve o caso.*

Selecione o chamado 05. Ele trata de um único assunto, mas tem mais de 12 palavras. Será que o tamanho é uma boa medida de dificuldade?

![A cascata 95 paga por outra chamada e mantém CUSTOMS.](images/shot9.png)

*A cascata 95 paga por outra chamada e mantém CUSTOMS.*

## 7. Investigue as divergências

Volte ao chamado 07. O cliente quer localizar a encomenda e contestar uma cobrança duplicada. Pela regra da transportadora, REVIEW sinaliza que uma pessoa precisa avaliar as duas demandas.

![Compare BILLING com a categoria esperada REVIEW.](images/shot10.png)

*Compare BILLING com a categoria esperada REVIEW.*

Abra Cascade 80. O trecho citado realmente aparece na mensagem, mas só contempla a segunda dúvida.

![O Micro recebeu 85. A regra aceitou a classificação incompleta em 472 ms.](images/shot15.png)

*O Micro recebeu 85. A regra aceitou a classificação incompleta em 472 ms.*

Troque para Cascade 95. A mesma nota inicial agora fica abaixo do corte. Compare a segunda citação com a primeira.

![O Pro reconhece as duas demandas e muda a categoria para REVIEW. O pedido levou 972 ms.](images/shot16.png)

*O Pro reconhece as duas demandas e muda a categoria para REVIEW. O pedido levou 972 ms.*

O chamado 08 mostra o outro lado. O cliente menciona a alfândega, mas diz que já resolveu a questão.

![Os cinco resultados concordam sobre a dúvida de entrega que restou.](images/shot11.png)

*Os cinco resultados concordam sobre a dúvida de entrega que restou.*

Abra Cascade 80 novamente. A regra desconta pontos pelo tamanho e pelo conectivo “but”. Nenhum desses sinais prova que a primeira resposta estava errada.

![Duas chamadas chegam à mesma categoria TRACK.](images/shot17.png)

*Duas chamadas chegam à mesma categoria TRACK.*

O chamado 09 combina uma avaria e uma cobrança duplicada. Observe primeiro os resultados dos dois modelos isolados.

![Nesta execução, só a última política retornou a categoria esperada.](images/shot12.png)

*Nesta execução, só a última política retornou a categoria esperada.*

Examine a chamada direta ao Pro. Uma citação aparentemente útil não compensa uma resposta fora do formato. O lab registra a falha sem repetir a chamada silenciosamente.

![A resposta direta do Pro falhou na validação.](images/shot18.png)

*A resposta direta do Pro falhou na validação.*

Compare agora o segundo estágio em 95. Essa chamada ao Pro é independente. Os limiares menores também escalaram esse chamado. A variação nas respostas explica por que esse resultado isolado não prova que 95 é a melhor configuração.

![O Micro gerou INVALID e, em seguida, o Pro retornou REVIEW.](images/shot19.png)

*O Micro gerou INVALID e, em seguida, o Pro retornou REVIEW.*

## 8. Experimente pedidos curtos e ambíguos

O chamado 11 diz apenas “Please help”. Pela nossa política, a equipe precisa pedir esclarecimentos.

![Uma mensagem de duas palavras também pode exigir revisão humana.](images/shot13.png)

*Uma mensagem de duas palavras também pode exigir revisão humana.*

Abra a execução isolada do Micro. O modelo deduziu que o assunto era rastreamento sem nenhuma pista desse tipo.

![A verificação detecta uma citação ausente na mensagem.](images/shot20.png)

*A verificação detecta uma citação ausente na mensagem.*

A próxima chamada ao Micro produziu REVIEW. Neste lab a categoria sinaliza a necessidade de triagem. Não há fila humana conectada.

![A cascata 60 aceita REVIEW com 70 pontos sem chamar o Pro.](images/shot21.png)

*A cascata 60 aceita REVIEW com 70 pontos sem chamar o Pro.*

Compare o chamado 12. O cliente já pagou e quer entender a cobrança do imposto de importação.

![Duas citações diferentes sustentam a mesma categoria CUSTOMS.](images/shot22.png)

*Duas citações diferentes sustentam a mesma categoria CUSTOMS.*

Abra **Playground** no relatório baixado. Escolha o chamado 03 e Cascade 80. Consultar uma linha salva não gera novas cobranças de inferência.

![A alteração de endereço passa na primeira tentativa.](images/shot23.png)

*A alteração de endereço passa na primeira tentativa.*

Alterne para o chamado 06 e Cascade 95. Pedir a etiqueta de devolução e devolver os sapatos fazem parte do mesmo pedido.

![Ambas as chamadas escolheram RETURN. O conectivo “and” provocou um escalonamento desnecessário.](images/shot24.png)

*Ambas as chamadas escolheram RETURN. O conectivo “and” provocou um escalonamento desnecessário.*

**Modo ao vivo opcional.** Para uma execução local separada, use Python 3.11+, Git e um [perfil da AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html) com credenciais temporárias. Instale o Boto3 em um ambiente virtual com `python3 -m pip install -U boto3`. Repita os passos 1–4 no computador em vez do CloudShell. Execute `python3 lab.py serve` e abra http://127.0.0.1:8741/ nessa máquina. Só o Playground envia novos chamados. Cada envio faz até duas inferências e a cascata lê o limiar atual do AppConfig. Pare com Ctrl+C. Para voltar a 80, execute `python3 lab.py set 80`. Os envios extras aparecem na tabela e ficam fora do benchmark salvo.

## 9. Remova os recursos

Na mesma pasta e sessão AWS, salve o relatório e execute o comando abaixo. Ele confere o ID, o nome e a tag antes de excluir a stack. Pule este passo se usou apenas o modo offline.

```bash
python3 lab.py cleanup
```

![O CloudFormation confirmou DELETE_COMPLETE para a execução medida.](images/aws19.png)

*O CloudFormation confirmou DELETE_COMPLETE para a execução medida.*

Confira a stack excluída no CloudFormation. Apague os relatórios locais e o clone quando terminar. Se a criação falhar, confira o primeiro evento com falha. Para 403 com assinatura, verifique `execute-api:Invoke`. Para 5xx, examine os logs da Lambda, as permissões dos modelos e a implantação do AppConfig. Retome com `python3 lab.py run` após corrigir a causa. Uma resposta perdida pode deixar um registro extra.

## Dicas para o exame

**Cascading** avalia uma primeira resposta. **Tiering** escolhe o modelo antes da geração. Se a questão pedir uma mudança de limiar sem reimplantar código, considere o AppConfig. Para classificação noturna sem prazo interativo, avalie a [inferência em lote](https://docs.aws.amazon.com/bedrock/latest/userguide/batch-inference.html) separadamente.

## Resumo

No chamado 07 valeu a pena chamar o Pro. No 06, pagamos duas vezes pela mesma decisão. A cascata 95 acertou os 12 casos, mas fez oito chamadas extras e levou mais tempo em média que o Pro isolado. Antes de adotá-la, use uma amostra inédita maior e meça quantas vezes o segundo modelo realmente corrige um erro.
