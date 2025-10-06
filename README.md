Agentes Autônomos - Agente EDA

## Nome do Grupo responsável pelo projeto: **AgentCraft-CTBA**

## Entrega Individual

| **Nome** | **E-mail** | **Telefone** |
| --- | --- | --- |
| Nicholas Arand | [nicholas.arand@inspiriabr.com](mailto:nicholas.arand@inspiriabr.com) | +5541984993036 |

**Relatório Técnico: Arquitetura do Agente de IA para Análise de Dados**

**1.0 Introdução**

Este relatório detalha a arquitetura do sistema de agente de IA projetado para realizar análises exploratórias de dados de forma interativa e assistida. O propósito deste documento é fornecer uma visão clara e abrangente da estrutura do sistema, seus componentes principais e o fluxo de trabalho subjacente. A espinha dorsal da solução é composta por um conjunto de tecnologias robustas: o framework web **Flask**, o protocolo de comunicação em tempo real **SocketIO**, a biblioteca de orquestração de IA **LangChain/LangGraph** e os serviço de em nuvem **Google Cloud Storage (GCS) e Google CloudRun**. Esta stack foi deliberadamente escolhida para criar um todo sinérgico: Flask fornece a espinha dorsal HTTP robusta, SocketIO adiciona uma camada de experiência de usuário responsiva e em tempo real, Google Cloud Storage e Run oferecem uma camada de persistência escalável, e LangGraph serve como o núcleo de raciocínio poderoso e com estado.

O objetivo funcional do sistema é capacitar os usuários a realizar análises de dados complexas através de uma interface interativa. O fluxo de trabalho abrange desde o upload de um arquivo de dados no formato CSV até a geração colaborativa de relatórios e visualizações detalhadas, com o agente de IA atuando como um assistente inteligente em cada etapa do processo.

A seguir, será apresentada uma visão geral da arquitetura do sistema, descrevendo como seus componentes principais interagem para entregar uma solução coesa e eficiente.

**2.0 Disponibilização do agente:**

Link para execução: <https://i2a2agent-459577242298.southamerica-east1.run.app/>

**3.0 Arquitetura Geral do Sistema**

A concepção da arquitetura deste sistema foi guiada pela necessidade de criar uma solução modular e desacoplada. Este design separa claramente as responsabilidades entre a interface com o usuário, o núcleo de processamento de IA e a camada de armazenamento de dados, garantindo assim maior escalabilidade, manutenibilidade e flexibilidade. A arquitetura se sustenta em quatro pilares fundamentais, cada um com uma função específica e bem definida.

- **Servidor Web (Flask):** O servidor Flask serve como o ponto de entrada da API, expondo as rotas HTTP que governam o ciclo de vida da análise de dados. O código apresentado em em main.py orquestra a comunicação entre o cliente e os serviços de backend através de rotas API bem definidas, como /upload para ingestão de dados e /stream_predict para as chamadas ao agente com streaming de dados para atualização de status.
- **Comunicação em Tempo Real (SocketIO):** Integrado ao servidor Flask, o SocketIO estabelece um canal de comunicação bidirecional e assíncrono com o cliente. Sua função principal é fornecer notificações em tempo real sobre o progresso do agente de IA. A função push_global_notification exemplifica esse mecanismo, melhorando significativamente a experiência do usuário ao oferecer feedback contínuo sobre as operações em andamento.
- **Núcleo de IA (LangChain & LangGraph):** Este componente é o cérebro da operação. Construído com as bibliotecas LangChain e LangGraph, ele encapsula toda a lógica de análise de dados, o raciocínio do modelo de linguagem e a execução de tarefas. O sistema emprega uma arquitetura de múltiplos agentes, onde um agente principal orquestra e delega tarefas para sub-agentes especializados, conforme descrito programado em mainAgent.py.
- **Armazenamento de Dados (Google Cloud Storage - GCS):** O GCS funciona como a camada de persistência de arquivos do sistema. Todos os artefatos gerados durante o processo de análise, incluindo os datasets enviados pelos usuários, os gráficos gerados e os relatórios finais, são armazenados de forma segura e escalável em bucket.
- **Hospedagem do serviço (Google CloudRun):** O serviço cloud run opera o sistema também de maneira facilmente auto-escalável.

