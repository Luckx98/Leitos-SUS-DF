"""ETL reverso: login próprio e registro de envios.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-02

O ETL reverso (reverso/enviar.py) leva as semanas acima do limiar para a fila
da Central de Regulação. Conecta como `etl_reverso`, com privilégio mínimo:

- lê `ocupacao_semana_regiao`, `ocupacao_semana_estabelecimento`,
  `dim_regiao_saude` e `metrica_definicao` (o limiar e a fórmula publicados);
  nas duas de ocupação, a política `etl_reverso_ve_todas` libera todas as
  regiões, porque a Central regula o DF inteiro;
- escreve só em `reverso.envio`, o registro de cada tentativa, e só INSERT:
  não apaga nem reescreve o histórico de envios;
- não lê a origem, o fato por AIH nem as causas.

As regras de `consumo` voltam a cada publicação por `acesso.aplicar_politicas()`.
A função é a da 0012 com o trecho do ETL reverso; o downgrade volta à da 0012.
"""

import importlib.util
import os
from pathlib import Path

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

TRECHO_REVERSO = """
        -- ETL reverso (0013): só a ocupação semanal, o nome da região e o catálogo.
        GRANT USAGE ON SCHEMA consumo TO etl_reverso;
        FOREACH t IN ARRAY ARRAY['ocupacao_semana_regiao', 'ocupacao_semana_estabelecimento',
                                 'dim_regiao_saude', 'metrica_definicao'] LOOP
            IF to_regclass('consumo.' || t) IS NOT NULL THEN
                EXECUTE format('GRANT SELECT ON consumo.%I TO etl_reverso', t);
            END IF;
        END LOOP;
        FOREACH t IN ARRAY ARRAY['ocupacao_semana_regiao', 'ocupacao_semana_estabelecimento'] LOOP
            IF to_regclass('consumo.' || t) IS NOT NULL THEN
                EXECUTE format('DROP POLICY IF EXISTS etl_reverso_ve_todas ON consumo.%I', t);
                EXECUTE format(
                    'CREATE POLICY etl_reverso_ve_todas ON consumo.%I FOR SELECT TO etl_reverso USING (true)', t
                );
            END IF;
        END LOOP;

        -- Catálogo das métricas"""


def _migracao_0012():
    caminho = Path(__file__).with_name("0012_camada_semantica.py")
    spec = importlib.util.spec_from_file_location("migracao_0012", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _senha() -> str:
    return os.environ.get("ETL_REVERSO_PASSWORD", "reverso").replace("'", "''")


def upgrade() -> None:
    funcao_0012 = _migracao_0012().FUNCAO
    marca = "\n        -- Catálogo das métricas"
    assert funcao_0012.count(marca) == 1, "a função da 0012 mudou: ajuste o ponto de inserção"

    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'etl_reverso') THEN
                CREATE ROLE etl_reverso WITH LOGIN PASSWORD '{_senha()}';
            ELSE
                ALTER ROLE etl_reverso WITH LOGIN PASSWORD '{_senha()}';
            END IF;
            EXECUTE format('GRANT CONNECT ON DATABASE %I TO etl_reverso', current_database());
        END
        $$;
        """
    )

    op.execute("CREATE SCHEMA IF NOT EXISTS reverso")
    op.execute("REVOKE ALL ON SCHEMA reverso FROM PUBLIC")
    op.execute(
        """
        CREATE TABLE reverso.envio (
            id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tentado_em     TIMESTAMPTZ NOT NULL DEFAULT now(),
            destino        TEXT NOT NULL,
            janela_inicio  DATE,
            janela_fim     DATE,
            alertas        INTEGER,
            sucesso        BOOLEAN NOT NULL,
            novos          INTEGER,
            atualizados    INTEGER,
            retirados      INTEGER,
            erro           TEXT,
            duracao_s      DOUBLE PRECISION NOT NULL
        )
        """
    )
    op.execute(
        "COMMENT ON TABLE reverso.envio IS "
        "'Uma linha por tentativa do ETL reverso para a fila da Central de Regulação (reverso/enviar.py).'"
    )
    op.execute("GRANT USAGE ON SCHEMA reverso TO etl_reverso")
    op.execute("GRANT SELECT, INSERT ON reverso.envio TO etl_reverso")

    op.execute(funcao_0012.replace(marca, TRECHO_REVERSO, 1))
    op.execute("REVOKE ALL ON FUNCTION acesso.aplicar_politicas() FROM PUBLIC")
    op.execute("SELECT acesso.aplicar_politicas()")


def downgrade() -> None:
    op.execute(_migracao_0012().FUNCAO)
    op.execute("REVOKE ALL ON FUNCTION acesso.aplicar_politicas() FROM PUBLIC")
    op.execute(
        """
        DO $$
        DECLARE t TEXT;
        BEGIN
            FOREACH t IN ARRAY ARRAY['ocupacao_semana_regiao', 'ocupacao_semana_estabelecimento'] LOOP
                IF to_regclass('consumo.' || t) IS NOT NULL THEN
                    EXECUTE format('DROP POLICY IF EXISTS etl_reverso_ve_todas ON consumo.%I', t);
                END IF;
            END LOOP;
        END
        $$;
        """
    )
    op.execute("DROP SCHEMA reverso CASCADE")
    op.execute("REASSIGN OWNED BY etl_reverso TO CURRENT_USER")
    op.execute("DROP OWNED BY etl_reverso")
    op.execute("DROP ROLE etl_reverso")
    op.execute("SELECT acesso.aplicar_politicas()")
