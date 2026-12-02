# AI-USAGE.md — Squad Grupo 01 (Leitos SUS-DF)

Registro de uso de assistentes e agentes de IA no Projeto Integrado.

Este arquivo cumpre a [Política de Uso de IA](https://unb-bd2.github.io/PlanoEnsino/uso-de-ia/)
da disciplina. Ele não é confissão nem formalidade: é o mesmo tipo de registro
que um ADR faz para decisões de arquitetura.

**Duas regras de forma.** Escreva **no momento do uso**, não na véspera da
Entrega — registro reconstruído de memória sai impreciso, e imprecisão aqui é o
que a política pune. E versione junto com o código: uma entrada por commit
relevante é melhor que um resumo mensal.

**Não precisa registrar** autocompletar de editor, correção ortográfica ou
tradução. Registre o que produziu artefato ou mudou uma decisão.

---

## Entradas

### 2026-10-07 — Remoção do código do tema anterior (GuiaOrientador/CAPES)

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `src/` (API FastAPI, modelos ORM, pipeline CAPES e embeddings),
  `frontend/`, `scripts/`, `tests/test_capes.py`, `db/init/`, migração
  `20260930_0001`, ADR 0001 da CAPES; ajustes em `docker-compose.yml`,
  `Dockerfile`, `requirements.txt`, `.env.example`, `alembic/env.py` e `mkdocs.yml`.
- **O que foi pedido:** levantar o que do repositório servia ao novo tema e,
  depois, remover o que não servia mais.
- **O que foi aproveitado:** a remoção inteira e o diagnóstico. Ficaram o Alembic
  (que resolveu a pendência da ferramenta de migração), a ordem
  postgres → migrate → loader do Compose, o MkDocs e o workflow do Pages.
  Redis, SeaweedFS, API e dependências de IA (OpenAI, LangChain, pgvector) saíram.
  Os textos de documentação do tema antigo foram mantidos de propósito: estão
  com outra pessoa da Squad.
- **Como foi verificado:** busca por referências aos módulos apagados (nenhum
  import quebrado) e `docker compose config` sem erro. O commit da limpeza foi
  revisado e feito à mão (`ab25d3f`).
- **Quem revisou:** Cairo Florenço.

### 2026-10-07 — Região de saúde dos hospitais do DF (`estabelecimento_regiao_saude_df.csv`)

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `dados/referencia/estabelecimento_regiao_saude_df.csv` e tabela
  `estabelecimento_regiao_df` (migração `0002`).
- **O que foi pedido:** medir os arquivos reais antes de modelar. A medição
  mostrou que no DF todo hospital e todo paciente têm o mesmo município (530010)
  e que o campo `REGSAUDE` do CNES é texto livre e quase sempre vazio, então não
  há como derivar a região de saúde das fontes. Das alternativas levantadas
  (tabela curada, CEP, mudar a pergunta), a Squad escolheu a tabela curada.
- **O que foi aproveitado:** a tabela com 56 estabelecimentos. Nome e bairro
  vêm da API pública do CNES (`apidadosabertos.saude.gov.br`). A região
  administrativa foi atribuída pelo assistente a partir do bairro e do endereço,
  e a região de saúde segue a composição da SES-DF, com os códigos do DATASUS
  (`df_regsaud.cnv`, 53002–53008). Dois casos ficaram marcados como incertos na
  coluna `observacao` (Setor Policial Sul e Núcleo Rural Alexandre Gusmão).
  Três hospitais de campanha da COVID-19 (Gama, Autódromo e Ceilândia) só
  apareceram na carga completa e foram acrescentados depois.
- **Como foi verificado:** a quantidade de regiões administrativas por região
  bateu com a quantidade de códigos de cada região no `df_regsaud.cnv`. Na carga
  completa, o loader avisa os CNES do DF sem região; depois do acréscimo dos três
  hospitais de campanha, o aviso deixou de aparecer.
  **Pendente:** conferir a atribuição contra a lista oficial da SES-DF.
  Hospitais de referência distrital (HBDF, HMIB, HCB, HUB, ICTDF) estão
  classificados só pela localização, o que infla a Região Central; isso será
  tratado na análise.
- **Quem revisou:** Cairo Florenço.

### 2026-10-07 — Banco de origem, migrações e loader

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `docker-compose.yml`, `Dockerfile`, `alembic/versions/0001`–`0006`,
  `loader/`, `dados/amostra/`, `requirements.txt`.
- **O que foi pedido:** implementar o banco insert-only versionado por
  competência e a carga reprodutível de SIH/SUS (RD) e CNES (ST, LT) para DF e
  GO, conforme o plano da E1.
- **O que foi aproveitado:** tudo, com estas mudanças em relação ao plano,
  todas motivadas por medição dos arquivos reais:
  - a chave `(n_aih, competencia)` do plano não é única. AIHs de longa
    permanência (`IDENT=5`) aparecem mais de uma vez por competência; a chave
    passou a incluir `dt_saida`. Nesses registros `DT_INTER` é a data da
    internação original (há casos de 2008);
  - a chave de leito usa `CODLEITO`, não `TP_LEITO`;
  - campos identificadores (NASC, CEP, CPF_AUT, GESTOR_CPF) não são gravados;
  - CIDs ausentes do `cid10.dbf` do DATASUS (N18.2–N18.5 e U04/U09/U10) ficam
    rejeitados e contados em `carga_rejeicao`, por decisão da Squad.
    O assistente errou o parser dos arquivos `.cnv` na primeira versão (nenhuma
    região era reconhecida); o erro apareceu na primeira execução e foi corrigido.
- **Como foi verificado:** `docker compose up --build` numa cópia limpa do
  repositório, sem `.env`: as 6 migrações rodaram em ordem e a amostra carregou.
  `UPDATE` e `DELETE` foram recusados pelo trigger. Uma segunda execução ignorou
  todos os arquivos (idempotência por sha256). A carga completa (DF+GO,
  01/2021–07/2026, 406 arquivos) terminou sem falhas em 14 min 20 s, com
  3.669.874 internações, 240.132 linhas de leito, 30.919 versões de
  estabelecimento e 145 rejeições (0,004%).
- **Quem revisou:** Cairo Florenço.

### 2026-10-07 — Testes automatizados do loader

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `tests/test_dbf.py`, `tests/test_referencias.py`,
  `tests/test_sih.py`; a validação de internações foi extraída para a função
  `converter` em `loader/sih.py` para poder ser testada sem banco.
- **O que foi pedido:** testes para as partes mais frágeis do loader.
- **O que foi aproveitado:** os 11 testes. Eles cobrem o leitor de DBF (inclusive
  o cabeçalho com `0x00` do CNES-ST e registros apagados), o parser de `.cnv`
  (com o caso que causou o erro de região), a interpretação dos nomes de
  arquivo, um registro de internação válido, longa permanência com data antiga,
  oito motivos de rejeição e a remoção de NASC/CEP dos registros rejeitados.
- **Como foi verificado:** `python -m unittest` no `python:3.11-slim` e dentro
  da imagem do loader (`docker compose run --rm loader python -m unittest`):
  11 testes, todos passando. Os casos de teste usam valores observados nos
  arquivos reais (CID N18.5, `DT_INTER` de 2008, `DIAG_SECUN` "0000").
- **Quem revisou:** Cairo Florenço.

### 2026-10-07 — Consultas de caracterização da carga e de histórico da origem

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `sql/caracterizacao/` (volume, escrita, represamento, consultas de
  leitura L1–L6 e `executar.sh`) e `sql/historico/` (consultas H1–H4 e
  `executar.sh`), com os resultados de 2026-10-07 em `resultados/`.
- **O que foi pedido:** consultas que medem volume, escrita, leitura e defasagem da origem.
  E também, consultas que só são possíveis porque a origem guarda histórico.
- **O que foi aproveitado:** todas as consultas e os dois scripts. As consultas
  de leitura foram escolhidas pelo assistente a partir das perguntas que a
  plataforma deve responder (pontual por hospital, leitos por região, causas,
  ocupação semanal, permanência e custo, internação fora da UF). Duas correções
  foram feitas depois da primeira execução: a L4 cortava a última semana de
  2024 (que entra em 2025) e misturava a região "Central" de GO com a "Central"
  do DF; a H1 tinha um erro de SQL (`ORDER BY` com apelido de coluna dentro de
  expressão).
- **Como foi verificado:** os dois scripts rodaram sobre a carga completa
  (3,67 milhões de internações) e os resultados foram conferidos contra números
  já conhecidos. As contagens por fonte batem com a tabela `carga`, e o
  represamento medido na H3 (76,5% das saídas de jan/2025 do DF conhecidas na
  primeira competência) é coerente com o da `03_represamento` (65% no mesmo
  mês, 99,5% em até 3 meses). Os tempos vêm de `EXPLAIN (ANALYZE, BUFFERS)`,
  3 execuções por consulta, com máquina e configuração do PostgreSQL gravadas
  no cabeçalho do resultado.
  **Ressalvas que o texto da E1 precisa carregar:** a ocupação semanal da L4 é
  uma estimativa bruta (leito cadastrado não é leito operando, internação de
  zero dia não conta paciente-dia, hospitais de referência distrital caem na
  Região Central); na H2, 2021 é ano de pandemia e infla o crescimento das
  internações; na H4, parte das versões de cadastro é ruído da própria fonte
  (799 versões numa só competência, 12/2022, e 38 estabelecimentos com
  cadastro que vai e volta).
- **Quem revisou:** Cairo Florenço.

### 2026-10-13 — Verificações de qualidade dos dados carregados

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `loader/qualidade.py`, `loader/__main__.py`,
  `tests/test_qualidade.py`, `docs/e1/03-carga-reprodutivel.md` e `README.md`
  (commit `fb8af72`).
- **O que foi pedido:** verificações sobre os dados já carregados, para
  fortalecer o critério de qualidade e testes de dados.
- **O que foi aproveitado:** as 13 verificações (6 de erro, 7 de alerta) e a
  integração no fim do loader, que termina com código 1 se houver erro. As
  regras foram escolhidas depois de medir cada uma sobre a carga completa, para
  separar o que é erro de carga do que é característica da fonte. O aviso de
  "hospital do DF sem região" que ficava no resumo do loader virou a
  verificação Q06. A primeira versão da Q10 levava 2 min 18 s; foi reescrita
  (agregação por hospital e mês antes do cruzamento) e passou a menos de 1 s.
- **Como foi verificado:** sobre a carga completa, 12 verificações sem
  violação e 1 alerta esperado (7.253 internações com valor zero), em 12 s.
  Num ambiente limpo com a amostra, `docker compose up` rodou as verificações
  e o loader terminou com código 0. Com uma carga marcada como falhou inserida
  de propósito num banco descartável, a Q01 acusou o erro e o comando terminou
  com código 1. Três testes novos protegem a lista de verificações (14 testes
  no total, todos passando).
- **Quem revisou:** Cairo Florenço.

### 2026-10-13 — Remoção de nomes do tema antigo na configuração

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `pyproject.toml`, `alembic.ini`, `.github/workflows/pages.yml`,
  `.gitignore` (commit `a0f3dbf`); troca do repositório oficial para
  `Luckx98/GuiaTCC-UnB` nos links de README, docs e `mkdocs.yml` (depois
  renomeado para `Luckx98/Leitos-SUS-DF`).
- **O que foi pedido:** tirar da configuração os restos do tema
  GuiaOrientador/CAPES e atualizar o endereço do repositório depois da troca
  de dono.
- **O que foi aproveitado:** tudo. O `pyproject.toml` passou a declarar Python
  3.11, alinhado com a imagem Docker; o workflow do Pages deixou de publicar a
  partir da branch antiga `entrega-1`.
- **Como foi verificado:** migração rodada no banco existente (nada a aplicar),
  14 testes passando, `pyproject.toml` e workflow lidos sem erro pelos
  leitores de TOML e YAML, e busca pelos termos do tema antigo sem ocorrências
  fora do nome do repositório.
- **Quem revisou:** Cairo Florenço.

### 2026-10-19 — Correção de `lakehouse/reconciliar.py`

- **Ferramenta:** Claude Code (modelo Claude Opus 5), extensão do VS Code.
- **Onde:** `lakehouse/reconciliar.py` (commit `96073e7`).
- **O que foi pedido:** a reconciliação final de `scripts/medir_ingestao.sh`
  travava sobre a carga completa (3,67 milhões de internações); corrigir e
  validar na mesma escala.
- **O que foi aproveitado:** a reescrita completa da função que contava e
  deduplicava as chaves. A versão antiga convertia as colunas de chave em
  `set()`/`Counter()` do Python — 3,67 milhões de tuplas, a causa provável da
  travada. A nova registra o Arrow da varredura no DuckDB e agrega lá (`count`,
  `count(DISTINCT (chave))`, `avg(epoch(...))` para a latência), sem nenhuma
  chave virando objeto Python.
- **Como foi verificado:** em ambiente isolado (cópia da pasta,
  `COMPOSE_PROJECT_NAME` próprio, portas trocadas), primeiro com a amostra (5
  tabelas × 2 caminhos, ok), depois com a carga completa DF+GO 2021→08/2026
  (3.734.853 internações): a reconciliação rodou em 8 s com pico de 83 MB,
  contra a travada de antes. Um erro de rede transitório do SeaweedFS durante
  a exportação do lote causou uma divergência real nessa rodada — o
  `reconciliar` apontou `DIVERGE` corretamente em vez de travar; refeito o
  lote, a reconciliação ficou limpa. Os 35 testes do loader e do lakehouse
  continuam passando.
- **Quem revisou:** Cairo Florenço.

### 2026-10-19 — ADR 0002, mecanismo de ingestão e Iceberg × Delta

- **Ferramenta:** Claude Code (modelo Claude Opus 5), extensão do VS Code.
- **Onde:** `docker-compose.yml` (`mem_limit` do `cdc`), `lakehouse/cdc.py`
  (filtro de `chaves_ja_gravadas`), `docs/adr/0002-lote-incremental-e-cdc-sobre-iceberg.md`,
  `mkdocs.yml`, `medicoes/e2/iceberg_delta_2026-10-19.txt`,
  `medicoes/e2/semantica_2026-10-19.txt` (commit `31efe6a`).
- **O que foi pedido:** tentar reduzir a memória do consumidor de CDC durante o
  snapshot da carga completa (pico medido em 998 MiB de 1.024), rodar o
  experimento Iceberg × Delta e escrever o ADR do mecanismo
  de ingestão.
- **O que foi aproveitado:** o experimento Iceberg × Delta por completo —
  Iceberg ganha por escrita, tamanho, leitura e, decisivamente, por evolução
  de partição (0,01 s só metadado contra 0,42 s reescrevendo a tabela inteira
  no Delta). O ADR 0002, no formato do ADR 0001. O filtro mais estreito em
  `chaves_ja_gravadas` (`In()` nas datas exatas do lote, em vez de um
  intervalo min-máx) foi mantido por ser estritamente igual ou melhor que o
  anterior.
- **O que não foi aproveitado:** reduzir `CDC_LINHAS_POR_LOTE` de 50.000 para
  20.000 não mudou o pico de memória (1.022 de 1.024 MiB) e foi revertido.
  Subir o `mem_limit` do `cdc` para 1.536m também não resolveu — o pico voltou
  a colar no limite novo (1.534,98 MiB), confirmando que o consumidor cresce
  até perto de qualquer limite dado, não um custo fixo. A causa mais provável
  (acúmulo de metadado do Iceberg ao longo de várias dezenas de commits num
  único snapshot) não foi perfilada; ficou documentada como limitação
  conhecida e gatilho de revisão no próprio ADR, em vez de uma correção.
  `snapshot.mode=no_data` do Debezium foi considerado e descartado: o `cdc`
  não espera o `loader` no Compose, então parte do histórico ficaria fora de
  `cdc.*` para sempre, quebrando a demonstração simples do perfil `e2`.
- **Como foi verificado:** quatro rodadas completas em ambiente isolado
  (carga completa DF+GO, cada uma ~11 min de carga + o snapshot do CDC),
  amostrando a memória do container `cdc` a cada 5 s. `docker compose build`
  e os 35 testes passando depois de cada mudança de código.
- **Quem revisou:** Cairo Florenço.

### 2026-11-04 — Camada analítica da E3

- **Ferramenta:** Cursor, modelo Grok 4.7.
- **Onde:** `transformacao/` (projeto dbt, publicação, planos e medição),
  `orquestracao/` (Dagster, retry e backfill), `painel/app.py`, `sql/e3/`,
  `scripts/demo_retry.sh`, `scripts/demo_backfill.sh`, `scripts/opcao_nula.sh`,
  perfil `e3` em `docker-compose.yml`, `Dockerfile`, `requirements.txt`,
  `docs/e3/`, `docs/adr/0003-estrela-semanal-sobre-dbt.md`, `RELEASE-e3.md`,
  `docs/diario/2026-11-04.md`, `mkdocs.yml`, `README.md`, `docs/index.md`,
  `medicoes/e3/granularidade_2026-11-04.txt`.
- **O que foi pedido:** implementar a E3 conforme o plano da camada analítica:
  estrela sobre `lote.*`, testes de domínio, medição dos grãos e da opção nula,
  Dagster com retry e backfill, `EXPLAIN (ANALYZE, BUFFERS)`, SLA de 24 horas,
  painel da pergunta da E1 e a documentação da entrega.
- **O que foi aproveitado:** o projeto dbt em três camadas, a dimensão de
  estabelecimento em variação lenta tipo 2 ligada pelo mês da saída, os testes
  singulares, a publicação no schema `consumo`, o grafo do Dagster, o painel
  Streamlit e os textos de `docs/e3`, do ADR 0003 e da release. O paciente-dia
  ficou como view: a pergunta lê a semana, e a L4 na origem já custa 6,4 s
  para um ano.
- **O que não foi aproveitado:** persistir o grão paciente-dia no consumo.
  No recorte de verificação (20 AIHs) a leitura do mart semanal foi mais barata
  (0,14 ms contra 1,29 ms) e a resposta não muda.
- **Como foi verificado:** `dbt build` no DuckDB 1.5.6 com Python 3.12, sobre
  20 AIHs sintéticas: 77 passos sem erro, duas vigências do mesmo CNES (gestão
  M até fevereiro, gestão E a partir de março), ocupação 1,1429 na semana de
  06/01/2025 e capítulo 10 com parcela 1. Um segundo build só do ano 2025 saiu
  com código 0. `docker compose --profile e3 config` tinha sido validado antes
  do daemon cair. O socket do Docker não existia nesta sessão
  (`~/.docker/run/docker.sock` ausente; o Desktop pede senha de administrador),
  então o perfil não subiu: o tempo da opção nula no Postgres, os planos
  `EXPLAIN` e o painel no navegador ficaram para `docker compose --profile e3 up --build`.
- **Quem revisou:** ainda não. A entrada é desta sessão; outro integrante ainda
  não leu o diff.

### 2026-11-11 — Série do warehouse e experimento pgvector

- **Ferramenta:** Cursor, modelo Grok 4.7.
- **Onde:** `loader/cnes.py`, `loader/versoes.py`, `loader/repor_versoes.py`,
  `tests/test_cnes_versao.py`, `docs/adr/0003-estrela-semanal-sobre-dbt.md`,
  `docs/adr/0004-cosseno-nao-e-o-limiar.md`, `docs/e3/05-consulta-otimizada.md`,
  `docs/e3/08-banco-vetorial.md`, `docs/diario/2026-11-11.md`, `RELEASE-e3.md`,
  `README.md`, `medicoes/e3/` (planos, granularidade da série e `vetor_2026-11-11.txt`).
- **O que foi pedido:** fechar o Data Warehouse com a evidência medida
  (EXPLAIN, opção nula, retry, backfill e, se a máquina aguentasse, a série
  completa) e começar o banco vetorial como experimento: pgvector sobre as
  frases do mart, cosseno comparado ao limiar de 85%, ADR 0004. Sem chatbot,
  sem RAG e sem ampliar o painel.
- **O que foi aproveitado:** a medição da amostra e da série no perfil `e3`,
  a correção do loader que descartava versão anterior quando a amostra de
  01/2025 já tinha gravado uma posterior (`python -m loader.repor_versoes`,
  7.623 versões), e o experimento que gravou 7.500 frases. Os três top-5
  tiveram 0 semanas acima de 85%.
- **O que não foi aproveitado:** trocar o painel por busca semântica, subir
  Qdrant ou um modelo por API, e reabrir o CDC no perfil `e3`. O índice de
  `(cnes, dt_saida)` não foi forçado: na série a varredura paralela foi mais
  rápida, e o plano gravado é o que o Postgres escolheu.
- **Como foi verificado:** `python3 -m unittest tests.test_cnes_versao`;
  `dbt build` com `MODO=completo`, 77 passos em 21,4 s; publicação de
  3.796.467 internações e 7.500 semanas; `scripts/demo_vetor.sh` gerou
  `medicoes/e3/vetor_2026-11-11.txt`.
- **Quem revisou:** ainda não. A entrada é desta sessão; outro integrante ainda
  não leu o diff.

### 2026-12-01 — Controle de acesso da E4 (privilégio mínimo, RLS e recorte de coluna)

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `alembic/versions/0009_controle_de_acesso.py`, `transformacao/publicar.py`,
  `governanca/demo_acesso.py`, `scripts/demo_acesso.sh`, `docker-compose.yml`,
  `Dockerfile`, `.env.example`, `docs/e4/`, `mkdocs.yml`, `README.md`,
  `medicoes/e4/`.
- **O que foi pedido:** avaliar o repositório contra as entregas E1–E4 e, em
  seguida, implementar o item de controle de acesso da E4.
- **O que foi aproveitado:** papéis `painel_leitor`, `gestor_regional`/`gestor_central`
  e `analista`; RLS por região de saúde nos quatro agregados de `consumo`;
  `GRANT` por coluna em `fato_internacao` sem `n_aih` e `municipio_residencia`;
  revogação de `CONNECT` e `USAGE` concedidos a `PUBLIC`; a função
  `acesso.aplicar_politicas()`, chamada no fim de toda publicação, porque o
  `publicar` recria as tabelas e o `GRANT` morre com elas; painel conectando
  como `painel_leitor`. No teste do backfill apareceu um erro do PR #10:
  `filtrar_anos('semana')` era ambíguo em `ocupacao_semana_estabelecimento`
  e quebrava o `dbt build` sempre que havia filtro de ano; passou a
  `filtrar_anos('s.semana')`.
- **O que não foi aproveitado:** `ALTER DEFAULT PRIVILEGES`, que daria leitura
  à tabela recém-criada antes de a RLS ser ligada; tirar o superusuário do
  loader, do lote e do dbt (fica como limite conhecido em `docs/e4/01-controle-de-acesso.md`).
- **Como foi verificado:** perfil `e3` subido do zero, em volumes novos, na
  amostra; `scripts/demo_acesso.sh` conecta com cada login e confere leitura e
  negação; saída em `medicoes/e4/`.
- **Quem revisou:** ainda não. Outro integrante precisa ler o diff.

### 2026-12-02 — Análise de LGPD da E4 (inventário, retenção, descarte e supressão)

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `docs/e4/02-lgpd.md`, `alembic/versions/0010_lgpd.py`,
  `governanca/retencao.py`, `governanca/descarte.py`,
  `governanca/medir_reidentificacao.py`, `loader/cnes.py`, `loader/__main__.py`,
  `lakehouse/brutos.py`, `orquestracao/definicoes.py`, `docker-compose.yml`,
  `transformacao/macros/supressao.sql`, marts de causa, `int_paciente_dia`,
  `transformacao/tests/teste_supressao_celulas_pequenas.sql`, `tests/test_lgpd.py`,
  `README.md`, `docs/dicionario-de-dados.md`, `medicoes/e4/`.
- **O que foi pedido:** fazer o item de LGPD da E4: dado pessoal identificado,
  base legal, retenção e descarte.
- **O que foi aproveitado:** a medição de reidentificação por camada (o
  arquivo bruto versionado tem nascimento e CEP em 100% das linhas; 70,8% das
  AIHs únicas por nascimento, sexo e CEP); o inventário por camada; a base legal
  (art. 11, II, "c" e art. 13 no projeto acadêmico; art. 11, II, "b" na
  operação pela SES-DF); a retenção (bruto 6 meses, microdado 5 anos completos
  mais o corrente); o descarte em origem, lakehouse (com expiração de snapshots
  e remoção física dos Parquet e manifestos), bruto e consumo, registrado em
  `lgpd.descarte`; a rotina mensal do bruto no Dagster; a supressão de células
  de causa com menos de 5 internações; a retirada do CPF de pessoa física das
  rejeições do CNES.
- **O que não foi aproveitado:** agendar o descarte do microdado (fica manual,
  com simulação, por ser irreversível); confiar no `dbt build` para limpar o
  consumo — no teste o build falhou com o mart vazio e o fato antigo ficou,
  então o descarte passou a apagar `consumo.fato_internacao` direto. A primeira
  versão do loader pulava todo RD anterior ao corte do bruto, o que impediria
  uma carga completa do zero; passou a pular só o RD já carregado.
- **Como foi verificado:** perfil `e3` subido do zero, em volumes novos, na
  amostra: `dbt build` com 102 passos; 47 testes unitários; descarte simulado e
  executado (origem, `lote.internacao` e `consumo.fato_internacao` de 20.995
  para 0 linhas, 10 Parquet antigos apagados, bucket vazio); loader e lote
  rodados de novo sem trazer o RD de volta; job `descarte_bruto` do Dagster;
  painel sem erro com o grupo suprimido; controle de acesso 17 de 17.
- **Quem revisou:** ainda não. A base legal e a decisão sobre a amostra no git
  precisam de revisão da Squad.

### 2026-12-02 — Amostra sem identificadores e fato generalizado do analista (LGPD)

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `governanca/gerar_amostra.py`, `dados/amostra/` (`RDDF2501.dbf` e
  `STDF2501.dbf` no lugar dos `.dbc` originais), `loader/dbf.py`, `loader/sih.py`,
  `loader/cnes.py`, `loader/__main__.py`, `lakehouse/brutos.py`, `governanca/retencao.py`,
  `transformacao/models/marts/fato_internacao_analista.sql`,
  `transformacao/tests/teste_k_anonimato_analista.sql`,
  `alembic/versions/0011_analista_generalizado.py`, `governanca/demo_acesso.py`,
  `governanca/medir_reidentificacao.py`, `tests/test_amostra.py`, documentação da E1 e da E4.
- **O que foi pedido:** resolver os dois achados da análise de LGPD: a amostra
  com nascimento e CEP no repositório público, e o analista lendo o fato por AIH.
- **O que foi aproveitado:** o recorte com só as colunas que o loader lê, com
  sha256 do original conferido e comparação linha a linha; o loader aceitando
  `.dbf`; o mart generalizado com k-anonimato em degraus (capítulo, hospital,
  faixa, supressão) e o capítulo na chave, para não refazer as células
  suprimidas; a migração `0011` reescrevendo `acesso.aplicar_politicas()`.
- **O que não foi aproveitado:** a primeira recomendação dizia que o recorte
  ficaria "sem campos pessoais"; a medição mostrou 94,6% de internações ainda
  únicas, e a Squad escolheu o recorte mínimo sabendo disso (risco aceito, em
  `docs/e4/02-lgpd.md`). Reescrever o histórico do git, que mudaria as tags
  `e1`–`e3`, ficou de fora.
- **Como foi verificado:** perfil `e3` subido do zero com o recorte: mesma
  carga (20.995 internações, 1 rejeição, 28 semanas, maior ocupação de 74%);
  `dbt build` com 111 passos; 52 testes unitários; analista com 0,0% de AIHs
  únicas e menor grupo de 5; 17 de 17 no controle de acesso; painel sem erro;
  `0011` revertida e reaplicada.
- **Quem revisou:** ainda não. O risco aceito da amostra precisa da concordância
  da Squad.

### 2026-12-02 — Correção da amostra versionada (`.dbf` fora do git)

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `.gitignore`, `dados/amostra/RDDF2501.dbf`, `dados/amostra/STDF2501.dbf`.
- **O que foi pedido:** continuar a E4 numa máquina nova; o teste isolado mostrou
  o loader falhando no Q03 com a carga vazia.
- **O que foi aproveitado:** o diagnóstico (o commit `08f3725` trocou os `.dbc`
  por recortes `.dbf`, mas o `.gitignore` tinha `*.dbf`, e os recortes ficaram só
  na máquina antiga); os recortes regerados com `governanca/gerar_amostra.py` a
  partir dos `.dbc` do histórico (`35f3cac`); a exceção `!dados/amostra/*.dbf`.
- **O que não foi aproveitado:** nada.
- **Como foi verificado:** o script confere o sha256 do original e compara linha a
  linha; o perfil `e3` subiu do zero com os mesmos números documentados na
  máquina antiga (20.995 internações, 28 semanas, 111 passos do dbt).
- **Quem revisou:** Cairo Florenço commitou; outro integrante ainda não leu o diff.

### 2026-12-02 — Camada semântica e métrica única (E4)

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `transformacao/macros/metricas.sql`, `transformacao/models/marts/metricas/`,
  `int_semana.sql`, `ocupacao_semana_estabelecimento.sql`, testes singulares novos,
  `transformacao/publicar.py`, `painel/app.py`, `painel/metricas.py`,
  `alembic/versions/0012_camada_semantica.py`, `governanca/demo_acesso.py`,
  `docs/e4/03-camada-semantica.md`, dicionário de dados, README, `medicoes/e4/`.
- **O que foi pedido:** o item de consumo duplo da E4: cada métrica com definição
  única, usada pelo painel e pelos outros consumidores.
- **O que foi aproveitado:** macros como definição única (ocupação, limiar, leitos
  da semana, semana provisória, leitos ocupados estimados); tabelas de métrica por
  ano e o catálogo `metrica_definicao` publicados no `consumo` com RLS; o painel
  lendo essas colunas e só juntando anos pelas regras do catálogo; testes de região
  contra hospital e de anual contra semanal; a publicação por ano recusando mesclar
  com esquema diferente.
- **O que não foi aproveitado:** MetricFlow (consulta o DuckDB, fora da RLS);
  tabela por intervalo de anos (quebraria no backfill por ano).
- **Como foi verificado:** linha de base no commit anterior; consumo semanal e contas
  do painel iguais byte a byte; limiar trocado para 0,5 mudando tudo junto; 8
  cenários do painel no `AppTest`; acesso 22 de 22; 0012 desfeita e refeita.
- **Quem revisou:** Cairo Florenço commitou; outro integrante ainda não leu o diff.

### 2026-12-02 — ETL reverso para a fila da Central de Regulação (E4)

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `regulacao/`, `reverso/`, `orquestracao/definicoes.py`,
  `alembic/versions/0013_etl_reverso.py`, `docker-compose.yml`, `Dockerfile`,
  `.env.example`, `scripts/demo_etl_reverso.sh`, `tests/test_regulacao.py`,
  `docs/e4/04-etl-reverso.md`, README, dicionário de dados, `medicoes/e4/`.
- **O que foi pedido:** o item de ETL reverso da E4.
- **O que foi aproveitado:** a fila como serviço próprio, com banco próprio e API
  idempotente (andamento preservado, alerta retirado pela fonte); o asset do Dagster
  que empurra a janela de 8 semanas uma vez por dia, com 3 tentativas e registro
  em `reverso.envio`; o login `etl_reverso` com privilégio mínimo.
- **O que não foi aproveitado:** a primeira página da fila mostrava o limiar de um
  alerta retirado (50%) no título; foi corrigida.
- **Como foi verificado:** demonstração com a fila derrubada e religada; 33
  alertas com limiar 0,5 e 31 retirados pelo job diário a 0,85; 401 sem token;
  acesso 28 de 28; 58 testes; 0013 desfeita e refeita. No teste, um job rodado
  logo depois de o orquestrador subir corrompeu o banco de agendas do Dagster; o
  script passou a esperar a interface responder.
- **Quem revisou:** Cairo Florenço commitou; outro integrante ainda não leu o diff.

### 2026-12-02 — Catálogo e linhagem 

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `transformacao/models/staging/_fontes.yml`, `_staging.yml`,
  `_intermediate.yml`, `_exposicoes.yml`, `_colunas.md`, `_marts.yml`,
  `_metricas.yml`, `governanca/linhagem.py`, `docs/e4/linhagem.md`,
  `.github/workflows/pages.yml`, `scripts/gerar_catalogo.sh`, `tests/test_linhagem.py`,
  `docs/e4/05-catalogo-e-linhagem.md`, `mkdocs.yml`, README.
- **O que foi pedido:** o item de catálogo e linhagem da E4, da fonte ao consumo.
- **O que foi aproveitado:** o caminho antes do dbt no `meta` das fontes; 4
  exposures; 21 doc blocks descrevendo 81 colunas; a página de linhagem gerada do
  manifest, com trava no deploy; o catálogo do dbt publicado em `/dbt/`.
- **O que não foi aproveitado:** OpenLineage com Marquez (dois serviços a mais).
- **Como foi verificado:** CI simulado num Python limpo, sem banco; catálogo com
  tipos e página idêntica no ambiente real; página alterada de propósito fazendo o
  `--conferir` falhar; `mkdocs build --strict`; 62 testes.
- **Quem revisou:** Cairo Florenço commitou; outro integrante ainda não leu o diff.

### 2026-12-02 — ADRs 0005 e 0006, gatilhos e revisão do portfólio 

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `docs/adr/0001` a `0006`, `reverso/medir_opcoes.py`,
  `scripts/medir_disponibilizacao.sh`, `medicoes/e4/disponibilizacao_*`,
  `medicoes/e4/backfill_ano_*`, `docs/e4/`.
- **O que foi pedido:** fechar o portfólio de ADRs: o da E4, gatilhos que
  faltavam, revisão dos antigos e o ADR livre.
- **O que foi aproveitado:** o ADR 0005 com quatro alternativas medidas (CSV
  agendado, MetricFlow e destino puxando, visões à mão, a escolhida); gatilhos no
  0003 e no 0004; revisão dos gatilhos do 0001 ao 0004; o ADR 0006 sobre a troca
  de tema, escolhido pela Squad como ADR livre; os ADRs 0001 a 0003 encurtados
  para cerca de 1.000 palavras.
- **O que não foi aproveitado:** dois pontos do 0006 que só a Squad saberia (o que
  se tentou com o Lattes; quanto do atraso das tags veio da troca) ficaram fora,
  em vez de inventados.
- **Como foi verificado:** medições novas na amostra (CSV, consulta da janela,
  envio, visão que impede a publicação, instalação do MetricFlow); o achado do
  backfill reproduzido antes de virar gatilho; `mkdocs build --strict`.
- **Quem revisou:** Cairo Florenço aceitou o ADR 0006 e commitou; outro integrante
  ainda não leu os ADRs.

### 2026-12-02 — Correção do backfill

- **Ferramenta:** Claude Code (modelo Claude Opus 5.5), extensão do VS Code.
- **Onde:** `orquestracao/demo_backfill.py`, `orquestracao/definicoes.py`,
  `docs/e3/04-orquestracao.md`, `medicoes/e4/backfill_ano_2026-12-02.txt`.
- **O que foi pedido:** corrigir o backfill.
- **O que foi aproveitado:** a lista de anos
  do backfill indo do primeiro dia de internação à última saída, com partições a
  partir de 2020.
- **O que não foi aproveitado:** a primeira versão dizia que o backfill de um ano
  apagava outro ano. Ao conferir o código, o defeito era só na reconstrução ano a
  ano, e os textos foram corrigidos. 
- **Como foi verificado:** depois da correção, a reconstrução pelo backfill deu as
  mesmas contagens da construção completa em todas as tabelas conferidas;
  testes unitários; `mkdocs build --strict`.
- **Quem revisou:** Cairo Florenço.