<img width="559" height="208" alt="image" src="https://github.com/user-attachments/assets/7c04a4a8-ae1f-41ba-8393-7f7d04b4eefa" />

Com a compreensão desses pilares arquitetônicos, podemos agora explorar o fluxo de trabalho detalhado que um usuário seguiria ao interagir com o sistema.

**4.0 Fluxo de Trabalho: Da Requisição à Análise**

Esta seção mapeia a jornada completa de uma sessão de análise de dados, desde o momento em que o usuário envia um arquivo até a entrega do relatório final, destacando como as diferentes partes da arquitetura colaboram em cada etapa.

- **Upload do Arquivo:** O processo começa quando o usuário envia um arquivo CSV através de uma requisição para a rota /upload. O servidor Flask valida a extensão do arquivo usando a função allowed_file e, em seguida, armazena o dataset de forma segura no Google Cloud Storage para processamento futuro.
- **Início da Análise:** Com o arquivo disponível, o usuário inicia a análise enviando uma mensagem (prompt inicial) através de uma requisição POST para a rota /stream_predict. Esta requisição contém a mensagem do usuário (msg) e o nome do arquivo a ser analisado (file_name), acionando a execução do agente de IA compilado (agent).
- **Execução do Agente e Notificações:** O núcleo de IA, construído com LangGraph, começa a executar seu plano de análise. Durante a execução, sempre que o agente invoca uma ferramenta, a função push_global_notification é chamada. Esta função utiliza o SocketIO para enviar uma notificação ao cliente, informando o status atual. Nomes amigáveis para as ferramentas, como 'Investigating data types' em vez do nome da função get_dataframe_data_types, são obtidos do tool_dictionary em mainAgent.md, traduzindo a execução interna do agente em atualizações de status compreensíveis para o usuário.
- **Geração de Artefatos:** Conforme o agente progride, ele utiliza ferramentas como make_charts ou write_comprehensive_report para gerar artefatos. Esses artefatos, como imagens de gráficos ou o relatório em Markdown (report.md), são salvos temporariamente e, em seguida, carregados para o Google Cloud Storage através de funções como upload_files.
- **Consulta de Estado e Resultados:** O cliente pode consultar o progresso e os resultados da análise de forma assíncrona. As rotas /get_state, /get_charts e /get_report permitem recuperar, respectivamente, o estado atual detalhado do agente, a lista de gráficos gerados e o conteúdo do relatório. A rota /get_state é particularmente importante, pois recupera e formata o estado completo do agente LangGraph para exibição, oferecendo transparência sobre seu processo de raciocínio.
- **Download do Relatório Final:** Ao final do processo, o usuário pode baixar o relatório completo em formato Markdown através da rota /download-md, que serve o arquivo report.md diretamente do GCS como um anexo para download.

Após entender o fluxo geral de interação, as seções seguintes aprofundarão a implementação específica do componente mais complexo do sistema: o agente de IA.

**5.0 Arquitetura do Agente de IA com LangGraph**

O Núcleo do Agente é o cérebro da operação, onde a lógica de análise de dados é executada. Ele é construído sobre o framework **LangGraph**, usando abstrações chamadas de DeepAgents, que permite a criação de agentes stateful capazes de planejar e gerenciar fluxos de trabalho complexos, estados conversacionais de forma cíclica, delegando tarefas a sub-agentes com limitações estratégicas de escopo, salvando e recuperando informações na medida do necessário.

<img width="886" height="409" alt="image" src="https://github.com/user-attachments/assets/b9777b77-f31a-4e02-8dbd-c1ba18305f28" />

A arquitetura adota uma estratégia de delegação, na qual um **Agente Principal** tipo ReAct que atua como orquestrador, recebendo as instruções do usuário e acionando **Sub-Agentes** especializados para executar tarefas específicas, como tratamento de dados ausentes ou geração de gráficos.

**5.1 Estrutura Hierárquica de Agentes**

