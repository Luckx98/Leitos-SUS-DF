"""O analista lê o fato generalizado (k-anonimato), não o fato por AIH.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-02

A migração 0009 dava ao analista `consumo.fato_internacao` sem `n_aih` e sem
`municipio_residencia`. A medição da LGPD (medicoes/e4/reidentificacao_*.txt)
mostrou que 22% das AIHs continuavam únicas por hospital, data de saída e
permanência. O analista passa a ler `consumo.fato_internacao_analista`, com
semana, faixa e capítulo, e k-anonimato testado no dbt; o fato por AIH fica só
com o dono do banco.

Só o trecho do analista em `acesso.aplicar_politicas()` muda; o resto do corpo
é o da 0009, repetido aqui porque CREATE OR REPLACE troca a função inteira.
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

TABELAS_RLS = (
    "ocupacao_semana_regiao",
    "causa_semana_regiao",
    "ocupacao_semana_estabelecimento",
    "causa_semana_estabelecimento",
)

ANALISTA_0009 = """
            FOREACH t IN ARRAY ARRAY['dim_estabelecimento', 'dim_semana', 'dim_regiao_saude', 'dim_cid'] LOOP
                IF to_regclass('consumo.' || t) IS NOT NULL THEN
                    EXECUTE format('GRANT SELECT ON consumo.%I TO analista', t);
                END IF;
            END LOOP;
            IF to_regclass('consumo.fato_internacao') IS NOT NULL THEN
                REVOKE ALL ON consumo.fato_internacao FROM analista;
                GRANT SELECT (
                    competencia, dt_saida, cnes, sk_estabelecimento, cod_regiao_saude, cod_uf,
                    cid_principal, capitulo_cid, capitulo_nome, dias_permanencia, valor_total,
                    cadastro_posterior, construida_em
                ) ON consumo.fato_internacao TO analista;
            END IF;
"""

ANALISTA_0011 = """
            -- Analista: dimensões e o fato generalizado. O fato por AIH, nem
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
"""


def _funcao(trecho_analista: str) -> str:
    tabelas = ", ".join(f"'{t}'" for t in TABELAS_RLS)
    return f"""
        CREATE OR REPLACE FUNCTION acesso.aplicar_politicas()
        RETURNS void
        LANGUAGE plpgsql
        SET search_path = pg_catalog
        AS $fn$
        DECLARE
            t TEXT;
        BEGIN
            GRANT USAGE ON SCHEMA consumo TO painel_leitor, gestor_regional, analista;

            FOREACH t IN ARRAY ARRAY[{tabelas}, 'dim_regiao_saude', 'controle_freshness'] LOOP
                IF to_regclass('consumo.' || t) IS NOT NULL THEN
                    EXECUTE format('GRANT SELECT ON consumo.%I TO painel_leitor', t);
                    EXECUTE format('GRANT SELECT ON consumo.%I TO gestor_regional', t);
                END IF;
            END LOOP;

            FOREACH t IN ARRAY ARRAY[{tabelas}] LOOP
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
{trecho_analista}
        END
        $fn$
    """


def upgrade() -> None:
    op.execute(_funcao(ANALISTA_0011))
    op.execute("REVOKE ALL ON FUNCTION acesso.aplicar_politicas() FROM PUBLIC")
    op.execute("SELECT acesso.aplicar_politicas()")


def downgrade() -> None:
    op.execute(_funcao(ANALISTA_0009))
    op.execute("REVOKE ALL ON FUNCTION acesso.aplicar_politicas() FROM PUBLIC")
    op.execute("SELECT acesso.aplicar_politicas()")
