"""Regras da fila da Central de Regulação (destino do ETL reverso)."""

import tempfile
import unittest
from pathlib import Path

from regulacao.fila import ErroDeEntrada, Fila


def _alerta(semana: str, cnes: str = "0010456", ocupacao: float = 0.9) -> dict:
    return {
        "chave": f"hospital|53006/{cnes}|{semana}",
        "nivel": "hospital",
        "cod_regiao_saude": "53006",
        "regiao": "Região de Saúde Central",
        "cnes": cnes,
        "estabelecimento": "Hospital X",
        "semana": semana,
        "ocupacao": ocupacao,
        "limiar": 0.85,
        "leitos_sus": 10,
        "leitos_ocupados_estimados": ocupacao * 10,
        "paciente_dias": int(ocupacao * 70),
        "provisoria": True,
        "definicao": "paciente_dias / (leitos_sus * 7)",
        "publicado_em": None,
    }


def _janela(*alertas: dict) -> dict:
    return {"janela_inicio": "2025-01-06", "janela_fim": "2025-01-27", "alertas": list(alertas)}


class TestFila(unittest.TestCase):
    def setUp(self) -> None:
        self.pasta = tempfile.TemporaryDirectory()
        self.fila = Fila(Path(self.pasta.name) / "fila.db")

    def tearDown(self) -> None:
        self.fila._con.close()
        self.pasta.cleanup()

    def test_reenviar_nao_duplica(self):
        a = _alerta("2025-01-13")
        self.assertEqual(self.fila.receber(_janela(a))["novos"], 1)
        segunda = self.fila.receber(_janela(a))
        self.assertEqual((segunda["novos"], segunda["atualizados"]), (0, 1))
        self.assertEqual(len(self.fila.listar()), 1)

    def test_reenvio_atualiza_numero_e_preserva_andamento(self):
        self.fila.receber(_janela(_alerta("2025-01-13", ocupacao=0.9)))
        self.fila.mudar_status("hospital|53006/0010456|2025-01-13", "assumido", "ana")
        self.fila.receber(_janela(_alerta("2025-01-13", ocupacao=0.95)))
        alerta = self.fila.listar()[0]
        self.assertEqual((alerta["status"], alerta["responsavel"], alerta["ocupacao"]), ("assumido", "ana", 0.95))

    def test_alerta_que_some_da_janela_e_retirado_e_volta_aberto(self):
        a, b = _alerta("2025-01-13"), _alerta("2025-01-20")
        self.fila.receber(_janela(a, b))
        resultado = self.fila.receber(_janela(a))
        self.assertEqual(resultado["retirados"], 1)
        self.assertEqual(self.fila.listar("retirado")[0]["chave"], b["chave"])
        self.fila.receber(_janela(a, b))
        self.assertEqual(len(self.fila.listar("aberto")), 2)

    def test_fora_da_janela_nao_e_retirado(self):
        antigo = _alerta("2024-12-30")
        self.fila.receber({"janela_inicio": "2024-12-30", "janela_fim": "2025-01-20", "alertas": [antigo]})
        self.fila.receber(_janela(_alerta("2025-01-13")))
        self.assertEqual(self.fila.listar("aberto")[-1]["chave"], antigo["chave"])

    def test_encerrado_nao_reabre_nem_e_retirado(self):
        a = _alerta("2025-01-13")
        self.fila.receber(_janela(a))
        self.fila.mudar_status(a["chave"], "encerrado", "ana")
        self.fila.receber(_janela())
        self.fila.receber(_janela(a))
        self.assertEqual(self.fila.listar()[0]["status"], "encerrado")

    def test_contrato(self):
        with self.assertRaises(ErroDeEntrada):
            self.fila.receber({"alertas": []})
        sem_ocupacao = _alerta("2025-01-13")
        del sem_ocupacao["ocupacao"]
        with self.assertRaises(ErroDeEntrada):
            self.fila.receber(_janela(sem_ocupacao))
        with self.assertRaises(ErroDeEntrada):
            self.fila.receber(_janela(_alerta("2025-03-03")))
        self.fila.receber(_janela(_alerta("2025-01-13")))
        with self.assertRaises(ErroDeEntrada):
            self.fila.mudar_status("hospital|53006/0010456|2025-01-13", "apagado", "")
        with self.assertRaises(KeyError):
            self.fila.mudar_status("nao-existe", "assumido", "")


if __name__ == "__main__":
    unittest.main()
