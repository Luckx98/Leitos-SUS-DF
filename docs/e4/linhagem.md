# Linhagem da fonte ao consumo

<!-- Gerado por `python -m governanca.linhagem` a partir do manifest.json do dbt. Não editar à mão. -->

Página gerada do `manifest.json` do dbt: o meta das fontes (`transformacao/models/staging/_fontes.yml`) dá o caminho antes do dbt, e os exposures (`transformacao/models/_exposicoes.yml`) dão o depois. O meio, modelo a modelo e coluna a coluna, está no [catálogo do dbt](https://luckx98.github.io/Leitos-SUS-DF/dbt/). A explicação está em [Catálogo e linhagem](05-catalogo-e-linhagem.md).

```mermaid
flowchart LR
  subgraph F["Fonte pública"]
    f_CNES_LT["CNES LT"]
    f_CNES_ST["CNES ST"]
    f_SIH_SUS_RD["SIH/SUS RD"]
    f_TAB_SIH["TAB_SIH"]
    f_curada_pela_Squad["curada pela Squad"]
  end
  subgraph O["Origem OLTP (Postgres, public)"]
    o_public_carga["public.carga"]
    o_public_cid["public.cid"]
    o_public_estabelecimento_regiao_df["public.estabelecimento_regiao_df"]
    o_public_estabelecimento_versao["public.estabelecimento_versao"]
    o_public_internacao["public.internacao"]
    o_public_leito["public.leito"]
    o_public_municipio["public.municipio"]
    o_public_regiao_saude["public.regiao_saude"]
  end
  subgraph L["Lakehouse (Iceberg, caminho de lote)"]
    l_lote_carga["lote.carga"]
    l_lote_estabelecimento_versao["lote.estabelecimento_versao"]
    l_lote_internacao["lote.internacao"]
    l_lote_leito["lote.leito"]
    l_lote_maturidade["lote.maturidade"]
  end
  subgraph D["dbt (DuckDB)"]
    b_source_leitos_analitico_bronze_carga["bronze.carga"]
    b_source_leitos_analitico_bronze_cid["bronze.cid"]
    b_source_leitos_analitico_bronze_estabelecimento_regiao_df["bronze.estabelecimento_regiao_df"]
    b_source_leitos_analitico_bronze_estabelecimento_versao["bronze.estabelecimento_versao"]
    b_source_leitos_analitico_bronze_internacao["bronze.internacao"]
    b_source_leitos_analitico_bronze_leito["bronze.leito"]
    b_source_leitos_analitico_bronze_maturidade["bronze.maturidade"]
    b_source_leitos_analitico_bronze_municipio["bronze.municipio"]
    b_source_leitos_analitico_bronze_regiao_saude["bronze.regiao_saude"]
    dbt_modelos["32 modelos: staging → intermediate → marts"]
  end
  subgraph C["Consumo (Postgres, schema consumo)"]
    c_model_leitos_analitico_causa_semana_estabelecimento["consumo.causa_semana_estabelecimento"]
    c_model_leitos_analitico_causa_semana_regiao["consumo.causa_semana_regiao"]
    c_model_leitos_analitico_dim_cid["consumo.dim_cid"]
    c_model_leitos_analitico_dim_estabelecimento["consumo.dim_estabelecimento"]
    c_model_leitos_analitico_dim_regiao_saude["consumo.dim_regiao_saude"]
    c_model_leitos_analitico_dim_semana["consumo.dim_semana"]
    c_model_leitos_analitico_fato_internacao_analista["consumo.fato_internacao_analista"]
    c_model_leitos_analitico_metrica_causa_excesso_estabelecimento_ano["consumo.metrica_causa_excesso_estabelecimento_ano"]
    c_model_leitos_analitico_metrica_causa_excesso_regiao_ano["consumo.metrica_causa_excesso_regiao_ano"]
    c_model_leitos_analitico_metrica_definicao["consumo.metrica_definicao"]
    c_model_leitos_analitico_metrica_estabelecimento_ano["consumo.metrica_estabelecimento_ano"]
    c_model_leitos_analitico_metrica_regiao_ano["consumo.metrica_regiao_ano"]
    c_model_leitos_analitico_ocupacao_semana_estabelecimento["consumo.ocupacao_semana_estabelecimento"]
    c_model_leitos_analitico_ocupacao_semana_regiao["consumo.ocupacao_semana_regiao"]
  end
  subgraph U["Consumidores"]
    u_exposure_leitos_analitico_analista_sql["Analista (fato generalizado)<br/><small>analista</small>"]
    u_exposure_leitos_analitico_fila_regulacao["Fila da Central de Regulação (ETL reverso)<br/><small>etl_reverso</small>"]
    u_exposure_leitos_analitico_gestor_regional_sql["Gestor regional (SQL com recorte de linha)<br/><small>gestor_regional (login gestor_central)</small>"]
    u_exposure_leitos_analitico_painel_ocupacao["Painel de ocupação (Streamlit)<br/><small>painel_leitor</small>"]
  end
  b_source_leitos_analitico_bronze_carga --> dbt_modelos
  b_source_leitos_analitico_bronze_cid --> dbt_modelos
  b_source_leitos_analitico_bronze_estabelecimento_regiao_df --> dbt_modelos
  b_source_leitos_analitico_bronze_estabelecimento_versao --> dbt_modelos
  b_source_leitos_analitico_bronze_internacao --> dbt_modelos
  b_source_leitos_analitico_bronze_leito --> dbt_modelos
  b_source_leitos_analitico_bronze_maturidade --> dbt_modelos
  b_source_leitos_analitico_bronze_municipio --> dbt_modelos
  b_source_leitos_analitico_bronze_regiao_saude --> dbt_modelos
  c_model_leitos_analitico_causa_semana_estabelecimento --> u_exposure_leitos_analitico_gestor_regional_sql
  c_model_leitos_analitico_causa_semana_regiao --> u_exposure_leitos_analitico_gestor_regional_sql
  c_model_leitos_analitico_dim_cid --> u_exposure_leitos_analitico_analista_sql
  c_model_leitos_analitico_dim_estabelecimento --> u_exposure_leitos_analitico_analista_sql
  c_model_leitos_analitico_dim_regiao_saude --> u_exposure_leitos_analitico_analista_sql
  c_model_leitos_analitico_dim_regiao_saude --> u_exposure_leitos_analitico_fila_regulacao
  c_model_leitos_analitico_dim_regiao_saude --> u_exposure_leitos_analitico_gestor_regional_sql
  c_model_leitos_analitico_dim_regiao_saude --> u_exposure_leitos_analitico_painel_ocupacao
  c_model_leitos_analitico_dim_semana --> u_exposure_leitos_analitico_analista_sql
  c_model_leitos_analitico_fato_internacao_analista --> u_exposure_leitos_analitico_analista_sql
  c_model_leitos_analitico_metrica_causa_excesso_estabelecimento_ano --> u_exposure_leitos_analitico_painel_ocupacao
  c_model_leitos_analitico_metrica_causa_excesso_regiao_ano --> u_exposure_leitos_analitico_painel_ocupacao
  c_model_leitos_analitico_metrica_definicao --> u_exposure_leitos_analitico_analista_sql
  c_model_leitos_analitico_metrica_definicao --> u_exposure_leitos_analitico_fila_regulacao
  c_model_leitos_analitico_metrica_definicao --> u_exposure_leitos_analitico_painel_ocupacao
  c_model_leitos_analitico_metrica_estabelecimento_ano --> u_exposure_leitos_analitico_gestor_regional_sql
  c_model_leitos_analitico_metrica_estabelecimento_ano --> u_exposure_leitos_analitico_painel_ocupacao
  c_model_leitos_analitico_metrica_regiao_ano --> u_exposure_leitos_analitico_gestor_regional_sql
  c_model_leitos_analitico_metrica_regiao_ano --> u_exposure_leitos_analitico_painel_ocupacao
  c_model_leitos_analitico_ocupacao_semana_estabelecimento --> u_exposure_leitos_analitico_fila_regulacao
  c_model_leitos_analitico_ocupacao_semana_estabelecimento --> u_exposure_leitos_analitico_gestor_regional_sql
  c_model_leitos_analitico_ocupacao_semana_estabelecimento --> u_exposure_leitos_analitico_painel_ocupacao
  c_model_leitos_analitico_ocupacao_semana_regiao --> u_exposure_leitos_analitico_fila_regulacao
  c_model_leitos_analitico_ocupacao_semana_regiao --> u_exposure_leitos_analitico_gestor_regional_sql
  c_model_leitos_analitico_ocupacao_semana_regiao --> u_exposure_leitos_analitico_painel_ocupacao
  dbt_modelos --> c_model_leitos_analitico_causa_semana_estabelecimento
  dbt_modelos --> c_model_leitos_analitico_causa_semana_regiao
  dbt_modelos --> c_model_leitos_analitico_dim_cid
  dbt_modelos --> c_model_leitos_analitico_dim_estabelecimento
  dbt_modelos --> c_model_leitos_analitico_dim_regiao_saude
  dbt_modelos --> c_model_leitos_analitico_dim_semana
  dbt_modelos --> c_model_leitos_analitico_fato_internacao_analista
  dbt_modelos --> c_model_leitos_analitico_metrica_causa_excesso_estabelecimento_ano
  dbt_modelos --> c_model_leitos_analitico_metrica_causa_excesso_regiao_ano
  dbt_modelos --> c_model_leitos_analitico_metrica_definicao
  dbt_modelos --> c_model_leitos_analitico_metrica_estabelecimento_ano
  dbt_modelos --> c_model_leitos_analitico_metrica_regiao_ano
  dbt_modelos --> c_model_leitos_analitico_ocupacao_semana_estabelecimento
  dbt_modelos --> c_model_leitos_analitico_ocupacao_semana_regiao
  f_CNES_LT --> o_public_carga
  f_CNES_LT --> o_public_leito
  f_CNES_ST --> o_public_carga
  f_CNES_ST --> o_public_estabelecimento_versao
  f_SIH_SUS_RD --> o_public_carga
  f_SIH_SUS_RD --> o_public_internacao
  f_TAB_SIH --> o_public_carga
  f_TAB_SIH --> o_public_cid
  f_TAB_SIH --> o_public_municipio
  f_TAB_SIH --> o_public_regiao_saude
  f_curada_pela_Squad --> o_public_carga
  f_curada_pela_Squad --> o_public_estabelecimento_regiao_df
  l_lote_carga --> b_source_leitos_analitico_bronze_carga
  l_lote_estabelecimento_versao --> b_source_leitos_analitico_bronze_estabelecimento_versao
  l_lote_internacao --> b_source_leitos_analitico_bronze_internacao
  l_lote_internacao --> l_lote_maturidade
  l_lote_leito --> b_source_leitos_analitico_bronze_leito
  l_lote_maturidade --> b_source_leitos_analitico_bronze_maturidade
  o_public_carga --> l_lote_carga
  o_public_cid --> b_source_leitos_analitico_bronze_cid
  o_public_estabelecimento_regiao_df --> b_source_leitos_analitico_bronze_estabelecimento_regiao_df
  o_public_estabelecimento_versao --> l_lote_estabelecimento_versao
  o_public_internacao --> l_lote_internacao
  o_public_leito --> l_lote_leito
  o_public_municipio --> b_source_leitos_analitico_bronze_municipio
  o_public_regiao_saude --> b_source_leitos_analitico_bronze_regiao_saude
```

## De cada consumidor até a fonte pública

| Consumidor | Login | Tabela de consumo | Entradas do dbt | Origem OLTP | Fonte pública |
| --- | --- | --- | --- | --- | --- |
| Analista (fato generalizado) | `analista` | `consumo.dim_cid` | `bronze.cid` | `public.cid` | TAB_SIH |
| Analista (fato generalizado) | `analista` | `consumo.dim_estabelecimento` | `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.municipio` | `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.municipio` | CNES ST, TAB_SIH, curada pela Squad |
| Analista (fato generalizado) | `analista` | `consumo.dim_regiao_saude` | `bronze.regiao_saude` | `public.regiao_saude` | TAB_SIH |
| Analista (fato generalizado) | `analista` | `consumo.dim_semana` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Analista (fato generalizado) | `analista` | `consumo.fato_internacao_analista` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Analista (fato generalizado) | `analista` | `consumo.metrica_definicao` | — (gerada pelo código dbt, sem fonte de dados) | — | — |
| Fila da Central de Regulação (ETL reverso) | `etl_reverso` | `consumo.dim_regiao_saude` | `bronze.regiao_saude` | `public.regiao_saude` | TAB_SIH |
| Fila da Central de Regulação (ETL reverso) | `etl_reverso` | `consumo.metrica_definicao` | — (gerada pelo código dbt, sem fonte de dados) | — | — |
| Fila da Central de Regulação (ETL reverso) | `etl_reverso` | `consumo.ocupacao_semana_estabelecimento` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Fila da Central de Regulação (ETL reverso) | `etl_reverso` | `consumo.ocupacao_semana_regiao` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Gestor regional (SQL com recorte de linha) | `gestor_regional (login gestor_central)` | `consumo.causa_semana_estabelecimento` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Gestor regional (SQL com recorte de linha) | `gestor_regional (login gestor_central)` | `consumo.causa_semana_regiao` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Gestor regional (SQL com recorte de linha) | `gestor_regional (login gestor_central)` | `consumo.dim_regiao_saude` | `bronze.regiao_saude` | `public.regiao_saude` | TAB_SIH |
| Gestor regional (SQL com recorte de linha) | `gestor_regional (login gestor_central)` | `consumo.metrica_estabelecimento_ano` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Gestor regional (SQL com recorte de linha) | `gestor_regional (login gestor_central)` | `consumo.metrica_regiao_ano` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Gestor regional (SQL com recorte de linha) | `gestor_regional (login gestor_central)` | `consumo.ocupacao_semana_estabelecimento` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Gestor regional (SQL com recorte de linha) | `gestor_regional (login gestor_central)` | `consumo.ocupacao_semana_regiao` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Painel de ocupação (Streamlit) | `painel_leitor` | `consumo.dim_regiao_saude` | `bronze.regiao_saude` | `public.regiao_saude` | TAB_SIH |
| Painel de ocupação (Streamlit) | `painel_leitor` | `consumo.metrica_causa_excesso_estabelecimento_ano` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Painel de ocupação (Streamlit) | `painel_leitor` | `consumo.metrica_causa_excesso_regiao_ano` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Painel de ocupação (Streamlit) | `painel_leitor` | `consumo.metrica_definicao` | — (gerada pelo código dbt, sem fonte de dados) | — | — |
| Painel de ocupação (Streamlit) | `painel_leitor` | `consumo.metrica_estabelecimento_ano` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Painel de ocupação (Streamlit) | `painel_leitor` | `consumo.metrica_regiao_ano` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Painel de ocupação (Streamlit) | `painel_leitor` | `consumo.ocupacao_semana_estabelecimento` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |
| Painel de ocupação (Streamlit) | `painel_leitor` | `consumo.ocupacao_semana_regiao` | `bronze.carga`, `bronze.estabelecimento_regiao_df`, `bronze.estabelecimento_versao`, `bronze.internacao`, `bronze.leito`, `bronze.maturidade`, `bronze.municipio`, `bronze.regiao_saude` | `public.carga`, `public.estabelecimento_regiao_df`, `public.estabelecimento_versao`, `public.internacao`, `public.leito`, `public.municipio`, `public.regiao_saude` | CNES LT, CNES ST, SIH/SUS RD, TAB_SIH, curada pela Squad |

## Antes do dbt

| Entrada do dbt | Lakehouse | Origem OLTP | Carregado por | Fonte pública |
| --- | --- | --- | --- | --- |
| `bronze.carga` | `lote.carga` | `public.carga` | `loader/carga.py (carregar_arquivo)` | SIH/SUS RD — ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/RD{UF}{AAMM}.dbc<br>CNES ST — ftp.datasus.gov.br/dissemin/publicos/CNES/200508_/Dados/ST/ST{UF}{AAMM}.dbc<br>CNES LT — ftp.datasus.gov.br/dissemin/publicos/CNES/200508_/Dados/LT/LT{UF}{AAMM}.dbc<br>TAB_SIH — ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/TAB_SIH.zip<br>curada pela Squad — dados/referencia/estabelecimento_regiao_saude_df.csv |
| `bronze.cid` | — (copiada da origem por `transformacao/fontes.py`) | `public.cid` | `loader/referencias.py` | TAB_SIH — ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/TAB_SIH.zip |
| `bronze.estabelecimento_regiao_df` | — (copiada da origem por `transformacao/fontes.py`) | `public.estabelecimento_regiao_df` | `loader/referencias.py` | curada pela Squad — dados/referencia/estabelecimento_regiao_saude_df.csv |
| `bronze.estabelecimento_versao` | `lote.estabelecimento_versao` | `public.estabelecimento_versao` | `loader/cnes.py (processar_st)` | CNES ST — ftp.datasus.gov.br/dissemin/publicos/CNES/200508_/Dados/ST/ST{UF}{AAMM}.dbc |
| `bronze.internacao` | `lote.internacao` | `public.internacao` | `loader/sih.py (processar_rd)` | SIH/SUS RD — ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/RD{UF}{AAMM}.dbc |
| `bronze.leito` | `lote.leito` | `public.leito` | `loader/cnes.py (processar_lt)` | CNES LT — ftp.datasus.gov.br/dissemin/publicos/CNES/200508_/Dados/LT/LT{UF}{AAMM}.dbc |
| `bronze.maturidade` | `lote.maturidade`, calculada de `lote.internacao` | `public.internacao` | `lakehouse/janela.py (calcular_maturidade)` | SIH/SUS RD — ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/RD{UF}{AAMM}.dbc |
| `bronze.municipio` | — (copiada da origem por `transformacao/fontes.py`) | `public.municipio` | `loader/referencias.py` | TAB_SIH — ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/TAB_SIH.zip |
| `bronze.regiao_saude` | — (copiada da origem por `transformacao/fontes.py`) | `public.regiao_saude` | `loader/referencias.py` | TAB_SIH — ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/TAB_SIH.zip |