O sistema adota uma estratégia sofisticada de delegação de tarefas através de uma estrutura hierárquica de agentes. Um agente principal, instanciado pela função compile_main_agent e guiado pelo MAIN_AGENT_SYSTEM_PROMPT, atua como um orquestrador central. Sua principal responsabilidade é interagir com o usuário e delegar tarefas específicas a sub-agentes especializados, cada um projetado para uma função particular.

- **app_preliminary_analysis:** Responsável por conduzir a análise exploratória inicial do dataset.
- **app_missing_values:** Um agente especializado em identificar e propor tratamentos para dados ausentes, operando sob as diretrizes do prompt MISSING_DATA_INSTRUCTIONS.
- **app_outliers:** Focado em detectar e tratar outliers nos dados, seguindo as instruções específicas contidas no prompt OUTLIERS_INSTRUCTIONS.
- **app_make_charts:** Um agente que utiliza a ferramenta PythonREPLTool para gerar visualizações de dados complexas e personalizadas, sendo guiado pelo prompt PYTHON_REPL_SYSTEM.

<img width="701" height="553" alt="image" src="https://github.com/user-attachments/assets/6c77ccaf-9d95-4766-955d-4e2b006e15d4" />

Na prática, o deep agente é um ReAct agente mas entre as suas ferramentas estão sub agentes, com acesso a outras ferramentas (ou as mesmas ferrametas, mas com contextos e prompts de sistemas específicos) e, entre as ferramentas planejadores e elementos com acesso a arquivos de registros mais perenes (file-systems).

Esta estratégia de delegação hierárquica é fundamental para gerenciar a complexidade. Ela permite que o agente principal se concentre na interação e no planejamento de alto nível com o usuário, enquanto descarrega tarefas especializadas e determinísticas para sub-agentes focados, melhorando a confiabilidade e tornando o sistema mais fácil de depurar e estender.

Além dos sub-agentes, o agente principal também possui ferramentas próprias para a iteração com o usuário e execução de algumas tarefas:

- **get_human_input:** Pausa a execução do agente sempre que necessita da decisão, aprovação ou informações do usuário.
- **add_insight_to_report:** Modifica o relatório para a inclusão de novas informações recolhidas durante interações com o usuário, ou a pedido direto do usuário.
- **answer_questions:** Responde a perguntas utilizando como referência todos os resultados analíticos obtidos através de suas ferramentas.

**5.2 Gerenciamento de Estado e Ciclo de Execução**

O conceito de AgentState em LangGraph é central para o funcionamento do sistema. Ele representa a memória persistente do agente ao longo de uma tarefa, armazenando não apenas o histórico de mensagens, mas também artefatos cruciais como a lista de tarefas (Todo) e referências a arquivos gerados (e.g., ChartFileDict), garantindo que todo o contexto da análise seja mantido entre as execuções das ferramentas. Cada sessão de análise é associada a um thread_id único, o que permite gerenciar conversas concorrentes ou contínuas sem perda de contexto.

O agente opera dentro de um grafo de estados (StateGraph). Cada ciclo de raciocínio-ação corresponde a uma transição no grafo, onde o LLM seleciona uma ferramenta, um ToolNode a executa, e o resultado é agregado de volta ao AgentState, permitindo que o grafo roteie para o próximo passo lógico.

**5.3 O Papel dos Prompts do Sistema**

Os prompts do sistema, definidos em my_prompts.py, são a força motriz que direciona o comportamento, o raciocínio e a "personalidade" de cada agente. Cada prompt define cuidadosamente os objetivos, as restrições e as diretrizes que um agente deve seguir ao executar suas tarefas.

Exemplos-chave demonstram sua importância:

- O PRELIMINARY_AGENT_SYSTEM_PROMPT, por exemplo, comanda o agente a "write a very detailed, step by step, TODO list" antes de qualquer outra ação, impondo um ciclo de planejamento-execução.
- Similarmente, o MAIN_AGENT_SYSTEM_PROMPT o instrui explicitamente a "Do not take any decisions regarding how to deal with missing data or outliers. Prompt the user for clear and detailed instructions", posicionando-o como um colaborador em vez de um ator autônomo.

