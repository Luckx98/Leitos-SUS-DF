"""Controle de acesso às tabelas da camada semântica.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-02

A camada semântica (transformacao/macros/metricas.sql) publica no consumo
quatro tabelas de métrica por ano e o catálogo `metrica_definicao`. As tabelas
de métrica têm `cod_regiao_saude` e entram no mesmo recorte de linha dos
agregados semanais: o painel vê todas as regiões; o gestor, só a sua. O
catálogo não tem dado de região nem de pessoa: painel, gestor e analista leem.
O analista continua sem os agregados por região e hospital.

`acesso.aplicar_politicas()` é trocada inteira (CREATE OR REPLACE); o corpo é o
da 0011 com as tabelas novas. O downgrade volta à função da 0011.
"""

import importlib.util
from pathlib import Path

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

TABELAS_RLS = (
    "ocupacao_semana_regiao",
    "causa_semana_regiao",
    "ocupacao_semana_estabelecimento",
    "causa_semana_estabelecimento",
    "metrica_regiao_ano",
    "metrica_estabelecimento_ano",
    "metrica_causa_excesso_regiao_ano",
    "metrica_causa_excesso_estabelecimento_ano",
)

FUNCAO = f"""
    CREATE OR REPLACE FUNCTION acesso.aplicar_politicas()
    RETURNS void
    LANGUAGE plpgsql
    SET search_path = pg_catalog
    AS $fn$
    DECLARE
        t TEXT;
    BEGIN
        GRANT USAGE ON SCHEMA consumo TO painel_leitor, gestor_regional, analista;

        FOREACH t IN ARRAY ARRAY[{", ".join(f"'{t}'" for t in TABELAS_RLS)},
                                 'dim_regiao_saude', 'controle_freshness'] LOOP
            IF to_regclass('consumo.' || t) IS NOT NULL THEN
                EXECUTE format('GRANT SELECT ON consumo.%I TO painel_leitor', t);
                EXECUTE format('GRANT SELECT ON consumo.%I TO gestor_regional', t);
            END IF;
        END LOOP;

        FOREACH t IN ARRAY ARRAY[{", ".join(f"'{t}'" for t in TABELAS_RLS)}] LOOP
            IF to_regclass('consumo.' || t) IS NOT NULL THEN
                EXECUTE format('ALTER TABLE consumo.%I ENABLE ROW LEVEL SECURITY', t);
                EXECUTE format('DROP POLICY IF EXISTS painel_ve_todas ON consumo.%I', t);
                EXECUTE format(
                    'CREATE POLICY painel_ve_todas ON consumo.%I FOR SELECT TO painel_leitor USING (true)', t
                );
                EXECUTE format('DROP POLICY IF EXISTS gestor_ve_sua_regiao ON consumo.%I', t);
                EXECUTE format(
                    'CREATE POLICY gestor_ve_sua_regiao ON consumo.%I FOR SELECT TO gestor_regional '
                    'USING (cod_regiao_saude::text IN (SELECT acesso.regioes_do_usuario()))', t
                );
            END IF;
        END LOOP;

        -- Catálogo das métricas: só definições, sem região nem pessoa.
        IF to_regclass('consumo.metrica_definicao') IS NOT NULL THEN
            GRANT SELECT ON consumo.metrica_definicao TO painel_leitor, gestor_regional, analista;
        END IF;

        -- Analista: dimensões e o fato generalizado (0011). O fato por AIH, nem
        -- por coluna: data, hospital e permanência juntos identificam.
        FOREACH t IN ARRAY ARRAY['dim_estabelecimento', 'dim_semana', 'dim_regiao_saude', 'dim_cid',
                                 'fato_internacao_analista'] LOOP
            IF to_regclass('consumo.' || t) IS NOT NULL THEN
                EXECUTE format('GRANT SELECT ON consumo.%I TO analista', t);
            END IF;
        END LOOP;
        IF to_regclass('consumo.fato_internacao') IS NOT NULL THEN
            REVOKE ALL ON consumo.fato_internacao FROM analista;
        END IF;
    END
    $fn$
"""


def _migracao_0011():
    caminho = Path(__file__).with_name("0011_analista_generalizado.py")
    spec = importlib.util.spec_from_file_location("migracao_0011", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def upgrade() -> None:
    op.execute(FUNCAO)
    op.execute("REVOKE ALL ON FUNCTION acesso.aplicar_politicas() FROM PUBLIC")
    op.execute("SELECT acesso.aplicar_politicas()")


def downgrade() -> None:
    m0011 = _migracao_0011()
    # As tabelas de métrica perdem a política e o GRANT antes de a função voltar.
    for t in (*TABELAS_RLS[4:], "metrica_definicao"):
        op.execute(
            f"""
            DO $$ BEGIN
                IF to_regclass('consumo.{t}') IS NOT NULL THEN
                    REVOKE ALL ON consumo.{t} FROM painel_leitor, gestor_regional, analista;
                    DROP POLICY IF EXISTS painel_ve_todas ON consumo.{t};
                    DROP POLICY IF EXISTS gestor_ve_sua_regiao ON consumo.{t};
                END IF;
            END $$
            """
        )
    op.execute(m0011._funcao(m0011.ANALISTA_0011))
    op.execute("REVOKE ALL ON FUNCTION acesso.aplicar_politicas() FROM PUBLIC")
    op.execute("SELECT acesso.aplicar_politicas()")
