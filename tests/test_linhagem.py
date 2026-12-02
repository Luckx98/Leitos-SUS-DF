"""Gerador da linhagem (governanca/linhagem.py) sobre um manifest mínimo."""

import unittest

from governanca.linhagem import gerar


def _manifesto(meta_internacao: dict) -> dict:
    fonte = "source.p.bronze.internacao"
    derivada = "source.p.bronze.maturidade"
    mart = "model.p.ocupacao_semana_regiao"
    catalogo = "model.p.metrica_definicao"
    return {
        "sources": {
            fonte: {"name": "internacao", "meta": meta_internacao},
            derivada: {"name": "maturidade", "meta": {
                "fonte_publica": "SIH/SUS RD — ftp/RD.dbc", "carregado_por": "lakehouse/janela.py",
                "origem_oltp": "public.internacao", "lakehouse": "lote.maturidade",
                "derivada_de": "lote.internacao"}},
        },
        "nodes": {
            mart: {"resource_type": "model"},
            catalogo: {"resource_type": "model"},
        },
        "exposures": {
            "exposure.p.painel": {"name": "painel", "label": "Painel", "meta": {"papel": "painel_leitor"},
                                  "depends_on": {"nodes": [mart, catalogo]}},
        },
        "parent_map": {mart: [fonte, derivada], catalogo: [], "exposure.p.painel": [mart, catalogo]},
    }


META_RD = {"fonte_publica": "SIH/SUS RD — ftp/RD.dbc", "carregado_por": "loader/sih.py",
           "origem_oltp": "public.internacao", "lakehouse": "lote.internacao"}


class TestLinhagem(unittest.TestCase):
    def test_da_fonte_publica_ao_consumidor(self):
        texto = gerar(_manifesto(META_RD))
        for aresta in (
            "f_SIH_SUS_RD --> o_public_internacao",
            "o_public_internacao --> l_lote_internacao",
            "l_lote_internacao --> l_lote_maturidade",
            "c_model_p_ocupacao_semana_regiao --> u_exposure_p_painel",
        ):
            self.assertIn(aresta, texto)
        self.assertIn("| Painel | `painel_leitor` | `consumo.ocupacao_semana_regiao` "
                      "| `bronze.internacao`, `bronze.maturidade` | `public.internacao` | SIH/SUS RD |", texto)

    def test_tabela_sem_fonte_de_dados(self):
        self.assertIn("`consumo.metrica_definicao` | — (gerada pelo código dbt", gerar(_manifesto(META_RD)))

    def test_fonte_sem_meta_completo_para(self):
        incompleto = {k: v for k, v in META_RD.items() if k != "origem_oltp"}
        with self.assertRaises(SystemExit):
            gerar(_manifesto(incompleto))

    def test_varias_fontes_publicas(self):
        meta = dict(META_RD, fonte_publica=["SIH/SUS RD — ftp/RD.dbc", "TAB_SIH — ftp/TAB_SIH.zip"])
        texto = gerar(_manifesto(meta))
        self.assertIn("f_TAB_SIH --> o_public_internacao", texto)


if __name__ == "__main__":
    unittest.main()