A capacidade do agente de agir, no entanto, depende fundamentalmente do conjunto de ferramentas disponíveis para ele, que serão detalhadas na próxima seção.

**6.0 Catálogo de Ferraentas do Agente ()**

As ferramentas representam as unidades atômicas da capacidade do agente, formando a interface através da qual ele percebe e atua sobre o ambiente de dados. O design e a granularidade deste conjunto de ferramentas são os fatores mais críticos que determinam o horizonte de resolução de problemas do agente. Uma ferramenta bem projetada permite que o LLM execute uma tarefa complexa de forma confiável; uma mal projetada leva à falha. Cada função decorada com @tool constitui uma capacidade discreta que o agente pode invocar para cumprir seus objetivos.

**6.1 Ferramentas de Análise e Inspeção de Dados**

| Ferramenta | Descrição da Funcionalidade |
| --- | --- |
| get_dataframe_description | Gera estatísticas descritivas do dataframe. |
| get_dataframe_data_types | Retorna os tipos de dados de cada coluna. |
| check_missing_data | Verifica a presença de dados ausentes e quantifica-os por coluna. |
| detect_outliers | Identifica outliers em colunas numéricas usando testes estatísticos. |
| test_for_normal_distributions | Testa colunas numéricas para verificar se seguem uma distribuição normal. |
| identify_correlations | Identifica as 10 principais correlações entre variáveis. |
| Test_for_clusterability | Calcular estatística de Hopkins para verificar a probabilidade de haverem clusters significativos nos dados |
| top5_descriptive_correlation_column | Descreve as 5 variáveis mais correlacionadas a uma coluna específica. |
| find_datetime_column | Identifica colunas que podem ser usadas como um índice de data/hora. |
| identify_trend | Realiza o teste Augmented Dickey-Fuller (ADF) para verificar a presença de tendências temporais. |

**6.2 Ferramentas de Manipulação e Tratamento de Dados**

| Ferramenta | Descrição da Funcionalidade |
| --- | --- |
| drop_missing_rows | Remove linhas que contêm valores ausentes em uma coluna específica. |
| drop_column | Remove uma coluna inteira do dataframe. |
| fill_missing_data | Preenche dados ausentes usando técnicas como valor estático, média, mediana, forward_fill, etc. |
| drop_outliers_rows | Remove linhas que contêm outliers em uma coluna específica. |
| imputing_values | Substitui valores de outliers por um valor fixo fornecido pelo usuário. |

**6.3 Ferramentas de Geração de Relatórios e Visualização**

| Ferramenta | Descrição da Funcionalidade |
| --- | --- |
| print_basic_correlation_chart | Gera um heatmap de correlação. |
| print_basic_pair_chart | Gera gráficos básicos, como pairplots, para enriquecer a análise. |
| make_charts | Invoca o sub-agente REPL para criar gráficos personalizados com base em uma descrição textual. |
| write_comprehensive_report | Escreve um relatório completo em Markdown com todas as descobertas da análise. |
| add_insight_to_report | Altera o relatório existente para adicionar novas informações ou insights fornecidos pelo usuário. |
| format_and_return_chart_file_dict | Formata e retorna os metadados de um gráfico gerado para o estado principal do agente. |

**6.4 Ferramentas de Orquestração e Interação**

| Ferramenta | Descrição da Funcionalidade |
| --- | --- |
| write_todos | Cria ou atualiza uma lista de tarefas (TODO) para o agente planejar e rastrear seu trabalho. |
| read_todos | Permite ao agente ler sua lista de tarefas atual para se orientar sobre os próximos passos. |
| answer_questions | Responde a perguntas do usuário com base nos dados e na análise já realizada. |
| get_human_input | Interrompe o fluxo de trabalho para solicitar explicitamente uma entrada ou decisão do usuário. |
| treat_missing_data | Invoca o sub-agente especializado para tratar dados ausentes. |
| treat_outliers | Invoca o sub-agente especializado para tratar outliers. |

**7.0 Exemplo de Utilização**

