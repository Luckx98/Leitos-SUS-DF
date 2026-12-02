import unittest
from datetime import date

from governanca.retencao import (
    competencia_rd,
    corte_bruto_rotina,
    corte_microdado,
    descartado,
    menos_meses,
)
from loader.cnes import sem_cpf


class TestSemCpf(unittest.TestCase):
    def test_pessoa_fisica_perde_o_cpf(self):
        guardado = sem_cpf({"CNES": "1234567", "PF_PJ": "1", "CPF_CNPJ": "12345678901"})
        self.assertNotIn("CPF_CNPJ", guardado)
        self.assertEqual(guardado["CNES"], "1234567")

    def test_pessoa_juridica_mantem_o_cnpj(self):
        registro = {"CNES": "1234567", "PF_PJ": "3", "CPF_CNPJ": "00394544000185"}
        self.assertEqual(sem_cpf(registro), registro)


class TestRetencao(unittest.TestCase):
    def test_competencia_pelo_nome_do_arquivo_e_da_chave_do_bucket(self):
        self.assertEqual(competencia_rd("RDDF2501.dbc"), date(2025, 1, 1))
        self.assertEqual(competencia_rd("bruto/SIH_RD/0a1b2c3d4e5f6a7b_RDGO2312.dbc"), date(2023, 12, 1))
        self.assertIsNone(competencia_rd("STDF2501.dbc"))
        self.assertIsNone(competencia_rd("TAB_SIH.zip"))

    def test_descartado_so_antes_do_corte(self):
        corte = date(2025, 2, 1)
        self.assertTrue(descartado("RDDF2501.dbc", corte))
        self.assertFalse(descartado("RDDF2502.dbc", corte))
        self.assertFalse(descartado("STDF2401.dbc", corte))
        self.assertFalse(descartado("RDDF2501.dbc", None))

    def test_cortes_da_politica(self):
        self.assertEqual(menos_meses(date(2026, 3, 1), 6), date(2025, 9, 1))
        self.assertEqual(corte_bruto_rotina(date(2026, 12, 15)), date(2026, 6, 1))
        self.assertEqual(corte_microdado(date(2026, 12, 1)), date(2021, 1, 1))
        self.assertEqual(corte_microdado(date(2027, 1, 10)), date(2022, 1, 1))


if __name__ == "__main__":
    unittest.main()
