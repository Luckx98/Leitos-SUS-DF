# Análise de LGPD

A plataforma trata internações do SUS: dado referente à saúde, portanto **dado pessoal sensível** (LGPD, art. 5º, II), com raça/cor no mesmo registro. A AIH não traz nome nem CPF, mas isso não a torna anônima: a medição abaixo mostra que, combinando poucos atributos, a maioria das internações fica sozinha no seu grupo. A análise trata o microdado como dado pessoal pseudonimizado, não como dado anonimizado.

Esta é a análise da Squad para a disciplina, não um parecer jurídico.

## Risco medido

`python -m governanca.medir_reidentificacao`, amostra DF 01/2025, 20.996 AIHs. Arquivo: `medicoes/e4/reidentificacao_2026-12-02.txt`. "k = 1" é a fração de internações que ficam sozinhas com aquela combinação de atributos: quem conhece esses atributos de uma pessoa acha a internação dela, e com ela o diagnóstico.

| Onde | Combinação | k = 1 | k < 5 |
| --- | --- | ---: | ---: |
| Arquivo original do DATASUS (FTP; volume e bucket no `MODO=completo`) | nascimento + sexo + CEP | 70,8% | 98,3% |
| Arquivo original | nascimento + sexo + hospital | 64,8% | 94,3% |
| Arquivo original e origem no `MODO=completo` | idade + sexo + raça/cor + município | 6,5% | 16,2% |
| Arquivo original e origem no `MODO=completo` | + hospital + data de internação | 83,4% | 99,5% |
| Recorte versionado no git (sem nascimento, CEP, raça/cor) e origem na amostra | idade + sexo + município | 4,4% | 11,9% |
| Recorte versionado e origem na amostra | + hospital + data de internação | 78,6% | 99,2% |
| Recorte versionado e origem na amostra | + data de saída | **94,6%** | 100,0% |
| `consumo.fato_internacao` (só o dono) | hospital + saída + permanência + CID | 85,6% | 99,1% |
| `consumo.fato_internacao` (o que o analista lia na migração `0009`) | hospital + saída + permanência | 22,2% | 52,6% |
| `consumo.fato_internacao_analista` (o que o analista lê desde a `0011`) | semana + região + hospital + faixa + capítulo | **0,0%** | **0,0%** |

Células de causa (lugar × semana × capítulo da CID-10), antes da supressão:

| Grão | Células | Menos de 5 internações | Uma só internação |
| --- | ---: | ---: | ---: |
| Região de saúde | 1.875 | 849 (45,3%) | 405 (21,6%) |
| Hospital | 3.551 | 2.064 (58,1%) | 1.028 (28,9%) |

O que os números dizem:

- O arquivo original é a camada de maior risco: tem data de nascimento e CEP em 100% das linhas. Até a E4 ele estava versionado no repositório público; agora o repositório tem um recorte sem esses campos (ver "Decisões").
- Tirar nascimento e CEP não torna o microdado anônimo. Com idade, sexo, município, hospital e as duas datas, 94,6% das internações ficam únicas, no recorte e na origem. Esse é o risco que sobra, e ele não cai sem alterar as datas, que são a base da ocupação.
- No consumo, o recorte de coluna da migração `0009` (sem `n_aih` e sem município) não bastava: 22,2% das AIHs continuavam únicas. O fato generalizado do analista não tem nenhuma combinação com menos de 5.
- No grão de hospital, uma célula de causa em cada quatro corresponde a uma internação só. Publicar o capítulo nessa célula diz a doença de uma pessoa num hospital e numa semana conhecidos.

## Inventário