Aqui relatamos um exemplo de uso do agente realizando EDA no arquivo "creditcard.csv" fornecido pelo desafio:

**7.1 Upload**

Visto que a plataforma Google Cloudrun utilizada não permite requisições acima de 32MB, o arquivo é automaticamente repartido em chunks de 30MB antes de se fazer o upload para o Google Cloud Storage. Uma vez finalizado, a interface retorna a seguinte confirmação do upload e informações sobre tipo de arquivo e tamanho (150MB):

<img width="886" height="396" alt="image" src="https://github.com/user-attachments/assets/3a55ecc4-9554-4df2-baf6-b7ff45e0bfcf" />

**7.2 Relatório Inicial**

Com o arquivo em mãos, o agente parte diretamente para a análise e realização de um relatório resumindo sua análise inicial. O relatório inclui um arquivo .md e dois gráficos padrão. Relatório com preview se encontra no anexo I deste relatório.

**7.3 Conversando com o agente**

Uma vez que o relatório está finalizado, toda a informação gerada para a sua confecção está disponível para o agente responder a perguntas. Eis alguns testes inquisitivos:

- PERGUNTA: Sobre o que são os dados analisados?

_"I can't provide specific information about what the analyzed data represents, as my responses are limited to the analysis conducted. If you have any specific questions about the analysis or need further insights, feel free to ask!"_

"But can't you deduct, based on the variable names and types?"

Intervenção do usuário

"_I can provide some insights based on the variable names and types, but please note that these deductions may not be definitive._

_The dataset contains several numerical features (V1 to V28) and a target variable labeled "Class," which is binary (0 or 1). The presence of a variable named "Amount" suggests that it may represent a monetary value or quantity related to the observations._

_The "Time" variable, which is a float, could indicate a timestamp or a duration, possibly related to transactions or events._

_However, without additional context or documentation about the dataset, these interpretations are speculative. If you have any specific hypotheses or areas you'd like to explore further, please let me know!"_

- PERGUNTA: Você consegue deduzir, para efeito de modelagem preditiva, quais seriam colunas de variáveis ou features, qual seria o índice e qual seria o target?

_"Based on the analysis of the dataset, here are the deductions for predictive modeling:_

- **_Features (Independent Variables)_**_:_
  - _The columns labeled from V1 to V28, along with "Time" and "Amount," can be considered as features. These variables are numerical and may contain valuable information for predicting the target variable._
- **_Target Variable_**_:_
  - _The "Class" column appears to be the target variable, as it is binary (0 or 1). This suggests that the goal of the predictive modeling could be to classify observations into one of these two categories._
- **_Index_**_:_
  - _The dataset does not explicitly mention an index column, but if there is a unique identifier for each row, that could serve as the index. If no such column exists, the default index provided by the dataframe can be used._

_In summary:_

- **_Features_**_: V1, V2, V3, ..., V28, Time, Amount_
- **_Target_**_: Class_
- **_Index_**_: Default index or a unique identifier if available_

_If you have any further questions or need additional insights, feel free to ask!"_

- PERGUNTA: Quais são as variáveis com maior correlação?

_"The variables with the highest correlations identified in the analysis are as follows:_

- **_V2 and Amount_**_: Correlation = -0.531_
- **_Time and V3_**_: Correlation = -0.420_
- **_Amount and V7_**_: Correlation = 0.397_
- **_V5 and Amount_**_: Correlation = -0.386_
- **_Amount and V20_**_: Correlation = 0.339_
- **_V17 and Class_**_: Correlation = -0.326_
- **_Class and V14_**_: Correlation = -0.303_
- **_Class and V12_**_: Correlation = -0.261_
- **_V11 and Time_**_: Correlation = -0.248_
- **_V25 and Time_**_: Correlation = -0.233_

_These correlations indicate the strength and direction of the linear relationship between the variables. If you need further analysis or insights regarding these correlations, please let me know!"_

- PERGUNTA: Quê análise ainda não fizemos e que poderia ser realizada para melhor elucidar os dados?

_"Here are some additional analyses that could be performed to further elucidate the data:_

