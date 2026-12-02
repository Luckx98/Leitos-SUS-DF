# Controle de acesso

Até a E3, todo serviço conectava como `leitos`, o dono do banco: o painel podia ler a origem, o fato por AIH e o experimento vetorial, e podia apagar o consumo. A migração `0009` dá a cada consumidor um login próprio, com só o que ele usa, e demonstra os dois recortes que a E4 pede: de linha e de coluna.

## Papéis

| Papel | Login | Lê | Não lê | Recorte |
| --- | --- | --- | --- | --- |
| `painel_leitor` | sim | os quatro agregados semanais (região e estabelecimento), `dim_regiao_saude`, `controle_freshness` | a origem (`public`), `fato_internacao`, `semantico`, qualquer escrita | — |
| `gestor_regional` | não (grupo) | os mesmos agregados, `dim_regiao_saude`, `controle_freshness` | a origem, o fato por AIH, o mapeamento dos outros gestores | **linha**: só as regiões em `acesso.gestor_regiao` |
| `gestor_central` | sim | herda de `gestor_regional`, ligado à Região de Saúde Central (53006) | as outras seis regiões do DF e as de Goiás | linha |
| `analista` | sim | dimensões e `fato_internacao` sem as colunas identificadoras | `n_aih`, `municipio_residencia`, os agregados, a origem | **coluna** |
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

- A política vale nas quatro tabelas com `cod_regiao_saude`: ocupação e causa, por região e por estabelecimento.
- `acesso.regioes_do_usuario()` é `SECURITY DEFINER` e filtra por `session_user`. O gestor não recebe `SELECT` em `acesso.gestor_regiao` e não descobre quem gere as outras regiões.
- Um novo gestor é um `CREATE ROLE ... LOGIN IN ROLE gestor_regional` e uma linha em `acesso.gestor_regiao`. A política não muda.
- O painel tem a política `painel_ve_todas` (`USING (true)`). Com RLS ligada, papel sem política não vê nenhuma linha: a falha é para menos, não para mais.

## Recorte de coluna: o analista não identifica a internação

`fato_internacao` tem uma linha por AIH. O número da AIH identifica a internação, e o município de residência, junto com hospital, CID e data de saída, aproxima o paciente (ver a análise de LGPD). O analista agrega por CID, região, hospital e semana sem essas duas colunas:

```sql
GRANT SELECT (competencia, dt_saida, cnes, sk_estabelecimento, cod_regiao_saude, cod_uf,
              cid_principal, capitulo_cid, capitulo_nome, dias_permanencia, valor_total,
              cadastro_posterior, construida_em)
    ON consumo.fato_internacao TO analista;
```

`SELECT *` é negado, porque pede colunas sem privilégio. A origem (`public.internacao`) já não grava nascimento, CEP nem CPF desde a E1.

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