| Camada | Onde | Dado pessoal | Classificação | Quem lê |
| --- | --- | --- | --- | --- |
| Bruto | `RDxx.dbc` no volume `dados_brutos` e no bucket `bruto/SIH_RD` (`MODO=completo`) | `NASC`, `CEP`, `MUNIC_RES`, `IDADE`, `SEXO`, `RACA_COR`, `DIAG_PRINC`, `N_AIH`, `INSTRU`, `NUM_FILHOS`, `CID_NOTIF` | sensível, identificável | `leitos` |
| Bruto | `STxx.dbc` no volume e no bucket | `CPF_CNPJ` quando `PF_PJ = 1` (84 de 6.243 na amostra) | pessoal (CPF do titular do estabelecimento) | `leitos` |
| Amostra | `dados/amostra/RDDF2501.dbf` e `STDF2501.dbf` (git, público) | só as 27 e 10 colunas que o loader lê: `N_AIH`, `IDADE`, `SEXO`, `MUNIC_RES`, `CNES`, datas, CID; sem `NASC`, `CEP`, `CPF_CNPJ`; `RACA_COR` em branco | sensível, pseudonimizado (94,6% únicas) | qualquer pessoa |
| Origem | `public.internacao` | `n_aih`, `idade`, `sexo`, `raca_cor`, `municipio_residencia`, `cid_principal`, `cid_secundario`, `procedimento`, `dt_internacao`, `dt_saida`, `obito` | sensível, pseudonimizado | `leitos`, `debezium` |
| Origem | `public.carga_rejeicao` | registro rejeitado do SIH (sem `NASC`, `CEP`, `CPF_AUT`, `GESTOR_CPF`, `INSC_PN`) e do CNES (sem `CPF_CNPJ` de pessoa física, a partir da migração `0010`) | sensível, pseudonimizado | `leitos` |
| Lakehouse | `lote.internacao`, `cdc.internacao` e seus snapshots | os mesmos campos da origem | sensível, pseudonimizado | `leitos` |
| CDC | tópicos `leitos.public.internacao` no Redpanda | os mesmos campos, em eventos | sensível, pseudonimizado | `leitos` |
| Analítico | DuckDB (volume `analitico`): `stg_internacao`, `int_internacao`, `int_paciente_dia` | `n_aih`, `municipio_residencia`, `cid_principal`, datas | sensível, pseudonimizado | `leitos` |
| Consumo | `consumo.fato_internacao` | `n_aih`, `municipio_residencia`, `cid_principal`, `dt_saida`, `dias_permanencia` | sensível, pseudonimizado | `leitos` |
| Consumo | `consumo.fato_internacao_analista` | semana da saída, hospital ou região, faixa de permanência, capítulo da CID | generalizado, k-anônimo (k = 5) | `analista` |
| Consumo | `causa_semana_regiao`, `causa_semana_estabelecimento` | capítulo da CID por lugar e semana | agregado; com supressão de k < 5 | painel, gestor (RLS) |
| Consumo | `ocupacao_semana_*`, `dim_*` | nenhum | não pessoal | painel, gestor, analista |
| Experimento | `semantico.trecho` | frase do agregado regional | não pessoal | `leitos` |

`cnpj_mantenedora` em `estabelecimento_versao` é CNPJ de pessoa jurídica e não é dado pessoal.

## Finalidade e base legal

**Finalidade:** estimar a ocupação semanal de leitos SUS por região de saúde e as causas que concentram o excesso (a pergunta de gestão da E1). Nenhuma decisão é tomada sobre uma pessoa, e a plataforma não tenta identificar ninguém.

| Situação | Base legal | Condições que a plataforma cumpre |
| --- | --- | --- |
| Projeto acadêmico (UnB, órgão de pesquisa, art. 5º, XVIII) | art. 11, II, "c" (estudos por órgão de pesquisa) e art. 13 (estudos em saúde pública); o dado é de acesso público (art. 7º, §§ 3º e 4º), publicado pelo Ministério da Saúde para essa finalidade | tratamento dentro do ambiente da Squad; pseudonimização (sem nome, CPF, nascimento, CEP na origem); resultados divulgados só agregados e com supressão (art. 13, § 1º); acesso por papel (controle de acesso da E4) |
| Operação pela SES-DF (a persona) | art. 11, II, "b" (execução de políticas públicas pela administração pública), com o art. 23 (tratamento pelo poder público) | as mesmas, mais encarregado (art. 41) e relatório de impacto (art. 38), que ficam com a SES |

O consentimento (art. 11, I) não é a base: a plataforma não tem contato com os titulares, e o dado chega já publicado pelo DATASUS.