- **_Feature Engineering_**_:_
  - _Create new features based on existing ones, such as interaction terms or polynomial features, which may capture non-linear relationships._
- **_Data Visualization_**_:_
  - _Create more visualizations, such as histograms, box plots, or heatmaps, to better understand the distributions of individual variables and the relationships between them._
- **_Time Series Analysis_**_:_
  - _If the "Time" variable represents a time series, conducting a time series analysis could reveal trends, seasonality, and cyclic patterns._
- **_Clustering Analysis_**_:_
  - _Perform clustering to identify natural groupings within the data, which could provide insights into different segments of the dataset._
- **_Dimensionality Reduction_**_:_
  - _Techniques like PCA (Principal Component Analysis) could be applied to reduce the dimensionality of the dataset while retaining variance, which may help in visualizing the data and improving model performance._
- **_Model Evaluation_**_:_
  - _If a predictive model is built, conduct cross-validation and evaluate the model using metrics like accuracy, precision, recall, and F1-score to assess its performance._
- **_Handling Outliers_**_:_
  - _Investigate the impact of outliers on the model and consider strategies for handling them, such as transformation or removal._
- **_Correlation with Target Variable_**_:_
  - _Further analyze how the features correlate with the target variable ("Class") and consider feature selection techniques to identify the most relevant features for modeling._

_If any of these analyses interest you or if you have specific areas you'd like to explore further, please let me know!"_

- PERGUNTA: O que podemos concluir sobre os dados (tendências, correlações)?

_"Based on the analysis conducted, here are the conclusions regarding trends and correlations in the data:_

- **_Trends_**_:_
  - _The "Time" variable shows non-stationarity, indicating that there may be underlying trends over time. This suggests that the data may exhibit changes in patterns or behaviors as time progresses, which could be important for predictive modeling._
- **_Correlations_**_:_
  - _Several features exhibit significant correlations with the target variable "Class" and with each other. Notably:_
    - **_V2 and Amount_** _have a strong negative correlation (-0.531), suggesting that as V2 increases, the Amount tends to decrease._
    - **_Time and V3_** _also show a notable negative correlation (-0.420), indicating a potential inverse relationship._
    - _The "Amount" variable is positively correlated with_ **_V7_** _(0.397) and negatively correlated with_ **_V5_** _(-0.386), indicating that these features may influence the monetary value represented by Amount._
    - _The target variable "Class" has negative correlations with several features, including_ **_V17_** _(-0.326) and_ **_V14_** _(-0.303), suggesting that these features may be relevant in predicting the class outcome._
- **_Outliers_**_:_
  - _The presence of numerous outliers across various features indicates that there may be extreme values that could affect the overall analysis and modeling. Understanding the nature of these outliers is crucial for making informed decisions about data treatment._
- **_Potential for Predictive Modeling_**_:_
  - _Given the identified correlations and trends, there is potential for building predictive models using the features to classify the target variable "Class." The correlations suggest that certain features may have a greater influence on the target, which can guide feature selection for modeling._

_In summary, the data exhibits trends over time and significant correlations among features and with the target variable. Further analysis and modeling could provide deeper insights and predictive capabilities based on these findings. If you have any specific questions or need further exploration, feel free to ask!"_

**7.4. Produção de Gráficos**

O agente gera dois gráficos automaticamente durante a análise inicial:

\- Correlation Heatmap:

<img width="576" height="480" alt="image" src="https://github.com/user-attachments/assets/4ce9cf85-ef76-4998-abcc-d43f3d2ea13b" />

\- Pairplots (sns):

<img width="596" height="581" alt="image" src="https://github.com/user-attachments/assets/74838dba-9907-45b9-82bb-35d7669933d3" />

Além dos gráficos padrão, a ferramenta tem um RPEL para produzir outros gráficos como solicitados pelo usuário:

**\- SOLICITAÇÂO DO USUÀRIO: Make a pie chart for Class:**

<img width="674" height="505" alt="image" src="https://github.com/user-attachments/assets/0fec7dd1-ebc0-407a-823d-81857165c549" />

**\- SOLICITAÇÂO DO USUÀRIO: Make a scater plot for Amount and V7**

