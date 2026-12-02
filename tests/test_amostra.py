"""A amostra versionada no repositório público não traz campo identificador (LGPD)."""

import unittest
from pathlib import Path

from governanca.gerar_amostra import CAMPOS
from loader.__main__ import _interpretar, arquivos_amostra
from loader.config import DIR_AMOSTRA
from loader.dbf import campos, ler

PROIBIDOS = {"NASC", "CEP", "CPF_AUT", "GESTOR_CPF", "INSC_PN", "CPF_CNPJ", "INSTRU", "NUM_FILHOS", "CID_NOTIF"}


class TestAmostraVersionada(unittest.TestCase):
    def test_sem_campo_identificador(self):
        for nome in ("RDDF2501.dbf", "STDF2501.dbf"):
            with self.subTest(nome=nome):
                colunas = {c for c, _, _ in campos(DIR_AMOSTRA / nome)}
                self.assertFalse(colunas & PROIBIDOS, f"{nome} tem {sorted(colunas & PROIBIDOS)}")
                self.assertEqual(colunas, set(CAMPOS[nome.replace(".dbf", ".dbc")]))

    def test_raca_cor_em_branco(self):
        self.assertTrue(all(r["RACA_COR"] == "" for r in ler(DIR_AMOSTRA / "RDDF2501.dbf")))

    def test_nenhum_original_do_rd_ou_do_st(self):
        self.assertEqual(sorted(p.name for p in DIR_AMOSTRA.glob("*.dbc")), ["LTDF2501.dbc"])

    def test_loader_encontra_os_tres_arquivos(self):
        _, arquivos = arquivos_amostra()
        self.assertEqual([a.fonte for a in arquivos], ["CNES_ST", "CNES_LT", "SIH_RD"])

    def test_nome_dbf_interpretado(self):
        arquivo = _interpretar(Path("RDDF2501.dbf"))
        self.assertEqual((arquivo.fonte, arquivo.uf, str(arquivo.competencia)), ("SIH_RD", "DF", "2025-01-01"))


if __name__ == "__main__":
    unittest.main()
