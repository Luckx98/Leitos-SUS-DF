# Controle de acesso

Até a E3, todo serviço conectava como `leitos`, o dono do banco: o painel podia ler a origem, o fato por AIH e o experimento vetorial, e podia apagar o consumo. A migração `0009` dá a cada consumidor um login próprio, com só o que ele usa, e demonstra o recorte de linha que a E4 pede. A `0011` troca o recorte de coluna do analista por uma tabela generalizada, depois que a medição da LGPD mostrou que esconder colunas não bastava.

## Papéis

| Papel | Login | Lê | Não lê | Recorte |
| --- | --- | --- | --- | --- |
| `painel_leitor` | sim | os quatro agregados semanais (região e estabelecimento), as quatro tabelas de métrica por ano e o catálogo `metrica_definicao` (migração `0012`), `dim_regiao_saude`, `controle_freshness` | a origem (`public`), `fato_internacao`, `semantico`, qualquer escrita | — |
| `gestor_regional` | não (grupo) | os mesmos agregados, `dim_regiao_saude`, `controle_freshness` | a origem, o fato por AIH, o mapeamento dos outros gestores | **linha**: só as regiões em `acesso.gestor_regiao` |
| `gestor_central` | sim | herda de `gestor_regional`, ligado à Região de Saúde Central (53006) | as outras seis regiões do DF e as de Goiás | linha |
| `analista` | sim | dimensões, `fato_internacao_analista` (semana, faixa de permanência, capítulo, k-anonimato com k = 5) e o catálogo `metrica_definicao` | `fato_internacao` em qualquer coluna, os agregados, a origem | **generalização** |
| `etl_reverso` | sim | `ocupacao_semana_regiao`, `ocupacao_semana_estabelecimento` (todas as regiões), `dim_regiao_saude`, `metrica_definicao`; `INSERT` em `reverso.envio` (migração `0013`) | causas, fato por AIH, origem; apagar ou reescrever `reverso.envio` | — |
| `debezium` | sim | as tabelas publicadas para o CDC (migração `0007`) | — | — |
| `leitos` | sim | tudo (dono: migrações, loader, lote, dbt, publicação) | — | — |

A migração também retira de `PUBLIC` o que o PostgreSQL concede por padrão: `CONNECT` e `TEMPORARY` no banco e `USAGE` no schema `public`. Um papel novo, criado sem `GRANT`, não conecta.

## Recorte de linha: o gestor vê a própria região

A persona da pergunta de gestão é a SES-DF e a Central de Regulação, que olham todas as regiões; é o painel. Um gestor de região, que responde pelos hospitais de uma região de saúde, não precisa da ocupação das outras para agir, e a ocupação por hospital é informação gerencial da SES.

```sql
CREATE POLICY gestor_ve_sua_regiao ON consumo.ocupacao_semana_regiao
    FOR SELECT TO gestor_regional
    USING (cod_regiao_saude::text IN (SELECT acesso.regioes_do_usuario()));
```

- A política vale nas oito tabelas com `cod_regiao_saude`: ocupação e causa, por região e por estabelecimento, e as quatro tabelas de métrica por ano da [camada semântica](03-camada-semantica.md) (migração `0012`).
- `acesso.regioes_do_usuario()` é `SECURITY DEFINER` e filtra por `session_user`. O gestor não recebe `SELECT` em `acesso.gestor_regiao` e não descobre quem gere as outras regiões.
- Um novo gestor é um `CREATE ROLE ... LOGIN IN ROLE gestor_regional` e uma linha em `acesso.gestor_regiao`. A política não muda.
- O painel tem a política `painel_ve_todas` (`USING (true)`). Com RLS ligada, papel sem política não vê nenhuma linha: a falha é para menos, não para mais.

## O analista lê um fato generalizado, não o fato por AIH

A primeira versão (migração `0009`) era um recorte de coluna: o analista lia `fato_internacao` sem `n_aih` e sem `municipio_residencia`. A medição da [análise de LGPD](02-lgpd.md) mostrou que isso não bastava. Hospital, data de saída e permanência juntos ainda deixavam 22,2% das AIHs únicas: quem sabe quando um vizinho saiu de qual hospital acha a linha dele, e com ela o CID.

A migração `0011` tira do analista o fato por AIH inteiro e dá a ele `consumo.fato_internacao_analista`, construída no dbt:

| No fato por AIH | No fato do analista |
| --- | --- |
| `n_aih`, `municipio_residencia`, `competencia` | não existem |
| `dt_saida` | `semana_saida` |
| `dias_permanencia` | `faixa_permanencia` (0, 1-3, 4-7, 8-14, 15-30, 31+) |
| `cid_principal` | `capitulo_cid` |

Toda combinação de semana, região, hospital, faixa e capítulo tem pelo menos 5 internações (k-anonimato). Quem fica num grupo menor sobe um degrau de generalização: o capítulo vira o grupo suprimido, depois o hospital sai, depois a faixa; se ainda faltar, a linha não é publicada. O teste dbt `teste_k_anonimato_analista` falha se algum grupo tiver menos de 5, e a demonstração confere o menor grupo com o login do analista.

O capítulo entra na chave do k de propósito. Sem ele, contar as linhas do analista por hospital, semana e capítulo refaria a célula que `causa_semana_estabelecimento` suprimiu.

O recorte de linha (RLS do gestor) cumpre o requisito da E4, que pede linha **ou** coluna. A generalização é o que protege o dado pessoal no papel que lê linha a linha.

## As regras sobrevivem à publicação

`transformacao.publicar` derruba e recria as tabelas de `consumo` a cada rodada, e `GRANT` e `POLICY` morrem com a tabela. As regras ficam em `acesso.aplicar_politicas()`, criada pela migração, e a publicação chama essa função no fim de toda rodada: agenda diária, retry e backfill passam pelo mesmo `publicar()`.

Não há `ALTER DEFAULT PRIVILEGES`: um privilégio padrão daria `SELECT` à tabela recém-criada antes de a RLS ser ligada. Entre o `CREATE TABLE` e a função, os papéis não leem nada da tabela nova.

## Demonstração

Com o perfil `e3` no ar:

```bash
scripts/demo_acesso.sh
```

O script conecta com cada login, com senha, e confere o que passa e o que é negado. O dono do banco dá a contagem de referência para o recorte de linha. A saída vai para `medicoes/e4/acesso_AAAA-MM-DD.txt`, e o script termina com código 1 se alguma verificação divergir.

## Limites conhecidos

- `leitos` continua sendo superusuário e dono de tudo. Separar um papel `publicador`, dono só de `consumo`, e tirar o superusuário do loader, do lote e do dbt é o passo seguinte de privilégio mínimo.
- O banco `iceberg` (catálogo do lakehouse) fica no mesmo servidor e não foi fechado por esta migração. Os papéis novos não têm `SELECT` em nenhuma tabela de lá.
- As senhas padrão (`painel`, `gestor`, `analista`) servem para subir sem `.env`. Em qualquer ambiente fora da máquina de desenvolvimento, elas vêm do `.env`.