**Direitos do titular (art. 18):** a plataforma não guarda nome, CPF nem nascimento, e não tem como localizar uma pessoa a partir de um pedido. A confirmação, a correção e a eliminação são atendidas na fonte, o SIH/SUS, e a correção chega à plataforma pela recarga da competência (o reprocessamento da janela de dado atrasado, da E2).

## Retenção e descarte

| Camada | Prazo | Por quê | Como sai |
| --- | --- | --- | --- |
| Arquivo RD bruto (volume e bucket) | **6 meses** depois da competência | a janela de maturidade é de 3 meses (E1); depois disso o arquivo não é relido, e o DATASUS continua publicando o original | rotina mensal no Dagster (`descarte_bruto`, dia 1, 04:00) |
| Microdado de internação (origem, lakehouse, consumo) | **5 anos completos mais o ano corrente** | é o horizonte da pergunta de gestão; em 2027 a pergunta passa a 2022–2026 e 2021 deixa de ter finalidade (art. 15, I) | descarte anual, em janeiro, com simulação e revisão humana |
| DuckDB (`analitico`) | o mesmo do microdado | é reconstruído do lakehouse | próxima rodada do `dbt build` |
| Tópicos do CDC | o padrão do Redpanda (7 dias), não declarado no compose | o consumidor grava no Iceberg em segundos | expiração do tópico |
| Agregados com supressão | sem prazo | não identificam ninguém (art. 12) | — |
| Registro de descarte (`lgpd.descarte`) | sem prazo | prova do que foi apagado, quando e por quem; não tem dado pessoal | — |

O microdado não tem agenda automática de propósito: o descarte é irreversível e apaga anos da série. Ele roda em simulação primeiro:

```bash
docker compose --profile lgpd run --rm descarte --ate 2021-12              # mostra o que sairia
docker compose --profile lgpd run --rm descarte --ate 2021-12 --executar   # apaga e registra
```

`governanca/descarte.py` apaga, na mesma execução:

1. **Origem:** `lgpd.descartar_origem(corte)` apaga `internacao` e as rejeições do SIH. A origem é insert-only (ADR 0001); a função desliga o gatilho só dentro da própria transação. Esta é a única exceção à origem insert-only, e ela fica registrada.
2. **Lakehouse:** `DELETE` em `lote.internacao` e `cdc.internacao`, depois a expiração de todos os snapshots anteriores e a remoção dos Parquet e manifestos que nenhum snapshot restante referencia. Sem esse passo, o `DELETE` do Iceberg só esconderia a linha: o arquivo antigo continuaria no bucket e a viagem no tempo da E2 ainda o leria. Os manifestos também saem, porque guardam o mínimo e o máximo de cada coluna.
3. **Bruto:** os arquivos RD no volume e no bucket.
4. **Consumo:** as linhas de `consumo.fato_internacao`. Elas saem direto, sem esperar o pipeline: se o `dbt build` seguinte falhar, a publicação não acontece e a tabela antiga ficaria lá. Isso aconteceu no teste, quando a amostra inteira foi descartada.

Cada camada grava uma linha em `lgpd.descarte`. O loader e o lote consultam esse registro: o RD já carregado e com o bruto descartado não é baixado nem reenviado ao bucket. Descartar a origem sem as outras três camadas é recusado.

**Verificado** em ambiente limpo (amostra, 2026-12-02): antes, 20.995 linhas na origem, em `lote.internacao` (3 snapshots, 4 Parquet) e em `consumo.fato_internacao`, e 1 RD no bucket. Depois, 0 linhas nas três, 1 snapshot, 0 Parquet antigos (10 arquivos apagados), bucket vazio e 28 agregados semanais mantidos. Loader e lote rodados de novo não trouxeram nada de volta.

**O que o descarte não alcança:** os originais nos commits anteriores do git (ver "Decisões"), cópias feitas fora da plataforma e o recorte dentro da imagem Docker (`/app/dados/amostra`).

## Supressão de células pequenas

