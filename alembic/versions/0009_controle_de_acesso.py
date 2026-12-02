"""Controle de acesso ao consumo: privilégio mínimo, recorte de linha e de coluna.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-01

Papéis:

- `painel_leitor`  — login do painel. Lê só as tabelas agregadas de `consumo`
  que o painel consulta. Não lê a origem (`public`), o fato por AIH nem o
  experimento vetorial.
- `gestor_regional` — grupo sem login. Lê os agregados de `consumo` com
  segurança em nível de linha: cada membro vê só as regiões de saúde
  cadastradas para ele em `acesso.gestor_regiao`.
- `gestor_central` — login de demonstração, membro de `gestor_regional`,
  ligado à Região de Saúde Central do DF (53006).
- `analista`       — login com recorte de coluna em `consumo.fato_internacao`:
  lê a internação agregável, mas não `n_aih` (identificador da AIH) nem
  `municipio_residencia` (quase-identificador do paciente).

O `transformacao.publicar` derruba e recria as tabelas de `consumo` a cada
publicação, e GRANT e POLICY morrem com a tabela. Por isso as regras moram na
função `acesso.aplicar_politicas()`, que esta migração executa uma vez e a
publicação executa no fim de cada rodada.
"""

import os

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

PAPEIS_LOGIN = {
    "painel_leitor": "PAINEL_PASSWORD",
    "gestor_central": "GESTOR_PASSWORD",
    "analista": "ANALISTA_PASSWORD",
}
SENHA_PADRAO = {
    "painel_leitor": "painel",
    "gestor_central": "gestor",
    "analista": "analista",
}

# Tabelas com `cod_regiao_saude` que recebem segurança em nível de linha.
TABELAS_RLS = (
    "ocupacao_semana_regiao",
    "causa_semana_regiao",
    "ocupacao_semana_estabelecimento",
    "causa_semana_estabelecimento",
)


def _senha(papel: str) -> str:
    return os.environ.get(PAPEIS_LOGIN[papel], SENHA_PADRAO[papel]).replace("'", "''")