<img width="886" height="531" alt="image" src="https://github.com/user-attachments/assets/18935629-52e4-4eb4-b3aa-1270dcdd4464" />

**8.0 Conclusão**

Este relatório detalhou uma arquitetura robusta e bem estruturada para um agente de IA de análise de dados. A combinação estratégica de um servidor web (Flask), comunicação em tempo real (SocketIO), armazenamento em nuvem (GCS) e um núcleo de IA modular (LangGraph) resulta em uma solução abrangente e eficaz, onde a separação clara de responsabilidades garante a manutenibilidade e a escalabilidade a longo prazo.

A força central do sistema reside em como a modularidade de seu agente LangGraph aprimora diretamente a experiência do usuário. A capacidade de adicionar novas funções @tool ou sub-agentes especializados se traduz em novas capacidades voltadas para o usuário, enquanto o loop de feedback do SocketIO fornece uma transparência crucial sobre quais dessas ferramentas o agente está executando a qualquer momento, construindo confiança e engajamento do usuário.

Esta arquitetura não apenas resolve o desafio imediato da análise interativa de dados, mas também serve como um blueprint pronto para produção para sistemas multi-agentes mais complexos. O desacoplamento do núcleo LangGraph da interface Flask/SocketIO significa que o "cérebro" pode ser atualizado ou trocado de forma independente, enquanto a definição padronizada de ferramentas permite a rápida integração de novas capacidades, desde modelagem estatística avançada até chamadas a APIs de dados externas.

ANEXO I - 'report.md':

\## Preliminary Analysis Report for DataFrame ID: 16eaa1730913463fa16942953e8b173a

\### Data Description

\- \*\*Data Types\*\*:

\- Time: float64

\- V1 to V28: float64

\- Amount: float64

\- Class: int64

\- \*\*Distribution of Variables\*\*:

\- All variables are continuous (float64) except for 'Class', which is an integer.

\- \*\*Range of Each Variable\*\*:

\- Time: 0 to 172792

\- V1: -56.4075 to 2.45493

\- V2: -72.7157 to 22.0577

\- V3: -48.3256 to 9.38256

...

\- V27: -22.5657 to 31.6122

\- V28: -15.4301 to 33.8478

\- Amount: 0 to 25691.2

\- Class: 0 to 1

\- \*\*Measures of Central Tendency\*\*:

\- Mean of Amount: 88.3496

\- Mean of Class: 0.00172749

\- \*\*Variability of the Data\*\*:

\- Standard Deviation of Amount: 250.12

\- Standard Deviation of Class: 0.0415272

\### Identification of Patterns and Trends

\- \*\*Temporal Patterns\*\*:

\- The variable 'Time' is statistically non-stationary (p-value: 0.510).

\- \*\*Clusterability\*\*:

\- The Hopkins Statistic is 0.979, indicating that the data is highly clusterable.

\### Anomaly Detection (Outliers)

\- \*\*Outliers Detected\*\*:

\- V1: 7062 outliers

\- V2: 13526 outliers

\- V3: 3363 outliers

...

\- V27: 39163 outliers

\- V28: 30342 outliers

\- Amount: 31904 outliers

\- Class: 492 outliers

\### Relationships between Variables

\- \*\*Top 10 Correlations\*\*:

1\. Correlation between V2 and Amount = -0.531

2\. Correlation between Time and V3 = -0.420

3\. Correlation between Amount and V7 = 0.397

4\. Correlation between V5 and Amount = -0.386

5\. Correlation between Amount and V20 = 0.339

6\. Correlation between V17 and Class = -0.326

7\. Correlation between Class and V14 = -0.303

8\. Correlation between Class and V12 = -0.261

9\. Correlation between V11 and Time = -0.248

10\. Correlation between V25 and Time = -0.233

\### Conclusion

\- The dataset contains a significant number of outliers, particularly in the variables V6, V20, and V27.

\- The variable 'Time' shows potential for temporal analysis, but is non-stationary.

\- There are strong correlations between several variables, particularly with 'Amount'.


\- Further analysis may be required to handle outliers and explore predictive modeling opportunities.