Nos dois marts de causa, um capítulo da CID com menos de 5 internações distintas na célula (lugar × semana) não é publicado: ele é somado ao grupo `SUP`, "Capítulos com menos de 5 internações (suprimidos)". O total de paciente-dias da semana não muda, e a parcela continua somando 1. A regra está em `transformacao/macros/supressao.sql` (`k_minimo_internacoes`, padrão 5), e o teste `teste_supressao_celulas_pequenas` falha se algum capítulo publicado tiver menos de k.

A supressão vale também no grão de região, e não só no de hospital: uma região com um só hospital publicaria na região a célula que foi suprimida no hospital.

| Grão | Linhas publicadas | Grupos suprimidos | Paciente-dia no grupo suprimido |
| --- | ---: | ---: | ---: |
| Região | 1.185 | 159 | 6,1% |
| Hospital | 1.912 | 425 | 13,9% |

**Custo:** no hospital, 13,9% do paciente-dia deixa de ter capítulo. Para a pergunta da E1 (quais causas concentram o excesso), o custo é pequeno: a causa que concentra o excesso é, por definição, a de muitas internações.

## Decisões

**1. A amostra no repositório público virou um recorte mínimo.** Até a E4, `dados/amostra/` tinha os arquivos RD e ST originais, com nascimento e CEP de 20.996 internações e o CPF de 84 titulares de estabelecimento. Agora tem `RDDF2501.dbf` e `STDF2501.dbf`, só com as colunas que o loader lê e com raça/cor em branco. `python -m governanca.gerar_amostra` refaz o recorte a partir do FTP, confere o sha256 do original e compara o recorte linha a linha; o teste `tests/test_amostra.py` falha se uma coluna identificadora voltar. A carga dá o mesmo resultado: 20.995 internações, 1 rejeição, 28 semanas, maior ocupação de 74%.

- **Risco aceito.** O recorte ainda é microdado de saúde: 94,6% das internações ficam únicas por idade, sexo, município, hospital e datas. Tirar isso exigiria alterar as datas, e a amostra deixaria de reproduzir a ocupação. A Squad aceita esse risco porque o recorte é um subconjunto do arquivo que o Ministério da Saúde publica no FTP, com menos colunas, e porque é o que permite subir a plataforma sem rede.
- **O histórico do git não foi reescrito.** Os originais continuam nos commits anteriores e nas tags `e1`, `e2` e `e3`. Reescrever mudaria as tags já entregues e obrigaria a Squad inteira a clonar de novo.
- **Licença.** O recorte é uma modificação do arquivo publicado. A justificativa é a minimização da LGPD; a fonte e o sha256 do original estão no gerador.

**2. O analista não lê mais o fato por AIH.** Na migração `0009` o analista lia `fato_internacao` sem `n_aih` e sem município, e 22,2% das AIHs continuavam únicas. A migração `0011` dá a ele `consumo.fato_internacao_analista`: semana em vez de data, faixa em vez de permanência, capítulo em vez de CID, sem `n_aih`, município e competência. Toda combinação de semana, região, hospital, faixa e capítulo tem pelo menos 5 internações; quem fica num grupo menor perde o capítulo, depois o hospital, depois a faixa, e só então sai.

| Nível | O que mudou | Linhas |
| --- | --- | ---: |
| 0 | nada | 13.151 |
| 1 | capítulo suprimido | 6.549 |
| 2 | sem hospital | 714 |
| 3 | sem faixa de permanência | 472 |
| — | não publicada | 109 (0,5%) |

O capítulo está na chave do k: sem ele, contar as linhas por hospital, semana e capítulo refaria as células que `causa_semana_estabelecimento` suprimiu. O teste dbt `teste_k_anonimato_analista` e a demonstração de acesso conferem o menor grupo.

## Pendências

1. **Retenção do Redpanda.** O compose não declara `retention.ms` dos tópicos; o prazo de 7 dias é o padrão do Redpanda, não uma decisão da Squad.
2. **Raça/cor, sexo e idade na origem.** Nenhum desses campos é usado pelo consumo. Eles foram mantidos na E1 para análises futuras; a minimização (art. 6º, III) pede que saiam da origem, ou que essa finalidade seja escrita.
