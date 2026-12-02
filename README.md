# Leitos SUS-DF

**A capacidade de leitos do SUS acompanha a demanda por internação?**

Plataforma de dados do Grupo 01 de Banco de Dados 2 (UnB/FCTE, 2026/2). Ela cruza a capacidade de leitos do SUS (CNES) com as internações pagas pelo SUS (SIH/SUS) no Distrito Federal e em Goiás, para mostrar onde e quando a ocupação passa do limite.

## Pergunta de gestão

> Entre 2021 e 2025, em quais semanas do ano a ocupação estimada de leitos SUS (paciente-dia ÷ leitos cadastrados) ultrapassou 85% em cada região de saúde do DF, e quais causas de internação (CID) concentravam esse excesso?

**Persona:** gestor da Secretaria de Saúde do DF e da Central de Regulação de Leitos.

## Pipeline de dados

```text
FONTES ──► MIGRAÇÕES ──► CARGA ──► BANCO DE ORIGEM ──► LOTE e CDC ──► LAKEHOUSE (ICEBERG)
                                                              │
                                                              ▼
              dbt (estrela semanal + métricas) ──► consumo ──► painel, gestor, analista
                                                       │
                                                       └──► ETL reverso ──► fila da Central de Regulação
```

(`LOTE` e `CDC` são dois caminhos paralelos, não um passo único — ver o diagrama em [docs/index.md](docs/index.md) ou no [site publicado](https://luckx98.github.io/Leitos-SUS-DF/).)

- **FONTES:** arquivos públicos do DATASUS com as internações (SIH/SUS) e os estabelecimentos e leitos (CNES) do DF e de Goiás, de 2021 até a última competência publicada, mais as tabelas de CID-10, municípios e regiões de saúde. Um recorte versionado em `dados/amostra/` permite subir a plataforma sem rede.
- **MIGRAÇÕES:** o PostgreSQL sobe e o esquema é criado a partir de um banco vazio, em ordem, antes de qualquer carga.
- **CARGA:** o loader baixa os arquivos, valida cada linha e grava um arquivo por transação. Arquivos já carregados são ignorados; linhas inválidas ficam registradas com o motivo.
- **BANCO DE ORIGEM:** PostgreSQL insert-only, que nunca sobrescreve: guarda as versões do cadastro, os leitos mês a mês e, em cada internação, a data do evento, a competência e a data de carga. Sobe pronto para a captura de mudanças (`wal_level=logical`), usada a partir daqui.
- **LOTE:** exportação incremental, por marca d'água de carga, com reprocessamento da janela de dado atrasado. O caminho mais barato; cobre a carga inicial e o reprocessamento em massa.
- **CDC:** Debezium lê o WAL lógico e publica no Redpanda; um consumidor Python grava no Iceberg com latência de segundos.
- **LAKEHOUSE (ICEBERG):** os dois caminhos escrevem o mesmo esquema, em namespaces separados (`lote.*` e `cdc.*`), para poderem ser reconciliados e comparados. Decisão e medições no [ADR 0002](docs/adr/0002-lote-incremental-e-cdc-sobre-iceberg.md).
- **CAMADA ANALÍTICA:** o dbt lê `lote.*`, monta a estrela da semana e publica no schema `consumo`. O Dagster agenda, repete a publicação que falha e preenche um ano. O painel lê só `consumo`. O experimento vetorial guarda a frase desse mart no pgvector; o cosseno não substitui o limiar de 85%. Decisão no [ADR 0003](docs/adr/0003-estrela-semanal-sobre-dbt.md) e no [ADR 0004](docs/adr/0004-cosseno-nao-e-o-limiar.md).
- **CONSUMO GOVERNADO (E4):** cada métrica tem uma definição só (macros do dbt), publicada no `consumo` com catálogo. Cada consumidor tem login com privilégio mínimo, e o gestor vê só a sua região (RLS). O ETL reverso empurra as semanas acima de 85% para a fila da Central de Regulação. A LGPD define retenção, descarte e supressão de células pequenas. A linhagem vai do FTP do DATASUS ao consumidor. Decisão no [ADR 0005](docs/adr/0005-dado-disponibilizado-por-metricas-publicadas-e-push.md); visão geral em [docs/e4/index.md](docs/e4/index.md).

## Componentes

| Componente               | Responsabilidade                                                                                         |
| ------------------------ | -------------------------------------------------------------------------------------------------------- |
| PostgreSQL 16 + pgvector | banco de origem insert-only, com `wal_level=logical`; a extensão `vector` guarda o experimento semântico |
| Alembic                  | migrações versionadas em `alembic/versions/`                                                             |
| Loader (Python 3.11)     | download do FTP do DATASUS, validação e carga em `loader/`                                               |
| SeaweedFS                | armazenamento de objetos compatível com S3, onde ficam os arquivos brutos e as tabelas Iceberg          |
| Iceberg (`pyiceberg`)    | formato das tabelas `lote.*` e `cdc.*`, com catálogo SQL no Postgres                                     |
| Debezium + Redpanda      | captura de mudanças (CDC) do WAL e fila de eventos, perfil `e2`                                          |
| dbt + DuckDB             | camadas staging, intermediate e marts, métricas e testes; publica no schema `consumo`                    |
| Dagster                  | agenda diária, retry, backfill por ano, ETL reverso e descarte do bruto (porta 3000)                    |
| Streamlit                | painel de ocupação, lendo só as métricas publicadas (porta 8501)                                         |
| Fila de regulação        | serviço que recebe o ETL reverso, com banco próprio (porta 8600)                                         |
| Docker Compose           | sobe tudo por perfil (`e2`, `e3`, `lgpd`) com um comando                                                 |
| MkDocs Material          | documentação, linhagem e catálogo do dbt publicados no GitHub Pages                                     |

## Equipe

| Nome                              | Matrícula |
| --------------------------------- | --------- |
| Lucas Macedo Barboza              | 190091720 |
| Caetano Santos Lucio              | 180144979 |
| Cairo Florenço                    | 222014975 |
| Leonardo Sobrinho                 | 200022199 |
| Carlos Eduardo Mendes de Mesquita | 190085584 |
| Bruna de Lima                     | 211041105 |
| Lais Cecília                      | 211029512 |

## Executar o projeto

Requisito: Docker com Docker Compose. O arquivo `.env` é opcional, porque o `docker-compose.yml` já tem valores padrão. Para mudar algum valor, copie o `.env.example`.

```bash
git clone https://github.com/Luckx98/Leitos-SUS-DF.git
cd Leitos-SUS-DF
docker compose up --build
```

O Compose sobe três serviços, nesta ordem:

1. `postgres`: PostgreSQL 16 com `wal_level=logical`;
2. `migrate`: aplica as migrações de `alembic/versions/` num banco vazio;
3. `loader`: carrega as tabelas de referência e os dados do SIH/SUS e do CNES e termina com um resumo das contagens.

### Modos de carga

| Modo               | O que carrega                                                                     | Rede        | Tempo aproximado          |
| ------------------ | --------------------------------------------------------------------------------- | ----------- | ------------------------- |
| `amostra` (padrão) | Recorte versionado em `dados/amostra/` (DF, 01/2025), sem nascimento, CEP e CPF     | Não precisa | < 1 min                   |
| `completo`         | DF e GO de 01/2021 até a última competência publicada, baixados do FTP do DATASUS | Precisa     | ~15 min, ~330 MB baixados |

```bash
MODO=completo docker compose up --build -d
docker compose logs -f loader      # acompanhar o progresso
docker compose ps -a               # leitos_loader "Exited (0)" = carga concluída sem falhas
```

Para limitar o recorte, use as variáveis `UFS`, `COMPETENCIA_INICIO` e `COMPETENCIA_FIM`, no formato `AAAA-MM`:

```bash
MODO=completo UFS=DF COMPETENCIA_INICIO=2024-01 COMPETENCIA_FIM=2024-12 docker compose up --build
```

A carga é idempotente: um arquivo já carregado com o mesmo conteúdo é ignorado. Se o FTP cair no meio, basta rodar o mesmo comando de novo. Os arquivos já baixados ficam no volume `leitos_dados_brutos` e não são baixados outra vez.

### Consultar o banco

Conexão: `localhost:5432`, banco `leitos`, usuário `leitos`, senha `leitos`. Se a porta 5432 já estiver em uso, suba com `POSTGRES_PORT=55432 docker compose up --build`.

```bash
docker compose exec postgres psql -U leitos -d leitos -c \
  "SELECT fonte, count(*) arquivos, sum(linhas_inseridas) inseridas, sum(linhas_rejeitadas) rejeitadas FROM carga GROUP BY 1"
```

### Testes e qualidade dos dados

```bash
docker compose run --rm loader python -m unittest          # testes do loader
docker compose run --rm loader python -m loader.qualidade  # verificações sobre os dados carregados
```

As verificações de qualidade também rodam automaticamente no fim de toda carga. Uma verificação com erro faz o loader terminar com código 1.

### Perfil e2 — lakehouse (lote e CDC)

Além dos três serviços da E1, o perfil `e2` sobe um lakehouse Iceberg alimentado por dois caminhos a partir da mesma origem: um lote incremental e um fluxo de CDC (Debezium → Redpanda → consumidor Python). Os dois escrevem o mesmo esquema, em `lote.*` e `cdc.*`, para poderem ser comparados. Decisão e medições completas: [ADR 0002](docs/adr/0002-lote-incremental-e-cdc-sobre-iceberg.md).

```bash
docker compose --profile e2 up --build -d
docker compose logs -f cdc
```

Sobe mais cinco serviços: SeaweedFS (S3, porta `${S3_PORT:-8333}`), Redpanda (Kafka, porta externa `${KAFKA_PORT:-19092}`), Debezium, `lakehouse-init` (catálogo e buckets) e `lote`. Conferir que os dois caminhos batem com a origem:

```bash
docker compose run --rm --no-deps lote python -m lakehouse.reconciliar
```

Demonstrações prontas (com o perfil `e2` no ar):

| Script                                    | O que mostra                                                                            |
| ----------------------------------------- | --------------------------------------------------------------------------------------- |
| `scripts/demo_cdc.sh [UF] [COMPETENCIA]`  | uma competência nova na origem chega a `cdc.internacao` sem passo manual                |
| `scripts/demo_semantica.sh`               | releitura do CDC com e sem deduplicação, e viagem no tempo no Iceberg                   |
| `scripts/compactar_cdc.sh`                | junta os arquivos pequenos de `cdc.*` (precisa parar o consumidor)                      |
| `scripts/medir_ingestao.sh [COMPETENCIA]` | custo do lote, do snapshot do CDC e de uma competência nova, com memória e CPU por fase |

### Perfil e3 — camada analítica

O perfil `e3` sobe a origem, o lote, a transformação dbt, a publicação no schema `consumo`, o Dagster (porta 3000), o painel (porta 8501) e a fila da Central de Regulação que recebe o ETL reverso (porta 8600). Não sobe Redpanda, Debezium nem o consumidor de CDC: a máquina de referência não comporta os dois ao mesmo tempo. Na série DF e GO o `dbt build` levou 21,4 s e a leitura das semanas acima de 85% levou 41,8 ms; a mesma conta na origem levou 55,5 s. Decisão e medição: [ADR 0003](docs/adr/0003-estrela-semanal-sobre-dbt.md).

```bash
docker compose --profile e3 up --build
```

Na amostra (DF, 01/2025) não precisa de rede. `MODO=completo` é o que produz a série de 2021 a 2025. O painel fica em <http://localhost:8501>.

| Script                     | O que mostra                                                         |
| -------------------------- | -------------------------------------------------------------------- |
| `scripts/demo_retry.sh`    | a publicação falha de propósito e a tentativa seguinte conclui       |
| `scripts/demo_backfill.sh` | esvazia o consumo e reconstrói ano a ano, do primeiro dia de internação à última saída |
| `scripts/opcao_nula.sh`    | a mesma pergunta calculada direto na origem, sem dbt                 |
| `scripts/demo_vetor.sh`    | compara o cosseno da frase do mart com o limiar de 85%               |

### Camada semântica: uma definição por métrica (E4)

A fórmula de cada métrica está só em `transformacao/macros/metricas.sql`: ocupação, limiar de 85%, leitos da semana, semana provisória, semanas acima do limiar, pico, ocupação do período e parcela da causa. Os modelos semanais e as tabelas por ano (`consumo.metrica_*_ano`) chamam essas macros, e `consumo.metrica_definicao` publica o catálogo com a fórmula gerada. O painel lê essas colunas e não refaz a conta. Para testar outro limiar sem mudar código:

```bash
docker compose run --rm --no-deps transformar sh -c \
  'dbt build --project-dir transformacao --profiles-dir transformacao --vars "{\"limiar_ocupacao\": 0.5}" && python -c "from transformacao.publicar import publicar; publicar()"'
```

Decisão e medição: [docs/e4/03-camada-semantica.md](docs/e4/03-camada-semantica.md).

### ETL reverso: alertas para a Central de Regulação (E4)

Depois de cada publicação, o Dagster (asset `alertas_regulacao`, agenda das 06:00) empurra as semanas acima de 85% das últimas 8 semanas para a fila da Central de Regulação. A fila é o serviço `regulacao`, com banco próprio, em <http://localhost:8600>, onde o regulador assume e encerra os alertas. O envio é idempotente. Com a fila fora do ar, há 3 tentativas, e a rodada seguinte reenvia. Cada tentativa fica em `reverso.envio`.

```bash
scripts/demo_etl_reverso.sh   # envia, derruba a fila, reenvia e confere com o consumo
```

Decisão e medição: [docs/e4/04-etl-reverso.md](docs/e4/04-etl-reverso.md).

### Catálogo e linhagem (E4)

O catálogo do dbt (modelos, colunas, testes e grafo) é publicado em <https://luckx98.github.io/Leitos-SUS-DF/dbt/>. A [linhagem da fonte ao consumidor](docs/e4/linhagem.md) vai do arquivo no FTP do DATASUS até o painel e a fila de regulação, e é gerada do manifest do dbt. O deploy do site para se ela estiver desatualizada. Depois de mudar fontes, modelos ou exposures:

```bash
scripts/gerar_catalogo.sh --so-linhagem   # só a página de linhagem (não precisa de dados)
scripts/gerar_catalogo.sh                 # também o catálogo com os tipos das colunas (perfil e3 no ar)
```

Detalhes: [docs/e4/05-catalogo-e-linhagem.md](docs/e4/05-catalogo-e-linhagem.md).

### Controle de acesso (E4)

A migração `0009` cria logins com privilégio mínimo. O painel conecta como `painel_leitor`, que lê só os agregados de `consumo`. O `gestor_central` vê só a Região de Saúde Central (recorte de linha, RLS). O `analista` não lê o fato por AIH: lê `fato_internacao_analista`, com semana, faixa de permanência e capítulo, e k-anonimato (k = 5) testado no dbt. Detalhes em [docs/e4/01-controle-de-acesso.md](docs/e4/01-controle-de-acesso.md).

| Login | Senha padrão (`.env`) | Acesso |
| --- | --- | --- |
| `leitos` | `POSTGRES_PASSWORD` | dono do banco: migrações, carga, lote, dbt e publicação |
| `painel_leitor` | `PAINEL_PASSWORD` (`painel`) | agregados e métricas de `consumo`, só leitura |
| `gestor_central` | `GESTOR_PASSWORD` (`gestor`) | agregados de `consumo`, só a região 53006 |
| `analista` | `ANALISTA_PASSWORD` (`analista`) | dimensões e `fato_internacao_analista` (generalizado, k ≥ 5) |
| `etl_reverso` | `ETL_REVERSO_PASSWORD` (`reverso`) | ocupação semanal de `consumo`; só insere em `reverso.envio` |

Com o perfil `e3` no ar, `scripts/demo_acesso.sh` conecta com cada login e confere o que é lido e o que é negado. A saída fica em `medicoes/e4/`.

### LGPD: retenção e descarte (E4)

O arquivo bruto RD (com nascimento e CEP) sai do volume e do bucket 6 meses depois da competência, por uma rotina mensal do Dagster. O microdado de internação fica 5 anos completos mais o ano corrente, e o descarte dele é manual, com simulação antes:

```bash
docker compose --profile lgpd run --rm descarte --ate 2021-12              # simula
docker compose --profile lgpd run --rm descarte --ate 2021-12 --executar   # apaga origem, lakehouse, bruto e consumo
docker compose run --rm --no-deps transformar python -m governanca.medir_reidentificacao  # risco por camada
```

Cada descarte fica registrado em `lgpd.descarte`. Análise completa: [docs/e4/02-lgpd.md](docs/e4/02-lgpd.md).

### Recomeçar do zero

```bash
docker compose down -v   # apaga o banco, os arquivos baixados e o lakehouse
```

## Documentação

A documentação completa está no [GitHub Pages do Leitos SUS-DF](https://luckx98.github.io/Leitos-SUS-DF/).

| Tema                                   | Página                                                                                                                           |
| -------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Dicionário de dados                    | [docs/dicionario-de-dados.md](docs/dicionario-de-dados.md)                                                                       |
| Domínio e pergunta de gestão           | [docs/e1/01-dominio-e-pergunta.md](docs/e1/01-dominio-e-pergunta.md)                                                             |
| Esquema e migrações                    | [docs/e1/02-esquema-e-migracoes.md](docs/e1/02-esquema-e-migracoes.md)                                                           |
| Carga reprodutível                     | [docs/e1/03-carga-reprodutivel.md](docs/e1/03-carga-reprodutivel.md)                                                             |
| Volume                                 | [docs/e1/04-volume.md](docs/e1/04-volume.md)                                                                                     |
| Caracterização da carga                | [docs/e1/05-caracterizacao-da-carga.md](docs/e1/05-caracterizacao-da-carga.md)                                                   |
| Histórico da origem                    | [docs/e1/06-historico-da-origem.md](docs/e1/06-historico-da-origem.md)                                                           |
| ADR 0001 — origem insert-only          | [docs/adr/0001-origem-insert-only-versionada-por-competencia.md](docs/adr/0001-origem-insert-only-versionada-por-competencia.md) |
| Visão da E2 — lakehouse por lote e CDC | [docs/e2/index.md](docs/e2/index.md)                                                                                             |
| Lote incremental                       | [docs/e2/01-lote-incremental.md](docs/e2/01-lote-incremental.md)                                                                 |
| CDC                                    | [docs/e2/02-cdc.md](docs/e2/02-cdc.md)                                                                                           |
| Formato aberto                         | [docs/e2/03-formato-aberto.md](docs/e2/03-formato-aberto.md)                                                                     |
| Semântica de entrega                   | [docs/e2/04-semantica-de-entrega.md](docs/e2/04-semantica-de-entrega.md)                                                         |
| Dado atrasado                          | [docs/e2/05-dado-atrasado.md](docs/e2/05-dado-atrasado.md)                                                                       |
| Serialização e compressão              | [docs/e2/06-serializacao-e-compressao.md](docs/e2/06-serializacao-e-compressao.md)                                               |
| ADR 0002 — lote e CDC sobre Iceberg    | [docs/adr/0002-lote-incremental-e-cdc-sobre-iceberg.md](docs/adr/0002-lote-incremental-e-cdc-sobre-iceberg.md)                   |
| Visão da E3 — camada analítica         | [docs/e3/index.md](docs/e3/index.md)                                                                                             |
| ADR 0003 — estrela semanal sobre dbt   | [docs/adr/0003-estrela-semanal-sobre-dbt.md](docs/adr/0003-estrela-semanal-sobre-dbt.md)                                         |
| ADR 0004 — cosseno não é o limiar      | [docs/adr/0004-cosseno-nao-e-o-limiar.md](docs/adr/0004-cosseno-nao-e-o-limiar.md)                                               |
| Release da E3                          | [RELEASE-e3.md](RELEASE-e3.md)                                                                                                   |
| Visão da E4 — plataforma governada     | [docs/e4/index.md](docs/e4/index.md)                                                                                             |
| Controle de acesso                     | [docs/e4/01-controle-de-acesso.md](docs/e4/01-controle-de-acesso.md)                                                             |
| LGPD                                   | [docs/e4/02-lgpd.md](docs/e4/02-lgpd.md)                                                                                         |
| Uso de IA                              | [AI-USAGE.md](AI-USAGE.md)                                                                                                       |

Para visualizar o site localmente:

```bash
python -m venv .venv-docs
source .venv-docs/bin/activate
python -m pip install -r requirements-docs.txt
mkdocs serve
```

Abra <http://127.0.0.1:8000>. O MkDocs atualiza a página automaticamente quando um arquivo em `docs/` é salvo.

## Estrutura principal

```text
alembic/versions/   migrações do banco (0001–0011)
loader/             download, validação e carga das fontes do DATASUS
tests/              testes unitários (loader, lakehouse, CDC, LGPD, fila de regulação, linhagem)
dados/amostra/      recorte versionado (DF, 01/2025) para subir sem rede
dados/referencia/   região de saúde dos hospitais do DF (tabela curada)
sql/caracterizacao/ medição de volume, escrita, leitura e defasagem
sql/historico/      consultas que dependem do histórico da origem
sql/adr/            medição das alternativas do ADR 0001
lakehouse/          lakehouse Iceberg: lote incremental, consumidor de CDC, janela, compactação
transformacao/      projeto dbt: staging, intermediate, marts, métricas (macros/metricas.sql) e publicação no schema consumo
orquestracao/       Dagster: agenda diária, retry e backfill por ano
painel/             Streamlit da pergunta de ocupação (lê as métricas publicadas)
semantico/          experimento: frase do mart, embedding local e cosseno no pgvector
governanca/         controle de acesso, retenção, descarte, reidentificação e linhagem (E4)
reverso/            ETL reverso: alertas de ocupação para a fila da Central de Regulação (E4)
regulacao/          fila da Central de Regulação, o sistema que recebe o ETL reverso (E4)
infra/              configuração do Debezium e do SeaweedFS
scripts/            demonstrações e medições dos perfis e2 e e3
sql/e3/             opção nula (SQL na origem) e índices do schema consumo
medicoes/e2/        resultados medidos do perfil e2 (formatos, ingestão, Iceberg x Delta, semântica)
medicoes/e3/        grãos, planos e demonstrações da camada analítica
docs/               documentação publicada pelo MkDocs
```

## Fontes e licença dos dados

- **SIH/SUS — AIH reduzida (RD)** e **CNES — estabelecimentos (ST) e leitos (LT)**: Ministério da Saúde, DATASUS. FTP público: `ftp://ftp.datasus.gov.br/dissemin/publicos/`.
- **Tabelas auxiliares** (CID-10, municípios, regiões de saúde): DATASUS, pacote `TAB_SIH.zip`.
- **Portal de Dados Abertos do SUS**: <https://dadosabertos.saude.gov.br/>.

Os dados do Portal de Dados Abertos do SUS são publicados sob a licença [Creative Commons Atribuição-SemDerivações 3.0](https://creativecommons.org/licenses/by-nd/3.0/deed.pt_BR). Este repositório publica código e agregados, cita a fonte e não republica a base modificada. Os arquivos brutos não são versionados, exceto o recorte de teste em `dados/amostra/`: `LTDF2501.dbc` e um pacote com três tabelas do `TAB_SIH.zip`, sem alteração, e `RDDF2501.dbf` e `STDF2501.dbf`, recortes dos originais só com as colunas que o loader lê. O recorte tira nascimento, CEP e CPF, que o repositório público não deve republicar (LGPD, minimização); `python -m governanca.gerar_amostra` refaz o recorte a partir do FTP e confere o sha256 do original. O recorte ainda tem idade, sexo, município, hospital e datas: o risco que sobra está medido em [docs/e4/02-lgpd.md](docs/e4/02-lgpd.md).

Os dados de internação são dados de saúde (LGPD, art. 5º, II). A origem não grava data de nascimento, CEP nem CPF, e a plataforma publica apenas agregados, com supressão de células com menos de 5 internações. Inventário, base legal, retenção e descarte: [docs/e4/02-lgpd.md](docs/e4/02-lgpd.md).