def upgrade() -> None:
    # ── Papéis ─────────────────────────────────────────────────────
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gestor_regional') THEN
                CREATE ROLE gestor_regional NOLOGIN;
            END IF;
        END
        $$;
        """
    )
    for papel in PAPEIS_LOGIN:
        op.execute(
            f"""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{papel}') THEN
                    CREATE ROLE {papel} WITH LOGIN PASSWORD '{_senha(papel)}';
                ELSE
                    ALTER ROLE {papel} WITH LOGIN PASSWORD '{_senha(papel)}';
                END IF;
            END
            $$;
            """
        )
    op.execute("GRANT gestor_regional TO gestor_central")

    # ── Fechar o que o PostgreSQL abre para PUBLIC por padrão ─────────
    # CONNECT no banco e USAGE no schema public valem para qualquer papel.
    # Quem precisa conectar recebe CONNECT explicitamente.
    op.execute(
        """
        DO $$
        BEGIN
            EXECUTE format('REVOKE CONNECT, TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
            EXECUTE format(
                'GRANT CONNECT ON DATABASE %I TO debezium, painel_leitor, gestor_central, analista',
                current_database()
            );
        END
        $$;
        """
    )
    op.execute("REVOKE USAGE ON SCHEMA public FROM PUBLIC")

    # ── Mapeamento gestor → região ──────────────────────────────────
    op.execute("CREATE SCHEMA IF NOT EXISTS acesso")
    op.execute("REVOKE ALL ON SCHEMA acesso FROM PUBLIC")
    op.execute(
        """
        CREATE TABLE acesso.gestor_regiao (
            usuario           NAME NOT NULL,
            cod_regiao_saude  TEXT NOT NULL,
            PRIMARY KEY (usuario, cod_regiao_saude)
        )
        """
    )
    op.execute(
        """
        COMMENT ON TABLE acesso.gestor_regiao IS
            'Regiões de saúde que cada login do grupo gestor_regional pode ler em consumo.'
        """
    )
    op.execute("INSERT INTO acesso.gestor_regiao VALUES ('gestor_central', '53006')")

    # A política chama esta função em vez de ler a tabela: o gestor não
    # precisa (nem pode) ver o mapeamento dos outros gestores.
    op.execute(
        """
        CREATE FUNCTION acesso.regioes_do_usuario()
        RETURNS SETOF TEXT
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, acesso
        AS $$
            SELECT cod_regiao_saude FROM acesso.gestor_regiao WHERE usuario = session_user
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION acesso.regioes_do_usuario() FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA acesso TO gestor_regional")
    op.execute("GRANT EXECUTE ON FUNCTION acesso.regioes_do_usuario() TO gestor_regional")

    # ── Regras sobre consumo, reaplicáveis a cada publicação ─────────
    tabelas_rls = ", ".join(f"'{t}'" for t in TABELAS_RLS)
    op.execute("CREATE SCHEMA IF NOT EXISTS consumo")
    op.execute(
        f"""
        CREATE FUNCTION acesso.aplicar_politicas()
        RETURNS void
        LANGUAGE plpgsql
        SET search_path = pg_catalog
        AS $fn$
        DECLARE
            t TEXT;
        BEGIN
            GRANT USAGE ON SCHEMA consumo TO painel_leitor, gestor_regional, analista;

            -- Painel: só as tabelas que ele consulta, só leitura.
            FOREACH t IN ARRAY ARRAY[{tabelas_rls}, 'dim_regiao_saude', 'controle_freshness'] LOOP
                IF to_regclass('consumo.' || t) IS NOT NULL THEN
                    EXECUTE format('GRANT SELECT ON consumo.%I TO painel_leitor', t);
                END IF;
            END LOOP;

            -- Gestor regional: dimensão de regiões, freshness e os agregados com RLS.
            FOREACH t IN ARRAY ARRAY[{tabelas_rls}, 'dim_regiao_saude', 'controle_freshness'] LOOP
                IF to_regclass('consumo.' || t) IS NOT NULL THEN
                    EXECUTE format('GRANT SELECT ON consumo.%I TO gestor_regional', t);
                END IF;
            END LOOP;

            -- Recorte de linha. O painel é da SES-DF e vê todas as regiões;
            -- o gestor vê só as dele. Sem política, um papel sem BYPASSRLS
            -- não vê nenhuma linha.
            FOREACH t IN ARRAY ARRAY[{tabelas_rls}] LOOP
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

            -- Analista: dimensões inteiras e o fato por AIH sem as colunas
            -- que identificam a internação ou aproximam o paciente.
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
        END
        $fn$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION acesso.aplicar_politicas() FROM PUBLIC")
    op.execute("SELECT acesso.aplicar_politicas()")


def downgrade() -> None:
    tabelas = ", ".join(f"'{t}'" for t in TABELAS_RLS)
    op.execute(
        f"""
        DO $$
        DECLARE
            t TEXT;
        BEGIN
            FOREACH t IN ARRAY ARRAY[{tabelas}] LOOP
                IF to_regclass('consumo.' || t) IS NOT NULL THEN
                    EXECUTE format('DROP POLICY IF EXISTS painel_ve_todas ON consumo.%I', t);
                    EXECUTE format('DROP POLICY IF EXISTS gestor_ve_sua_regiao ON consumo.%I', t);
                    EXECUTE format('ALTER TABLE consumo.%I DISABLE ROW LEVEL SECURITY', t);
                END IF;
            END LOOP;
        END
        $$;
        """
    )
    op.execute("DROP SCHEMA IF EXISTS acesso CASCADE")
    for papel in (*PAPEIS_LOGIN, "gestor_regional"):
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{papel}') THEN
                    EXECUTE 'DROP OWNED BY {papel}';
                    EXECUTE 'DROP ROLE {papel}';
                END IF;
            END
            $$;
            """
        )
    op.execute("GRANT USAGE ON SCHEMA public TO PUBLIC")
    op.execute(
        """
        DO $$
        BEGIN
            EXECUTE format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO PUBLIC', current_database());
        END
        $$;
        """
    )
