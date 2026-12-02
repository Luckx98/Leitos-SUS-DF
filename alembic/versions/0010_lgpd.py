"""LGPD: registro de descarte, descarte da origem e CPF fora das rejeições do CNES.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-01

A origem é insert-only (ADR 0001): os gatilhos `bloquear_alteracao` recusam
UPDATE e DELETE. O descarte por prazo de retenção é a única exceção, e ela
passa por `lgpd.descartar_origem(corte)`, que desliga o gatilho só dentro da
própria transação e registra o que apagou em `lgpd.descarte`.

O loader guardava o registro inteiro do CNES rejeitado em `carga_rejeicao`. Num
estabelecimento de pessoa física (PF_PJ = '1'), CPF_CNPJ é um CPF. O loader
passa a retirar o campo (loader/cnes.py) e esta migração retira o que já estava
gravado. A retirada não volta no downgrade.
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA lgpd")
    op.execute("REVOKE ALL ON SCHEMA lgpd FROM PUBLIC")
    op.execute(
        """
        CREATE TABLE lgpd.descarte (
            id_descarte    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            executado_em   TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
            executado_por  NAME        NOT NULL DEFAULT session_user,
            camada         TEXT        NOT NULL CHECK (camada IN ('origem', 'lakehouse', 'bruto', 'consumo')),
            objeto         TEXT        NOT NULL,
            corte          DATE        CHECK (corte = date_trunc('month', corte)),
            itens          BIGINT      NOT NULL CHECK (itens >= 0),
            motivo         TEXT        NOT NULL
        );
        COMMENT ON TABLE lgpd.descarte IS
            'Registro de cada descarte. corte: competências anteriores a esta data foram apagadas.';
        CREATE TRIGGER descarte_insert_only BEFORE UPDATE OR DELETE ON lgpd.descarte
            FOR EACH ROW EXECUTE FUNCTION bloquear_alteracao();
        """
    )

    op.execute(
        """
        CREATE FUNCTION lgpd.descartar_origem(corte DATE, motivo TEXT)
        RETURNS TABLE (objeto TEXT, itens BIGINT)
        LANGUAGE plpgsql
        SET search_path = public, pg_catalog
        AS $fn$
        DECLARE
            n_internacao BIGINT;
            n_rejeicao   BIGINT;
        BEGIN
            IF corte IS NULL OR corte <> date_trunc('month', corte) THEN
                RAISE EXCEPTION 'corte deve ser o primeiro dia de um mês, recebido %', corte;
            END IF;

            -- A exceção à origem insert-only vale só nesta transação.
            ALTER TABLE internacao DISABLE TRIGGER internacao_insert_only;
            ALTER TABLE carga_rejeicao DISABLE TRIGGER carga_rejeicao_insert_only;

            DELETE FROM internacao i WHERE i.competencia < corte;
            GET DIAGNOSTICS n_internacao = ROW_COUNT;

            DELETE FROM carga_rejeicao r
            USING carga c
            WHERE c.id_carga = r.id_carga AND c.fonte = 'SIH_RD' AND c.competencia < corte;
            GET DIAGNOSTICS n_rejeicao = ROW_COUNT;

            ALTER TABLE internacao ENABLE TRIGGER internacao_insert_only;
            ALTER TABLE carga_rejeicao ENABLE TRIGGER carga_rejeicao_insert_only;

            -- `carga` fica: não tem dado pessoal e é o que impede a recarga
            -- do mesmo arquivo (sha256 já concluído).
            INSERT INTO lgpd.descarte (camada, objeto, corte, itens, motivo) VALUES
                ('origem', 'internacao', corte, n_internacao, motivo),
                ('origem', 'carga_rejeicao (SIH)', corte, n_rejeicao, motivo);

            RETURN QUERY VALUES ('internacao', n_internacao), ('carga_rejeicao (SIH)', n_rejeicao);
        END
        $fn$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION lgpd.descartar_origem(DATE, TEXT) FROM PUBLIC")

    # CPF de pessoa física que já estava gravado nas rejeições do CNES.
    op.execute(
        """
        DO $$
        DECLARE
            n BIGINT;
        BEGIN
            ALTER TABLE carga_rejeicao DISABLE TRIGGER carga_rejeicao_insert_only;
            UPDATE carga_rejeicao
               SET registro = registro - 'CPF_CNPJ'
             WHERE registro ? 'CPF_CNPJ' AND registro->>'PF_PJ' = '1';
            GET DIAGNOSTICS n = ROW_COUNT;
            ALTER TABLE carga_rejeicao ENABLE TRIGGER carga_rejeicao_insert_only;
            INSERT INTO lgpd.descarte (camada, objeto, corte, itens, motivo)
            VALUES ('origem', 'carga_rejeicao.registro.CPF_CNPJ (CNES, pessoa física)', NULL, n,
                    'minimização: CPF de estabelecimento pessoa física não é usado pela plataforma');
        END
        $$;
        """
    )


def downgrade() -> None:
    # O CPF retirado das rejeições não volta: a retirada é irreversível de propósito.
    op.execute("DROP SCHEMA lgpd CASCADE")
